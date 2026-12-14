# Defaults for the selected 228 um implementation.
foreach {name value} {
    NANO_CLOCKGATE 1
    NANO_ABC_PS 6000
    NANO_ABC_CONSTR 0
    NANO_CLOCK_NS 7
    NANO_FINAL_CLOCK_NS 5.3
    NANO_CLOCK_ADJUST 0
    NANO_DIE 228
    NANO_PAD 0
    NANO_ADJUST 0.20
    NANO_HIGH_METAL 1
    NANO_DENSITY 0.70
    NANO_TRIM_MARGIN 1
    NANO_TIGHT_CORE 0
    NANO_REFINE_PINS 1
    NANO_SMALL_CTS 1
    NANO_ROOT_CTS 1
    NANO_NO_NDR 1
    NANO_ANT_MARGIN 30
    NANO_NO_PORT_BUFFERS 1
    NANO_PORT_BUFFER sky130_fd_sc_hd__buf_2
} {
    if {![info exists ::env($name)]} { set ::env($name) $value }
}
