
namespace eval edb_extra {
  variable failed 0
  variable design_identity 0
  variable pg_connectivity 0
  variable pg_tool_ok 0
  variable pg_pin_coverage 0
  variable cdl_export 0
  variable ir_tool_ok 0
  variable ir_measured 0
  variable ir_valid 0
  variable ir_rc_model_valid 0
}

proc edb_extra::env_or {name fallback} {
  if {[info exists ::env($name)]} { return $::env($name) }
  return $fallback
}

proc edb_extra::clean {value} {
  return [string map [list "\n" {\n} "\r" {\r} "\t" {\t}] $value]
}

proc edb_extra::fail {stage reason} {
  variable failed
  set failed 1
  puts "IC_ATLAS_EXTRA_ERROR=$stage:[clean $reason]"
}

proc edb_extra::regular_input {path} {
  if {![file isfile $path] || ![file readable $path] || [file size $path] == 0} {
    error "missing_or_empty_input:[clean $path]"
  }
}

proc edb_extra::path_present {path} {
  return [expr {[file exists $path] || ![catch {file lstat $path stat}]}]
}

proc edb_extra::finite {value} {
  if {![string is double -strict $value]} { return 0 }
  return [expr {$value == $value && $value > -Inf && $value < Inf}]
}

proc edb_extra::name_ok {name} {
  if {$name eq "" || [regexp {[\s;=]} $name]} { error "invalid_name:[clean $name]" }
}

proc edb_extra::read_text {path} {
  regular_input $path
  set f [open $path r]
  try { return [read $f] } finally { close $f }
}

proc edb_extra::trusted_pg_masters {} {
  set masters [dict create]
  set total 0
  foreach lib [[ord::get_db] getLibs] {
    foreach master [$lib getMasters] {
      set name [$master getName]
      if {[dict exists $masters $name]} { error "duplicate_trusted_master:$name" }
      set pins [dict create]
      foreach mt [$master getMTerms] {
        set type [$mt getSigType]
        if {$type in {POWER GROUND}} {
          set pin [$mt getName]
          if {[dict exists $pins $pin]} { error "duplicate_trusted_pg_pin:$name/$pin" }
          dict set pins $pin $type
          incr total
        }
      }
      dict set masters $name $pins
    }
  }
  if {$total == 0} { error trusted_lef_has_no_pg_pins }
  return $masters
}

proc edb_extra::ir_technology_boundary {} {
  set tech [[ord::get_db] getTech]
  set layers [dict create]
  foreach layer [$tech getLayers] {
    if {[$layer getType] in {ROUTING CUT}} {
      dict set layers [$layer getName] [list [$layer getType] [$layer getWidth]]
    }
  }
  set vias [dict create]
  foreach via [$tech getVias] {
    set resistance [$via getResistance]
    if {![finite $resistance] || $resistance < 0} { error invalid_trusted_via_resistance }
    dict set vias [$via getName] $resistance
  }
  return [dict create dbu [$tech getDbUnitsPerMicron] layers $layers vias $vias]
}

proc edb_extra::install_ir_rc_model {trusted setup work} {
  variable ir_rc_model_valid
  regular_input $setup
  set tech [[ord::get_db] getTech]
  set actual [ir_technology_boundary]
  if {[dict get $actual dbu] != [dict get $trusted dbu]
      || [lsort [dict keys [dict get $actual layers]]] ne [lsort [dict keys [dict get $trusted layers]]]
      || [lsort [dict keys [dict get $actual vias]]] ne [lsort [dict keys [dict get $trusted vias]]]} {
    error ir_technology_identity_mismatch
  }
  foreach name [dict keys [dict get $trusted layers]] {
    if {[dict get $actual layers $name] ne [dict get $trusted layers $name]} {
      error "ir_layer_geometry_mismatch:$name"
    }
  }
  # Clear inherited R before the trusted setup so omitted layers cannot retain
  # submitted values. These are analysis parameters; no geometry is repaired.
  foreach layer [$tech getLayers] {
    if {[$layer getType] in {ROUTING CUT}} { $layer setResistance 0.0 }
  }
  foreach via [$tech getVias] { $via setResistance [dict get $trusted vias [$via getName]] }
  source $setup
  set report [open $work/ir_rc_model.tsv {WRONLY CREAT EXCL}]
  try {
    puts $report "kind\tname\tresistance"
    foreach layer [$tech getLayers] {
      if {[$layer getType] ni {ROUTING CUT}} { continue }
      set resistance [$layer getResistance]
      if {![finite $resistance] || $resistance <= 0} {
        error "ir_missing_positive_layer_resistance:[$layer getName]"
      }
      puts $report [join [list [$layer getType] [$layer getName] $resistance] "\t"]
    }
    foreach via [$tech getVias] {
      set resistance [$via getResistance]
      if {![finite $resistance] || $resistance != [dict get $trusted vias [$via getName]]} {
        error "ir_via_resistance_mismatch:[$via getName]"
      }
      puts $report [join [list VIA [$via getName] $resistance] "\t"]
    }
  } finally { close $report }
  puts "IC_ATLAS_INFO=ir_rc_setup_sha256=[lindex [exec sha256sum $setup] 0]"
  puts "IC_ATLAS_INFO=ir_rc_model_sha256=[lindex [exec sha256sum $work/ir_rc_model.tsv] 0]"
  puts "IC_ATLAS_INFO=ir_rc_model=trusted_lef_and_platform_setup"
  set ir_rc_model_valid 1
}

proc edb_extra::check_pins {block required work trusted} {
  variable pg_pin_coverage
  set total 0
  set bad 0
  set net_counts [dict create]
  foreach name [dict keys $required] { dict set net_counts $name 0 }
  set report [open $work/pg_pins.tsv {WRONLY CREAT EXCL}]
  try {
    puts $report "instance\tmaster\tpin\texpected_type\tnet\tactual_type\tresult"
    foreach inst [$block getInsts] {
      set master [$inst getMaster]
      set master_name [$master getName]
      if {[dict exists $trusted $master_name]} {
        set expected [dict get $trusted $master_name]
      } else {
        set expected [dict create]
        incr bad
        puts $report [join [lmap x [list [$inst getName] $master_name {} {} {} {} unknown_trusted_master] {clean $x}] "\t"]
      }
      set declared [dict create]
      foreach mt [$master getMTerms] {
        set type [$mt getSigType]
        if {$type in {POWER GROUND}} {
          set pin [$mt getName]
          if {[dict exists $declared $pin]} { error "duplicate_master_pg_pin" }
          dict set declared $pin $type
        }
      }
      set mismatch [expr {[dict size $declared] != [dict size $expected]}]
      foreach pin [dict keys $expected] {
        if {![dict exists $declared $pin] || [dict get $declared $pin] ne [dict get $expected $pin]} {
          set mismatch 1
        }
      }
      if {$mismatch} {
        incr bad
        puts $report [join [lmap x [list [$inst getName] $master_name {} {} {} {} trusted_master_pg_mismatch] {clean $x}] "\t"]
      }
      set seen [dict create]
      foreach it [$inst getITerms] {
        set mt [$it getMTerm]
        set type [$mt getSigType]
        if {$type ni {POWER GROUND}} { continue }
        incr total
        set pin [$mt getName]
        set reason ok
        set netname ""
        set actual ""
        if {![dict exists $expected $pin] || [dict get $expected $pin] ne $type} {
          set reason unknown_master_pg_pin
        } elseif {[dict exists $seen $pin]} {
          set reason duplicate_instance_pg_pin
        }
        dict set seen $pin 1
        set net [$it getNet]
        if {$net in {NULL {}}} {
          set reason unconnected_pg_pin
        } else {
          set netname [$net getName]
          set actual [$net getSigType]
          if {$actual ne $type} {
            set reason wrong_supply_type
          } elseif {![dict exists $required $netname] || [dict get $required $netname] ne $type} {
            set reason undeclared_supply_net
          }
        }
        if {$reason eq "ok"} { dict incr net_counts $netname } else { incr bad }
        puts $report [join [lmap x [list [$inst getName] [$master getName] $pin $type $netname $actual $reason] {clean $x}] "\t"]
      }
      foreach pin [dict keys $expected] {
        if {![dict exists $seen $pin]} {
          incr total
          incr bad
          puts $report [join [lmap x [list [$inst getName] [$master getName] $pin [dict get $expected $pin] {} {} missing_pg_iterm] {clean $x}] "\t"]
        }
      }
    }
  } finally { close $report }
  foreach name [dict keys $required] {
    if {[dict get $net_counts $name] == 0} {
      incr bad
      fail pg_pins "no_connected_pg_iterms:$name"
    }
  }
  puts "IC_ATLAS_METRIC=pg_iterms_total=$total"
  puts "IC_ATLAS_METRIC=pg_pin_errors=$bad"
  set pg_pin_coverage [expr {$total > 0 && $bad == 0}]
  if {!$pg_pin_coverage} { fail pg_pins "incomplete_pin_coverage:errors=$bad" }
}

proc edb_extra::check_grid {block required work} {
  variable pg_tool_ok
  set ok 1
  set index 0
  foreach name [dict keys $required] {
    set type [dict get $required $name]
    set passed 0
    incr index
    if {[catch {
      set net [$block findNet $name]
      if {$net in {NULL {}}} { error "required_supply_missing:$name" }
      if {[$net getSigType] ne $type} { error "required_supply_type:$name" }
      tee -file $work/pg_$index.log [list check_power_grid -net $name -error_file $work/pg_$index.errors]
      set want [format {[INFO PSM-0040] All shapes on net %s are connected.} $name]
      set count 0
      foreach line [split [read_text $work/pg_$index.log] "\n"] {
        if {[string trim $line] eq $want} { incr count }
      }
      if {$count != 1} { error "missing_or_duplicate_connectivity_result:$name" }
      set passed 1
    } reason]} {
      set ok 0
      fail pg_grid $reason
    }
    puts "IC_ATLAS_PG_NET=$name;type=$type;passed=$passed"
  }
  set pg_tool_ok $ok
}

proc edb_extra::measure_ir {required work voltage} {
  variable ir_tool_ok
  variable ir_measured
  variable ir_valid
  variable pg_connectivity
  puts "IC_ATLAS_INFO=ir_source_type=FULL"
  puts "IC_ATLAS_INFO=ir_activity=library_default"
  set worst 0.0
  set count 0
  set all_ok 1
  set index 0
  foreach name [dict keys $required] {
    incr index
    set type [dict get $required $name]
    set nominal [expr {$type eq "POWER" ? $voltage : 0.0}]
    set passed 0
    if {[catch {
      set_pdnsim_net_voltage -net $name -voltage $nominal
      tee -file $work/ir_$index.log [list analyze_power_grid -net $name -source_type FULL -voltage_file $work/ir_$index.csv -error_file $work/ir_$index.errors]
      regular_input $work/ir_$index.csv
      set values {}
      set names {}
      foreach line [split [read_text $work/ir_$index.log] "\n"] {
        if {[regexp {^Net[[:space:]]*:[[:space:]]*(\S+)[[:space:]]*$} $line -> actual]} { lappend names $actual }
        if {[regexp {^Worstcase IR drop:[[:space:]]*(\S+)[[:space:]]+V[[:space:]]*$} $line -> value]} { lappend values $value }
      }
      if {$names ne [list $name] || [llength $values] != 1} { error "ir_result_identity_or_count:$name" }
      set drop [lindex $values 0]
      if {![finite $drop] || $drop < 0} { error "invalid_ir_drop:$name" }
      set worst [expr {max($worst, $drop)}]
      incr count
      set passed 1
      puts "IC_ATLAS_IR_NET=$name;type=$type;worst_drop_v=$drop"
    } reason]} {
      set all_ok 0
      fail ir $reason
    }
    puts "IC_ATLAS_IR_TOOL=$name;passed=$passed"
  }
  set ir_tool_ok $all_ok
  set ir_measured [expr {$all_ok && $count == [dict size $required]}]
  set ir_valid [expr {$ir_measured && $pg_connectivity}]
  if {$ir_measured} {
    puts "IC_ATLAS_METRIC=ir_worst_drop_v=$worst"
    puts "IC_ATLAS_METRIC=ir_drop_worst_mv=[expr {$worst * 1000.0}]"
  }
}

proc edb_extra::run {} {
  variable design_identity
  variable pg_connectivity
  variable pg_tool_ok
  variable pg_pin_coverage
  variable cdl_export
  set p [env_or PLATFORM_DIR /OpenROAD-flow-scripts/flow/platforms/sky130hd]
  set odb [env_or IC_ATLAS_ODB /app/out/6_final.odb]
  set out [env_or IC_ATLAS_ENDORSE_OUT /tmp/ic_atlas_extra]
  set gdir [env_or IC_ATLAS_GRADER_DIR /tests/measure]
  set sdc [env_or IC_ATLAS_SDC $gdir/measure.sdc]
  set top [env_or IC_ATLAS_TOP {}]
  name_ok $top
  set power [env_or IC_ATLAS_POWER_NETS VDD]
  set ground [env_or IC_ATLAS_GROUND_NETS VSS]
  if {[llength $power] == 0 || [llength $ground] == 0} { error empty_required_supply_list }
  set required [dict create]
  foreach type {POWER GROUND} nets [list $power $ground] {
    foreach name $nets {
      name_ok $name
      if {[dict exists $required $name]} { error "duplicate_required_supply:$name" }
      dict set required $name $type
    }
  }
  set run_ir [env_or IC_ATLAS_RUN_IR 0]
  if {$run_ir ni {0 1}} { error invalid_run_ir }
  set voltage [env_or IC_ATLAS_POWER_VOLTAGE 1.8]
  if {![finite $voltage] || $voltage <= 0} { error invalid_power_voltage }
  set tlef [env_or TECH_LEF $p/lef/sky130_fd_sc_hd.tlef]
  set sclef [env_or SC_LEF $p/lef/sky130_fd_sc_hd_merged.lef]
  set libs [env_or LIB_FILES [list $p/lib/sky130_fd_sc_hd__tt_025C_1v80.lib]]
  if {[llength $libs] == 0} { error empty_liberty_list }
  foreach path [concat [list $odb $sdc $tlef $sclef] $libs] { regular_input $path }
  set work $out/openroad_checks
  if {[path_present $work] || [path_present $out/reference.cdl]} { error stale_output_path }
  file mkdir $work
  read_lef $tlef
  read_lef $sclef
  foreach lib $libs { read_liberty $lib }
  # Capture PG definitions before read_db can replace the loaded LEF masters.
  set trusted [trusted_pg_masters]
  if {$run_ir} { set ir_technology [ir_technology_boundary] }
  read_db $odb
  set block [[[ord::get_db] getChip] getBlock]
  if {[$block getName] ne $top} { error "design_identity_mismatch:[clean [$block getName]]" }
  set design_identity 1
  read_sdc $sdc
  set_propagated_clock [all_clocks]
  puts "IC_ATLAS_INFO=extra_design=$top"
  puts "IC_ATLAS_METRIC=pg_required_nets=[dict size $required]"
  foreach net [$block getNets] {
    if {[$net getSigType] in {POWER GROUND} && ![dict exists $required [$net getName]]} {
      fail pg_nets "undeclared_supply_net:[clean [$net getName]]"
    }
  }
  if {[catch {check_pins $block $required $work $trusted} reason]} { fail pg_pins $reason }
  if {[catch {check_grid $block $required $work} reason]} { fail pg_grid $reason }
  variable failed
  set pg_connectivity [expr {!$failed && $pg_pin_coverage && $pg_tool_ok}]
  if {$run_ir} {
    if {[catch {install_ir_rc_model $ir_technology [env_or IC_ATLAS_RC_SETUP {}] $work} reason]} {
      fail ir_rc_model $reason
      puts "IC_ATLAS_INFO=ir_status=unqualified_trusted_rc_model_failed"
    } else {
      measure_ir $required $work $voltage
    }
  } else {
    puts "IC_ATLAS_INFO=ir_status=disabled_not_qualified"
  }
  if {[catch {
    set masters [env_or IC_ATLAS_CDL_MASTERS [list $p/cdl/sky130hd.cdl]]
    if {[llength $masters] == 0} { error empty_cdl_masters }
    foreach path $masters { regular_input $path }
    # Only this transient CDL export sees the new internal symbol, after PG/IR.
    foreach term [$block getBTerms] {
      set other [$block findNet [$term getName]]
      if {$other eq "NULL" || $other eq [$term getNet]} {continue}
      if {[llength [$other getBTerms]] != 0 || [$other getSigType] ne "SIGNAL"} {continue}
      set symbol "ICATLAS_CDL_INTERNAL_[$other getId]"
      if {[$block findNet $symbol] ne "NULL" || [$block findBTerm $symbol] ne "NULL"} {
        error "ambiguous CDL alias"
      }
      if {![$other rename $symbol] || [$block findNet $symbol] ne $other} {
        error "failed to preserve internal CDL net"
      }
      puts "ICATLAS_CDL_ALIAS $symbol"
    }
    write_cdl -masters $masters $work/reference.cdl.part
    regular_input $work/reference.cdl.part
    file rename $work/reference.cdl.part $out/reference.cdl
    set cdl_export 1
  } reason]} { fail cdl_export $reason }
}

if {[catch {edb_extra::run} reason]} { edb_extra::fail setup $reason }
foreach key {design_identity pg_connectivity pg_tool_ok pg_pin_coverage cdl_export ir_rc_model_valid ir_tool_ok ir_measured ir_valid} {
  puts "IC_ATLAS_SIGNOFF=$key=[set edb_extra::$key]"
}
puts "IC_ATLAS_EXTRA_DONE=1"
exit $edb_extra::failed
