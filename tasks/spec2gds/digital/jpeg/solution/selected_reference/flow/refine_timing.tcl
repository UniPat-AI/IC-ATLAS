set ::env(FA_SLACK_MAX) 3.2
# These two bin-sum adders become critical after balancing the capture clocks.
set ::env(FA_FORCE) {dot.fa282.cell_fa dot.fa294.cell_fa}
source /app/flow/remap_fulladders.tcl
set ::env(SKEW_STAGE) 2
set ::env(SKEW_GROUP) divider
source /app/flow/clock_skew.tcl
set ::env(SKEW_STAGE) 3
source /app/flow/clock_skew.tcl
set ::env(SKEW_GROUP) products
source /app/flow/clock_skew.tcl
