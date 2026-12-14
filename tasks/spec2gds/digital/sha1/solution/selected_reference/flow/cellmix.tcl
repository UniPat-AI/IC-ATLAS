# cellmix.tcl -- area by master in an odb (CHK_ODB), for comparison with synthesis
source /app/pdk/setup.tcl
read_db $::env(CHK_ODB)
array set cnt {}
array set ar {}
foreach inst [[ord::get_db_block] getInsts] {
  set m [$inst getMaster]
  set n [$m getName]
  if { [regexp {fill|tap|endcap|decap} $n] } { continue }
  regsub {sky130_fd_sc_hd__} $n {} n
  if { ![info exists cnt($n)] } { set cnt($n) 0; set ar($n) 0 }
  incr cnt($n)
  set ar($n) [expr {$ar($n) + [$m getWidth] * [$m getHeight] / 1e6}]
}
foreach n [lsort [array names cnt]] {
  puts [format "MIX %-14s %5d %9.1f" $n $cnt($n) $ar($n)]
}
# inserted-buffer prefixes
array set pc {}
foreach inst [[ord::get_db_block] getInsts] {
  set nm [$inst getName]
  if { [regexp {^([a-z_]+?)[0-9_]*$} $nm -> pre] || [regexp {^([a-z]+)} $nm -> pre] } {
    set m [$inst getMaster]
    if { [regexp {fill|tap} [$m getName]] } { continue }
    if { ![info exists pc($pre)] } { set pc($pre) 0.0 }
    set pc($pre) [expr {$pc($pre) + [$m getWidth] * [$m getHeight] / 1e6}]
  }
}
foreach p [lsort [array names pc]] { puts [format "PFX %-20s %9.1f" $p $pc($p)] }
