# Ternary Matrix Accumulator

Run from `/app`:

```sh
bash flow/run.sh
```

The flow synthesizes `src/*.v` with Yosys/ABC, places and routes with OpenROAD,
and writes `out/6_final.odb`. It then runs `flow/verify.sh`. That script exports
the gate netlist, DEF, and CDL from the delivered database before simulation,
extraction, GDS generation, DRC, and device LVS. A successful run ends with
`LOCAL PASS` and leaves its measurements in `out/local_summary.txt`.

## Datapath

The decoder produces five `{active, negative}` weights. Three staggered banks
hold the fifteen weights, while three activation bytes pass through a delay
pipeline. Each of fifteen lanes holds three rotating 16-bit accumulators and
shares one signed adder across its three columns. Arithmetic is modulo 65536,
which preserves the required output bits even at the allowed signed limits.

The low seven bits are added first. Registered increment/decrement flags apply
the remaining signed correction to the upper nine bits at the next ring stage.
Zero weights stop their lane clocks for a complete three-cycle group. Four
synchronous reset edges flush the rings; readout clears them for the next
operation.

A one-hot selector advances once per three output bytes. Only the selected row
rotates during readout. A balanced NAND/AND tree selects its result, and a gated
output register captures byte zero on the `ena=0` edge and the next 44 bytes on
successive enabled edges. The input pipelines stop during readout.

## Physical Flow

The flow uses only the supplied sky130hd cells and platform setup. Local clock
branches serve the accumulator lanes; replicated input clock gates serve each
activation byte. Root CTS, setup/hold repair, antenna diodes, global routing,
detailed routing, fillers, and supply connections are explicit in the Tcl
scripts. Cells whose supplied CDL and GDS transistor decompositions disagree
under strict local LVS are excluded during synthesis and resizing.

`constraint.sdc` is an optimization target. Local reporting reloads the final
database with `/etc/ic_atlas/measure.sdc`, extracts and reads back SPEF, and uses
the gate simulation's VCD. These are local estimates, not official benchmark
results. The local effective period is 20 ns minus the measured setup slack.

## Verification

`tb/test.sv` covers all 243 encodings, signed activation extremes, multi-group
accumulation, the exact sum bounds, consecutive operations, and long sequences
that reach the bounds and cancel. Its default activity workload stays fixed
for comparisons. The stress mode is separate.

`tb/reset_interrupt.sv` interrupts every position of a transaction with exactly
four reset edges and checks the following operation. Both benches run on RTL
and the netlist freshly exported from the ODB.

The physical checks include placement, route completion, antenna, hold, slew,
capacitance, fanout, and VDD/VSS grids. GDS is assembled from the DEF and trusted
library geometry. The supplied BEOL/off-grid deck is used directly. The local
LVS adapter normalizes CDL short aliases and models the shared substrate from
the actual boundary and well geometry; device matching is not relaxed.

