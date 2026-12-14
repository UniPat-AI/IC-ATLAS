export PLATFORM = sky130hd
export DESIGN_NAME = lfsr_crc
export DESIGN_NICKNAME = reference
export VERILOG_FILES = $(sort $(shell find /app/src -type f -name "*.v" -o -type f -name "*.sv"))
export SDC_FILE = /app/constraint.sdc
export CORE_UTILIZATION = 55
export PLACE_DENSITY_LB_ADDON = 0.10
