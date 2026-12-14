# write_cdl.tcl : CDL from a routed odb for LVS.
# ODB=... CDL=... [VNB_SPLIT=1] [GC=0] openroad -exit write_cdl.tcl
# VNB_SPLIT puts the cells' VNB pins on their own net (the stock deck extracts
# the p-substrate as a separate global net VNB: tapvpwrvgnd_1 has no 236/0).
source /app/pdk/setup.tcl
read_db $::env(ODB)
if {![info exists ::env(GC)] || $::env(GC)} { global_connect }
if {[info exists ::env(VNB_SPLIT)] && $::env(VNB_SPLIT)} {
  set blk [ord::get_db_block]
  set vnb [odb::dbNet_create $blk VNB]
  $vnb setSpecial
  $vnb setSigType GROUND
  foreach inst [$blk getInsts] {
    foreach it [$inst getITerms] {
      if {[[$it getMTerm] getName] eq "VNB"} { $it disconnect; $it connect $vnb }
    }
  }
}
write_cdl -masters /app/pdk/cdl/sky130hd.cdl $::env(CDL)
