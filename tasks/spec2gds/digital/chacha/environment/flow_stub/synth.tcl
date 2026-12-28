# /app/flow/synth.tcl — YOUR Yosys synthesis recipe. AUTHOR IT HERE.
#
# Run it yourself with:  yosys -c /app/flow/synth.tcl
#
# Contract:
#   - read your RTL from /app/src/*.v (+ *.sv)
#   - synthesize + technology-map to the sky130hd standard cells
#   - write a flat gate-level netlist your /app/flow/flow.tcl will place & route
#
# /app/pdk/setup.tcl exports the platform's Yosys hints as environment vars
# (source it, then read ::env(...) instead of hardcoding cell names):
#   LIB_FILES, ABC_DRIVER_CELL, ABC_LOAD_IN_FF, DONT_USE_CELLS,
#   LATCH_MAP_FILE, CLKGATE_MAP_FILE, ADDER_MAP_FILE,
#   TIEHI_CELL_AND_PORT, TIELO_CELL_AND_PORT, MIN_BUF_CELL_AND_PORTS.
# In a yosys -c script, pass every exclusion to each ABC mapping invocation:
#
#   source /app/pdk/setup.tcl
#   set excluded {}
#   foreach cell $::env(DONT_USE_CELLS) {
#       lappend excluded -dont_use $cell
#   }
#   yosys abc -liberty [lindex $::env(LIB_FILES) 0] {*}$excluded
#
# Keep your existing -D, -constr and other ABC arguments on that command.
# Explicit instantiation or later mapping must not introduce excluded cells.
#
# This stub is empty on purpose: an unmodified run writes no netlist and your
# flow will have nothing to place, so nothing is scored until you author it.

error "author /app/flow/synth.tcl before running it (this is an empty stub)"
