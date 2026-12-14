# Work only on the normalized disposable qualification copy.  No PEX settings
# or paint in layout_f are changed by this file.
load port_check
select top cell
save port_check
file copy -force port_check.mag port_before.mag
set fp [open port_before.mag r]
set content [read $fp]
close $fp
set nativeScale [tech lambda]
set fileScale {1 1}
set section {}
set ordinal 0
set qp [open port_queries.tsv w]
puts $qp "@lambda\t$nativeScale"
set typeAliases [dict create]
set bp [open port_bare.mag w]
foreach line [split $content \n] {
    if {$line eq {}} {continue}
    if {[regexp {^<< ([A-Za-z_][A-Za-z0-9_]*) >>$} $line -> nextSection]} {
        set section $nextSection
        if {$section ni {labels properties end}} {
            dict set typeAliases $section [tech layers $section]
        }
    }
    if {$section ne {labels}} {puts $bp $line}
    if {[lindex $line 0] eq {magscale}} {set fileScale [lrange $line 1 2]}
    if {$section ne {labels} || [lindex $line 0] ni {rlabel flabel}} {continue}
    set layer [lindex $line 1]
    dict set typeAliases $layer [tech layers $layer]
    set k [expr {[lindex $line 2] eq {s} ? 3 : 2}]
    set rect {}
    foreach v [lrange $line $k [expr {$k+3}]] {
        set numerator [expr {$v * [lindex $fileScale 0] * [lindex $nativeScale 1]}]
        set denominator [expr {[lindex $fileScale 1] * [lindex $nativeScale 0]}]
        if {$denominator <= 0 || $numerator % $denominator != 0} {
            error {Label coordinates do not map exactly to native grid}
        }
        lappend rect [expr {$numerator / $denominator}]
    }
    set cx [expr {([lindex $rect 0] + [lindex $rect 2]) / 2}]
    set cy [expr {([lindex $rect 1] + [lindex $rect 3]) / 2}]
    foreach offset {{0 0} {0 -1} {-1 -1} {-1 0}} {
        set x [expr {$cx + [lindex $offset 0]}]
        set y [expr {$cy + [lindex $offset 1]}]
        select clear
        box values ${x}i ${y}i [expr {$x+1}]i [expr {$y+1}]i
        # Magic expands its PDK connectivity mask, including contacts and FET
        # gate types; no benchmark routing-layer list or shape approximation.
        select area "$layer,connect"
        set types {}
        foreach hit [lindex [what -list] 0] {
            set canonical [tech layers $hit]
            if {[llength $canonical] != 1} {error {Ambiguous native geometry type}}
            lappend types [lindex $canonical 0]
        }
        puts $qp "$ordinal\t$x\t$y\t[join $types { }]"
    }
    incr ordinal
}
close $bp
close $qp
select clear
select top cell
extract no unique
extract no resistance
extract no lumped
extract no capacitance
extract no coupling
extract all
file copy -force port_check.ext port_labeled.ext
set ep [open port_labeled.ext r]
while {[gets $ep line] >= 0} {
    if {![string match {port *} $line]} {continue}
    set shortType [lindex $line 7]
    dict set typeAliases $shortType [tech layers $shortType]
}
close $ep
set ap [open port_types.tsv w]
dict for {kind canonical} $typeAliases {puts $ap "$kind\t[join $canonical { }]"}
close $ap
load port_bare
select top cell
extract all
load port_check
select top cell
extract unique all
save port_check
puts PHYSICAL_PORT_CHECK_COMPLETED
quit -noprompt
