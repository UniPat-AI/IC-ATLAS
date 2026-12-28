# /app/pdk/setup.tcl — sky130hd read/setup layer for the authored backend flow.
# SHIPPED READ-ONLY to the agent (root 0444). It defines the platform's tool
# variables and a few thin read helpers so your flow does not have to hardcode
# sky130 file names or RC/track geometry. It performs NO place-and-route itself:
# authoring the floorplan -> place -> CTS -> route -> finish orchestration in
# /app/flow/flow.tcl (OpenROAD) and the synthesis recipe in /app/flow/synth.tcl
# (Yosys) is your job.
#
# Usage from an OpenROAD flow.tcl:   source /app/pdk/setup.tcl
#   then call:  edb_read_lefs ; edb_read_libs ; read_verilog <netlist> ;
#               link_design <top> ; set_dont_use $::env(DONT_USE_CELLS) ;
#               read_sdc /app/constraint.sdc ;
#               source $::env(PLATFORM_DIR)/setRC.tcl ; ... (you author the rest)
# The kept platform helper TCLs you may `source` at the right moment:
#   $::env(PLATFORM_DIR)/setRC.tcl        layer/via RC + wire RC (needed before timing)
#   $::env(PLATFORM_DIR)/make_tracks.tcl  routing tracks (after initialize_floorplan)
#   $::env(PLATFORM_DIR)/tapcell.tcl      well-tap insertion (uses TAP_CELL_NAME)
#   $::env(PLATFORM_DIR)/pdn.tcl          power grid definition (then call pdngen)
#   $::env(PLATFORM_DIR)/fastroute.tcl    global-route layer bounds/adjustment

if { ![info exists ::env(PLATFORM_DIR)] || $::env(PLATFORM_DIR) eq "" } {
  set ::env(PLATFORM_DIR) /app/pdk
}
set _P $::env(PLATFORM_DIR)

# ---- Tech / libraries ----
set ::env(PLATFORM)  sky130hd
set ::env(PROCESS)   130
set ::env(TECH_LEF)  $_P/lef/sky130_fd_sc_hd.tlef
set ::env(SC_LEF)    $_P/lef/sky130_fd_sc_hd_merged.lef
set ::env(LIB_FILES) [list $_P/lib/sky130_fd_sc_hd__tt_025C_1v80.lib]

# ---- Synthesis cell hints (Yosys) ----
set ::env(TIEHI_CELL_AND_PORT)   {sky130_fd_sc_hd__conb_1 HI}
set ::env(TIELO_CELL_AND_PORT)   {sky130_fd_sc_hd__conb_1 LO}
set ::env(MIN_BUF_CELL_AND_PORTS) {sky130_fd_sc_hd__buf_4 A X}
set ::env(ABC_DRIVER_CELL)       sky130_fd_sc_hd__buf_1
set ::env(ABC_LOAD_IN_FF)        5
set ::env(LATCH_MAP_FILE)        $_P/cells_latch_hd.v
set ::env(CLKGATE_MAP_FILE)      $_P/cells_clkgate_hd.v
set ::env(ADDER_MAP_FILE)        $_P/cells_adders_hd.v
set ::env(FILL_CELLS) {sky130_fd_sc_hd__fill_1 sky130_fd_sc_hd__fill_2 sky130_fd_sc_hd__fill_4 sky130_fd_sc_hd__fill_8}

# Cells excluded from placement/opt (probe + low-power domain cells).
set ::env(DONT_USE_CELLS) [list \
  sky130_fd_sc_hd__probe_p_8 sky130_fd_sc_hd__probec_p_8 \
  sky130_fd_sc_hd__lpflow_bleeder_1 \
  sky130_fd_sc_hd__lpflow_clkbufkapwr_1 sky130_fd_sc_hd__lpflow_clkbufkapwr_16 \
  sky130_fd_sc_hd__lpflow_clkbufkapwr_2 sky130_fd_sc_hd__lpflow_clkbufkapwr_4 \
  sky130_fd_sc_hd__lpflow_clkbufkapwr_8 \
  sky130_fd_sc_hd__lpflow_clkinvkapwr_1 sky130_fd_sc_hd__lpflow_clkinvkapwr_16 \
  sky130_fd_sc_hd__lpflow_clkinvkapwr_2 sky130_fd_sc_hd__lpflow_clkinvkapwr_4 \
  sky130_fd_sc_hd__lpflow_clkinvkapwr_8 \
  sky130_fd_sc_hd__lpflow_decapkapwr_12 sky130_fd_sc_hd__lpflow_decapkapwr_3 \
  sky130_fd_sc_hd__lpflow_decapkapwr_4 sky130_fd_sc_hd__lpflow_decapkapwr_6 \
  sky130_fd_sc_hd__lpflow_decapkapwr_8 \
  sky130_fd_sc_hd__lpflow_inputiso0n_1 sky130_fd_sc_hd__lpflow_inputiso0p_1 \
  sky130_fd_sc_hd__lpflow_inputiso1n_1 sky130_fd_sc_hd__lpflow_inputiso1p_1 \
  sky130_fd_sc_hd__lpflow_inputisolatch_1 \
  sky130_fd_sc_hd__lpflow_isobufsrc_1 sky130_fd_sc_hd__lpflow_isobufsrc_16 \
  sky130_fd_sc_hd__lpflow_isobufsrc_2 sky130_fd_sc_hd__lpflow_isobufsrc_4 \
  sky130_fd_sc_hd__lpflow_isobufsrc_8 sky130_fd_sc_hd__lpflow_isobufsrckapwr_16 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_1 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_2 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_hl_isowell_tap_4 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_4 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_1 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_2 \
  sky130_fd_sc_hd__lpflow_lsbuf_lh_isowell_tap_4]

lappend ::env(DONT_USE_CELLS) \
    sky130_fd_sc_hd__a21oi_2 \
    sky130_fd_sc_hd__a21boi_2 \
    sky130_fd_sc_hd__a2111oi_2

# ---- Floorplan / place / route geometry ----
set ::env(PLACE_SITE)           unithd
set ::env(TAP_CELL_NAME)        sky130_fd_sc_hd__tapvpwrvgnd_1
set ::env(IO_PLACER_H)          met3
set ::env(IO_PLACER_V)          met2
set ::env(PLACE_DENSITY)        0.60
set ::env(MIN_ROUTING_LAYER)    met1
set ::env(MIN_CLK_ROUTING_LAYER) met3
set ::env(MAX_ROUTING_LAYER)    met5
set ::env(RCX_RULES)            $_P/rcx_patterns.rules
set ::env(FILL_CONFIG)          $_P/fill.json
set ::env(PWR_NETS_VOLTAGES)    {VDD 1.8}
set ::env(GND_NETS_VOLTAGES)    {VSS 0.0}

# ---- Thin read helpers (no orchestration) ----
proc edb_read_lefs {} {
  read_lef $::env(TECH_LEF)
  read_lef $::env(SC_LEF)
}
proc edb_read_libs {} {
  foreach lib $::env(LIB_FILES) { read_liberty $lib }
}

puts "\[edb\] sky130hd setup loaded (PLATFORM_DIR=$::env(PLATFORM_DIR))"
