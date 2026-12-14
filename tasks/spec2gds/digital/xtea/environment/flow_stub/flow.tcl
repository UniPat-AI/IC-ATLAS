# /app/flow/flow.tcl — YOUR OpenROAD place-and-route recipe. AUTHOR IT HERE.
#
# Run it yourself with:  openroad -exit /app/flow/flow.tcl
#
# Contract — produce a routed, finished database at:
#   /app/out/6_final.odb        (REQUIRED — the single deliverable the grader endorses)
#   /app/out/6_final.def        (recommended; the grader can also derive it)
#   /app/out/6_final.spef       (NOT scored — see below; write one only if your
#                                own flow reads it back)
#
# `source /app/pdk/setup.tcl` first — it sets PLATFORM_DIR and every platform
# tool var, and gives you two read helpers: `edb_read_lefs` and `edb_read_libs`.
# The kept platform helper TCLs you may source at the right stage:
#   $::env(PLATFORM_DIR)/setRC.tcl        RC (source before timing)
#   $::env(PLATFORM_DIR)/make_tracks.tcl  routing tracks (after initialize_floorplan)
#   $::env(PLATFORM_DIR)/tapcell.tcl      well taps
#   $::env(PLATFORM_DIR)/pdn.tcl          power grid (then pdngen)
#   $::env(PLATFORM_DIR)/fastroute.tcl    global-route layer bounds
#
# A complete flow authors: read netlist+libs -> link -> read_sdc
# /app/constraint.sdc -> floorplan -> IO/tap/PDN -> global+detail place ->
# CTS -> global+detail route -> parasitics -> write_db /app/out/6_final.odb.
#
# The grader independently endorses your .odb: real-deck klayout DRC, STA-on-odb
# signoff (hold/DRV/antenna/route/place), and GL-sim of a netlist IT derives
# from your .odb against a hidden testbench. A database with backend violations
# or a functional mismatch scores 0.
#
# It also extracts parasitics itself, from your .odb, with the platform's own
# extraction deck — the same operation on every database it scores. A
# `6_final.spef` sitting next to your .odb is never read. Both timing and power
# are computed from those parasitics, so which deck the RC comes from is not an
# input a submission gets to choose. Writing one costs you flow time and buys no
# score; it is still worth writing if your own flow reads it back to report its
# own timing and power.
#
# This stub is empty on purpose.

error "author /app/flow/flow.tcl before running it (this is an empty stub)"
