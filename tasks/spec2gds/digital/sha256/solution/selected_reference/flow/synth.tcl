# /app/flow/synth.tcl -- Yosys synthesis for sha256 on sky130hd.
# Run: yosys -c /app/flow/synth.tcl
# Env knobs: SYN_OUT (netlist path), SYN_PERIOD (ABC delay target, ps),
#            SYN_ABC (speed|area), SYN_FA (1 = map full adders to fa cells),
#            SHA_R (rounds per cycle), SYN_ABC_RD / SYN_RD_PERIOD (read mux
#            ABC script and delay target)
yosys -import
source /app/pdk/setup.tcl
source /app/flow/lvs_dont_use.tcl

proc envor {n d} { if {[info exists ::env($n)] && $::env($n) ne ""} { return $::env($n) } ; return $d }
set out     [envor SYN_OUT /app/out/1_synth.v]
set period  [envor SYN_PERIOD 8000]
set abcsel  [envor SYN_ABC a3]
set use_fa  [envor SYN_FA 1]
set shaR    [envor SHA_R 2]
set use_ks  [envor SYN_KS 0]
set flowdir /app/flow
set lib [lindex $::env(LIB_FILES) 0]

set dont_use {}
foreach c $::env(DONT_USE_CELLS) { lappend dont_use -dont_use $c }

read_liberty -lib -overwrite $lib
set srcdir [envor SYN_SRC /app/src]
foreach f [lsort [glob $srcdir/*.v]] { read_verilog -defer -sv $f }
chparam -set R $shaR sha256
hierarchy -check -top sha256

set xmap {}
if {$use_ks} { set xmap [list -extra-map $flowdir/lcu_kogge_stone.v] }
synth -flatten -run :fine {*}$xmap
synth -top sha256 -run fine: -noabc {*}$xmap
chformal -remove
renames -wire
opt -purge

if {$use_fa} {
  extract_fa
  techmap -map $::env(ADDER_MAP_FILE)
  techmap
  opt -fast -purge
}

dfflibmap -liberty $lib {*}$dont_use
opt
setundef -zero

set constr [file rootname $out]_abc.constr
set fh [open $constr w]
puts $fh "set_driving_cell $::env(ABC_DRIVER_CELL)"
puts $fh "set_load $::env(ABC_LOAD_IN_FF)"
close $fh
set abcrd [envor SYN_ABC_RD speed]
set rdperiod [envor SYN_RD_PERIOD $period]
# the register read mux (combinational in->out path) is mapped for speed
set has_rd [expr {![catch {select -assert-any sha256_rdmux}]}]
select -clear
if {$has_rd} {
  abc -script $flowdir/abc_$abcrd.script -liberty $lib {*}$dont_use -constr $constr -D $rdperiod sha256_rdmux
  setattr -mod -unset keep_hierarchy sha256_rdmux
}
abc -script $flowdir/abc_$abcsel.script -liberty $lib {*}$dont_use -constr $constr -D $period sha256
flatten
opt_clean -purge

splitnets
opt_clean -purge
hilomap -singleton -hicell {*}$::env(TIEHI_CELL_AND_PORT) -locell {*}$::env(TIELO_CELL_AND_PORT)
insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
check -assert -mapped
tee -o [file rootname $out]_stat.txt stat -liberty $lib
write_verilog -noattr -noexpr -nohex -nodec $out
