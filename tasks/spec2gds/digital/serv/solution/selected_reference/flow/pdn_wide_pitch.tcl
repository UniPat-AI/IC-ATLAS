add_global_connection -net VDD -inst_pattern {.*} -pin_pattern {^VPWR$} -power
add_global_connection -net VDD -inst_pattern {.*} -pin_pattern {^VPB$}
add_global_connection -net VSS -inst_pattern {.*} -pin_pattern {^VGND$} -ground
add_global_connection -net VSS -inst_pattern {.*} -pin_pattern {^VNB$}
global_connect
set_voltage_domain -name CORE -power VDD -ground VSS
define_pdn_grid -name core_grid -voltage_domains CORE -pins met5
add_pdn_stripe -grid core_grid -layer met1 -width 0.48 -pitch 5.44 -offset 0 -followpins
add_pdn_stripe -grid core_grid -layer met4 -width 1.6 -pitch 54.28 -offset 13.57
add_pdn_stripe -grid core_grid -layer met5 -width 1.6 -pitch 54.40 -offset 13.60
add_pdn_connect -grid core_grid -layers {met1 met4}
add_pdn_connect -grid core_grid -layers {met4 met5}
