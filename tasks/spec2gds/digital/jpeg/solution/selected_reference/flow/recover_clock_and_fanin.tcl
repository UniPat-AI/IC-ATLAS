if {![info exists ::env(RECOVER_CLOCK)] || $::env(RECOVER_CLOCK)} {
    source /app/flow/recover_clock_drive.tcl
}
set ::env(FA_SLACK_MAX) 3.2
set ::env(FA_ENDPOINT_PATHS) 8
source /app/flow/remap_fulladders.tcl
