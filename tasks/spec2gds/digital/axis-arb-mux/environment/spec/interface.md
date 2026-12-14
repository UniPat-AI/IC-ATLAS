# Interface — `axis_arb_mux`

This file freezes the module name, the parameter list, and the port list. It is
normative: the synthesized top module must match it name for name, direction for
direction, and bit for bit. `/app/spec/functional.md` gives the behaviour.

## Top module

```
axis_arb_mux
```

One Verilog module named `axis_arb_mux` is the top. You may add as many
submodules as you like, with any names; the top module's name and ports may not
change.

## Parameters

All parameters must be declared with these names and these default values,
because the module is elaborated at its defaults and nothing outside it overrides
them.

| Parameter | Default | Meaning |
|---|---|---|
| `S_COUNT` | `4` | number of AXI4-Stream input interfaces |
| `DATA_WIDTH` | `8` | width of one input's `tdata`, and of the output's `tdata`, in bits |
| `KEEP_ENABLE` | `(DATA_WIDTH>8)` | evaluates to `0`: `tkeep` is not carried |
| `KEEP_WIDTH` | `((DATA_WIDTH+7)/8)` | evaluates to `1`: one `tkeep` bit per interface |
| `ID_ENABLE` | `0` | `tid` is not carried |
| `S_ID_WIDTH` | `8` | declared width of one input's `tid` |
| `M_ID_WIDTH` | `S_ID_WIDTH+$clog2(S_COUNT)` | evaluates to `10`: declared width of the output's `tid` |
| `DEST_ENABLE` | `0` | `tdest` is not carried |
| `DEST_WIDTH` | `8` | declared width of one interface's `tdest` |
| `USER_ENABLE` | `1` | `tuser` **is** carried |
| `USER_WIDTH` | `1` | width of one interface's `tuser` |
| `LAST_ENABLE` | `1` | `tlast` **is** carried |
| `UPDATE_TID` | `0` | the output `tid` is not overwritten with the input index |
| `ARB_TYPE_ROUND_ROBIN` | `0` | arbitration is a fixed priority, not a rotating one |
| `ARB_LSB_HIGH_PRIORITY` | `1` | input `0` is the highest priority |

At these defaults the frozen configuration is: four 8-bit input streams, one
8-bit output stream, `tuser` and `tlast` carried, `tkeep` / `tid` / `tdest` not
carried, and fixed-priority arbitration with input `0` highest.
`/app/spec/functional.md` describes the behaviour required at exactly this
configuration and no other. The parameters exist so the port declarations read
the same way as the interface family they come from; no behaviour is required of
any other parameter setting, and no reasonable guess about another setting should
change what you do at this one.

The three width parameters of fields that are not carried — `S_ID_WIDTH`,
`M_ID_WIDTH`, `DEST_WIDTH` — still set real port widths. The ports exist and are
the widths given below; what the defaults remove is any requirement to convey
information through them.

## Ports

18 ports, 149 bits in total. `clk` is the only clock. `rst` is synchronous; there
is no asynchronous reset and no second clock.

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `clk` | in | 1 | the only clock; everything is on its rising edge |
| `rst` | in | 1 | synchronous reset, active high |
| `s_axis_tdata` | in | 32 | four inputs' `tdata`, input `i` in bits `8i+7 : 8i` |
| `s_axis_tkeep` | in | 4 | four inputs' `tkeep`, input `i` in bit `i`; not carried |
| `s_axis_tvalid` | in | 4 | four inputs' `tvalid`, input `i` in bit `i` |
| `s_axis_tready` | out | 4 | four inputs' `tready`, input `i` in bit `i` |
| `s_axis_tlast` | in | 4 | four inputs' `tlast`, input `i` in bit `i` |
| `s_axis_tid` | in | 32 | four inputs' `tid`, input `i` in bits `8i+7 : 8i`; not carried |
| `s_axis_tdest` | in | 32 | four inputs' `tdest`, input `i` in bits `8i+7 : 8i`; not carried |
| `s_axis_tuser` | in | 4 | four inputs' `tuser`, input `i` in bit `i` |
| `m_axis_tdata` | out | 8 | the output stream's `tdata` |
| `m_axis_tkeep` | out | 1 | the output stream's `tkeep` |
| `m_axis_tvalid` | out | 1 | the output stream's `tvalid` |
| `m_axis_tready` | in | 1 | the output stream's `tready` |
| `m_axis_tlast` | out | 1 | the output stream's `tlast` |
| `m_axis_tid` | out | 10 | the output stream's `tid` |
| `m_axis_tdest` | out | 8 | the output stream's `tdest` |
| `m_axis_tuser` | out | 1 | the output stream's `tuser` |

The four input interfaces are packed into single vectors, one field per vector,
least-significant slice first. Input `i` is the set of bits at index `i` of every
one-bit-per-interface vector and at bits `8i+7 : 8i` of every eight-bit-per-
interface vector. `/app/spec/functional.md` calls that set "input `i`" throughout.

## Declaration

Copy this header verbatim. The parameter expressions are the frozen defaults, so
they must be written as expressions, not as the numbers they evaluate to.

```verilog
module axis_arb_mux #
(
    parameter S_COUNT = 4,
    parameter DATA_WIDTH = 8,
    parameter KEEP_ENABLE = (DATA_WIDTH>8),
    parameter KEEP_WIDTH = ((DATA_WIDTH+7)/8),
    parameter ID_ENABLE = 0,
    parameter S_ID_WIDTH = 8,
    parameter M_ID_WIDTH = S_ID_WIDTH+$clog2(S_COUNT),
    parameter DEST_ENABLE = 0,
    parameter DEST_WIDTH = 8,
    parameter USER_ENABLE = 1,
    parameter USER_WIDTH = 1,
    parameter LAST_ENABLE = 1,
    parameter UPDATE_TID = 0,
    parameter ARB_TYPE_ROUND_ROBIN = 0,
    parameter ARB_LSB_HIGH_PRIORITY = 1
)
(
    input  wire                          clk,
    input  wire                          rst,

    input  wire [S_COUNT*DATA_WIDTH-1:0] s_axis_tdata,
    input  wire [S_COUNT*KEEP_WIDTH-1:0] s_axis_tkeep,
    input  wire [S_COUNT-1:0]            s_axis_tvalid,
    output wire [S_COUNT-1:0]            s_axis_tready,
    input  wire [S_COUNT-1:0]            s_axis_tlast,
    input  wire [S_COUNT*S_ID_WIDTH-1:0] s_axis_tid,
    input  wire [S_COUNT*DEST_WIDTH-1:0] s_axis_tdest,
    input  wire [S_COUNT*USER_WIDTH-1:0] s_axis_tuser,

    output wire [DATA_WIDTH-1:0]         m_axis_tdata,
    output wire [KEEP_WIDTH-1:0]         m_axis_tkeep,
    output wire                          m_axis_tvalid,
    input  wire                          m_axis_tready,
    output wire                          m_axis_tlast,
    output wire [M_ID_WIDTH-1:0]         m_axis_tid,
    output wire [DEST_WIDTH-1:0]         m_axis_tdest,
    output wire [USER_WIDTH-1:0]         m_axis_tuser
);
```

Outputs may equally be declared `output reg`; nothing outside the module depends
on which form you choose. `` `default_nettype none `` is fine and is what the
declaration above is written for.

## Coding constraints

* Synthesizable Verilog-2001 or SystemVerilog-2012. `iverilog -g2012` must
  accept the sources, and Yosys must synthesize them.
* No initial values on registers as a substitute for reset behaviour: the reset
  contract in `/app/spec/functional.md` §3 must hold on real hardware, where
  registers come up unknown. Writing initial values in addition is fine.
* No `$display`, `$finish`, `$readmemh`, `$error`, delays, or other
  non-synthesizable constructs in the synthesized path.
* No latches, no gated clocks, no divided clocks. `clk` is the only clock and
  every register is clocked by its rising edge.
* No tri-state drivers, and no `x` or `z` assignments to outputs.
* No memory macros and no vendor primitives; standard-cell logic only.
