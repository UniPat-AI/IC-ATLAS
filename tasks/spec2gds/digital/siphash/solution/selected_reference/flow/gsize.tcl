# /app/flow/gsize.tcl — greedy gate sizing on the worst setup paths.
# repair_timing stalls on some short paths (e.g. the combinational read path,
# where two adjacent gates must both grow before either move pays off). This
# pass walks the worst violating paths and, for every cell on them, tries each
# drive strength of the same family, keeping a swap only when the design WNS
# (then TNS) improves. Run detailed_placement afterwards.

proc gs_metric {} {
  # STA reports seconds; work in ns
  return [list [expr {[sta::worst_slack_cmd max] * 1e9}] [expr {[sta::total_negative_slack_cmd max] * 1e9}]]
}

proc gs_better {a b} {
  # a better than b: WNS up by >0.5 ps, or same WNS and TNS up by >1 ps
  set dw [expr {[lindex $a 0] - [lindex $b 0]}]
  if {$dw > 5e-4} { return 1 }
  if {$dw < -5e-4} { return 0 }
  return [expr {[lindex $a 1] - [lindex $b 1] > 1e-3}]
}

# replace_cell drops the estimated parasitics of the touched nets; rebuild them
proc gs_swap {inst lc} {
  replace_cell $inst $lc
  foreach p [get_pins -of $inst] {
    set n [get_nets -quiet -of $p]
    if {$n ne ""} { est::estimate_parasitic_net $n }
  }
}

proc gs_family {ref} {
  global gs_dont_use
  if {![regexp {^(sky130_fd_sc_hd__[a-z0-9]+)_([0-9]+)$} $ref -> base sz]} { return {} }
  set r {}
  foreach lc [get_lib_cells ${base}_*] {
    set n [get_name $lc]
    if {![regexp "^${base}_\[0-9\]+\$" $n]} continue
    set skip 0
    foreach p $gs_dont_use { if {[string match $p $n]} { set skip 1; break } }
    if {!$skip} { lappend r $lc }
  }
  return $r
}

# gs_run npaths passes: npaths worst endpoints per pass
proc gs_run {npaths passes} {
  global gs_dont_use
  set gs_dont_use $::env(DONT_USE_CELLS)
  set swaps 0
  for {set it 0} {$it < $passes} {incr it} {
    set cur [gs_metric]
    if {[lindex $cur 0] >= 0} break
    # collect the cells first: replace_cell invalidates the path objects
    set done [dict create]
    set insts {}
    foreach path [find_timing_paths -path_delay max -group_path_count $npaths -endpoint_path_count 1 -slack_max 0] {
      foreach pt [get_property $path points] {
        set pin [get_property $pt pin]
        if {[get_property $pin direction] ne "output"} continue
        set inst [get_cells -quiet -of $pin]
        if {$inst eq ""} continue
        set nm [get_full_name $inst]
        if {[dict exists $done $nm]} continue
        dict set done $nm 1
        lappend insts $inst
      }
    }
    set changed 0
    foreach inst $insts {
      set ref [get_property $inst ref_name]
      if {[string match *dlclkp* $ref] || [string match *clkbuf* $ref] || [string match *dlygate* $ref]} continue
      set best $ref; set bestm $cur
      foreach lc [gs_family $ref] {
        set n [get_name $lc]
        if {$n eq $ref} continue
        gs_swap $inst $lc
        set m [gs_metric]
        if {[gs_better $m $bestm]} { set best $n; set bestm $m }
      }
      if {$best ne [get_property $inst ref_name]} { gs_swap $inst [get_lib_cells $best] }
      if {$best ne $ref} { incr swaps; incr changed; set cur $bestm }
    }
    puts "gsize pass $it: wns [format %.3f [lindex $cur 0]] tns [format %.2f [lindex $cur 1]] swaps $changed"
    if {!$changed} break
  }
  puts "gsize total swaps $swaps"
}
