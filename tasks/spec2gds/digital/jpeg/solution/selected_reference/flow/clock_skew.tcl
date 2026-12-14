set block [ord::get_db_block]
set groups {}
set stage 2
if {[info exists ::env(SKEW_STAGE)]} { set stage $::env(SKEW_STAGE) }
set pattern [format {quantizer\.(divide\[%d\]\.|(q|remn|div|idx|triple|sign_bit|val)\[%d\])} $stage [expr {$stage+1}]]
if {$stage == 3} { append pattern {|^magnitude\[|^quant_valid$} }
set prefix divider_skew
if {$stage != 2} { set prefix divider_skew_s$stage }
if {[info exists ::env(SKEW_GROUP)] && $::env(SKEW_GROUP) == "products"} {
    set pattern {^dot\.(products\[|final[01]\[)}
    set prefix products_skew
}
foreach inst [$block getInsts] {
    set q [$inst findITerm Q]
    set clk [$inst findITerm CLK]
    if {$q == "NULL" || $clk == "NULL"} { continue }
    set qnet [$q getNet]
    if {$qnet == "NULL"} { continue }
    set name [string map {\\ {}} [$qnet getName]]
    if {![regexp $pattern $name]} { continue }
    dict lappend groups [[$clk getNet] getName] $inst
}
set serial 0
set master [odb::dbDatabase_findMaster [ord::get_db] sky130_fd_sc_hd__clkbuf_8]
dict for {clock_name sinks} $groups {
    set source [$block findNet $clock_name]
    set net [odb::dbNet_create $block ${prefix}_net_$serial]
    $net setSigType CLOCK
    set buffer [odb::dbInst_create $block $master ${prefix}_buf_$serial]
    set xsum 0
    set ysum 0
    foreach sink $sinks {
        lassign [$sink getLocation] x y
        incr xsum $x
        incr ysum $y
        [$sink findITerm CLK] disconnect
        [$sink findITerm CLK] connect $net
    }
    $buffer setLocation [expr {$xsum/[llength $sinks]}] [expr {$ysum/[llength $sinks]}]
    $buffer setPlacementStatus PLACED
    [$buffer findITerm A] connect $source
    [$buffer findITerm X] connect $net
    puts "Delayed [llength $sinks] pipeline sinks from $clock_name"
    incr serial
}
if {$serial == 0} { error "No pipeline clocks found for $prefix" }
