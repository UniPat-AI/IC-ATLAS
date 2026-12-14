set block [ord::get_db_block]
set driver [$block findInst _23009_]
lassign [$driver getLocation] x y
foreach inst [$block getInsts] {
    if {[string match eco_weight_buffer* [$inst getName]]} {
        $inst setOrient [$driver getOrient]
        $inst setLocation [expr {$x+[[$driver getMaster] getWidth]}] $y
        $inst setPlacementStatus PLACED
    }
}
