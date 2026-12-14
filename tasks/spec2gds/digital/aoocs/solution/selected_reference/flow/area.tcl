source /app/pdk/setup.tcl
edb_read_lefs
read_db [expr {[info exists ::env(CHECK_ODB)] ? $::env(CHECK_ODB) : "/app/out/6_final.odb"}]
array set A {}; array set N {}
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]; set n [$m getName]
  set a [expr {[$m getWidth] * [$m getHeight] / 1.0e6}]
  regsub {sky130_fd_sc_hd__} $n {} n
  if {![info exists A($n)]} {set A($n) 0; set N($n) 0}
  set A($n) [expr {$A($n)+$a}]; incr N($n)
  set nm [$inst getName]
  foreach p {place clone rebuffer hold clkbuf clkload split ANTENNA wire} { if {[string match "${p}*" $nm] || [string match "*${p}*" $nm]} { if {![info exists G($p)]} {set G($p) 0}; set G($p) [expr {$G($p)+$a}]; break } }
}
foreach n [lsort [array names A]] { puts [format "%-20s %5d %9.1f" $n $N($n) $A($n)] }
parray G
