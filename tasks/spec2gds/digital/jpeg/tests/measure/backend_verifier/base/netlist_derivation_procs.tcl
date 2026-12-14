




proc is_physical_only_master { master } {
  set physical_only_type_patterns [list \
    "COVER" "COVER_BUMP" "RING" "PAD_SPACER" "CORE_FEEDTHROUGH" \
    "CORE_SPACER" "CORE_ANTENNACELL" "CORE_WELLTAP" "ENDCAP*"]
  set master_type [$master getType]
  foreach pattern $physical_only_type_patterns {
    if { [string match $pattern $master_type] } { return 1 }
  }
  return 0
}

proc has_liberty_cell { master } {
  set master_name [$master getName]
  set lib_cells [get_lib_cells -quiet */$master_name]
  if { $lib_cells == {} } { return 0 }
  return 1
}

proc has_signal_pins { master } {
  foreach mterm [$master getMTerms] {
    set sig_type [$mterm getSigType]
    if { $sig_type != "POWER" && $sig_type != "GROUND" } { return 1 }
  }
  return 0
}

proc find_physical_only_masters { } {
  set db [::ord::get_db]
  set libs [$db getLibs]
  set physical_only_masters [list]
  foreach lib $libs {
    foreach master [$lib getMasters] {
      set master_name [$master getName]
      if { [is_physical_only_master $master] } {
        lappend physical_only_masters $master_name
        continue
      }
      if { [has_liberty_cell $master] == 0 } {
        if { [has_signal_pins $master] == 0 } {
          lappend physical_only_masters $master_name
        } else {
          puts "Warning: master $master_name has signal pins but no liberty cell"
        }
      }
    }
  }
  return $physical_only_masters
}

proc write_functional_verilog { path physical_only } {
  # Parse and serialize only. Preserve the OpenROAD writer output, which may
  # contain repeated identical wire declarations in hierarchical designs.
  if {[regexp {["\\\n\r]} $path]} { error "unsupported functional export path" }
  write_verilog -remove_cells $physical_only $path.raw
  set block [[[ord::get_db] getChip] getBlock]
  exec yosys -Q -T -p "read_verilog \"$path.raw\"; write_json \"$path.raw.json\"" > $path.parse.log 2>@1
  exec python3 [file join $::env(IC_ATLAS_GRADER_DIR) restore_bus_ports.py] $path.raw.json $path.buses.json [$block getName]
  set parse_script "read_json \"$path.buses.json\"; write_verilog -norename \"$path\""
  if {[info exists ::env(IC_ATLAS_ACTIVITY_CONNECTIVITY)] && $::env(IC_ATLAS_ACTIVITY_CONNECTIVITY) eq "1"} {
    append parse_script "; write_json \"$path.connectivity.json\""
    set port_file [open "$path.ports.txt" w]
    set block [[[ord::get_db] getChip] getBlock]
    foreach port [$block getBTerms] {
      set name [$port getName]
      if {[regexp {[\t\r\n]} $name]} { error "unsupported ODB port name" }
      puts $port_file $name
    }
    close $port_file
  }
  exec yosys -Q -T -p $parse_script >> $path.parse.log 2>@1
}

