# Interface — `wb_adapter`

This file freezes the module name, the port list, and the parameter list. It is
normative: the synthesized top module must match it name for name, direction for
direction, and bit for bit. `/app/spec/functional.md` gives the behaviour.

## Top module

```
wb_adapter
```

One Verilog module named `wb_adapter` is the top. You may add submodules; the
top module's name and ports may not change.

## Parameters

All parameters must be declared with these names and these default values,
because the module is elaborated at its defaults.

| Parameter | Default | Meaning |
|---|---|---|
| `ADDR_WIDTH` | `32` | width of the address bus, in bits, on both ports |
| `WBM_DATA_WIDTH` | `32` | width of the master-side data bus, in bits |
| `WBM_SELECT_WIDTH` | `(WBM_DATA_WIDTH/8)` | width of the master-side byte select bus |
| `WBS_DATA_WIDTH` | `32` | width of the slave-side data bus, in bits |
| `WBS_SELECT_WIDTH` | `(WBS_DATA_WIDTH/8)` | width of the slave-side byte select bus |

At these defaults every bus on both ports is the same size, so
`ADDR_WIDTH = 32`, both data buses are 32 bits, and both select buses are 4 bits.
`/app/spec/functional.md` describes the behaviour required at exactly this
configuration and no other. The parameters exist so that the port declarations
read the same way as the interface they came from; nothing outside the module
overrides them, and no behaviour is required of any other parameter setting.

## Ports

22 ports. `clk` is the only clock. There is no other clock and no asynchronous
reset.

| Port | Dir | Width | Semantics |
|---|---|---|---|
| `clk` | input | 1 | Clock. Every port is sampled and every output changes on the rising edge. |
| `rst` | input | 1 | Reset, active high, synchronous to `clk`. |
| `wbm_adr_i` | input | `ADDR_WIDTH` (32) | Master-side address, Wishbone `ADR_I()`. Byte address. |
| `wbm_dat_i` | input | `WBM_DATA_WIDTH` (32) | Master-side write data, Wishbone `DAT_I()`. Little-endian: bits `8i+7:8i` are byte `i`. |
| `wbm_dat_o` | output | `WBM_DATA_WIDTH` (32) | Master-side read data, Wishbone `DAT_O()`. Little-endian, same byte order. |
| `wbm_we_i` | input | 1 | Master-side write enable, Wishbone `WE_I`. 1 = write, 0 = read. |
| `wbm_sel_i` | input | `WBM_SELECT_WIDTH` (4) | Master-side byte selects, Wishbone `SEL_I()`. Bit `i` selects byte `i`. |
| `wbm_stb_i` | input | 1 | Master-side strobe, Wishbone `STB_I`. Asserted to request one transfer. |
| `wbm_ack_o` | output | 1 | Master-side acknowledge, Wishbone `ACK_O`. Normal termination of a transfer. |
| `wbm_err_o` | output | 1 | Master-side error, Wishbone `ERR_O`. Error termination of a transfer. |
| `wbm_rty_o` | output | 1 | Master-side retry, Wishbone `RTY_O`. Retry termination of a transfer. |
| `wbm_cyc_i` | input | 1 | Master-side cycle, Wishbone `CYC_I`. Asserted for the duration of a bus cycle. |
| `wbs_adr_o` | output | `ADDR_WIDTH` (32) | Slave-side address, Wishbone `ADR_O()`. Byte address. |
| `wbs_dat_i` | input | `WBS_DATA_WIDTH` (32) | Slave-side read data, Wishbone `DAT_I()`. Little-endian. |
| `wbs_dat_o` | output | `WBS_DATA_WIDTH` (32) | Slave-side write data, Wishbone `DAT_O()`. Little-endian. |
| `wbs_we_o` | output | 1 | Slave-side write enable, Wishbone `WE_O`. |
| `wbs_sel_o` | output | `WBS_SELECT_WIDTH` (4) | Slave-side byte selects, Wishbone `SEL_O()`. Bit `i` selects byte `i`. |
| `wbs_stb_o` | output | 1 | Slave-side strobe, Wishbone `STB_O`. Asserted to request one transfer. |
| `wbs_ack_i` | input | 1 | Slave-side acknowledge, Wishbone `ACK_I`. |
| `wbs_err_i` | input | 1 | Slave-side error, Wishbone `ERR_I`. |
| `wbs_rty_i` | input | 1 | Slave-side retry, Wishbone `RTY_I`. |
| `wbs_cyc_o` | output | 1 | Slave-side cycle, Wishbone `CYC_O`. |

The `wbm_*` group is a Wishbone SLAVE interface: an external bus master drives
it. The `wbs_*` group is a Wishbone MASTER interface: it drives an external bus
slave. The suffixes name the peer, not the direction, which is why `wbm_adr_i`
is an input and `wbs_adr_o` is an output.

## Declaration

Declare the module exactly like this. Widths, order, and directions are fixed;
formatting is not.

```verilog
module wb_adapter #
(
    parameter ADDR_WIDTH = 32,
    parameter WBM_DATA_WIDTH = 32,
    parameter WBM_SELECT_WIDTH = (WBM_DATA_WIDTH/8),
    parameter WBS_DATA_WIDTH = 32,
    parameter WBS_SELECT_WIDTH = (WBS_DATA_WIDTH/8)
)
(
    input  wire                        clk,
    input  wire                        rst,

    input  wire [ADDR_WIDTH-1:0]       wbm_adr_i,
    input  wire [WBM_DATA_WIDTH-1:0]   wbm_dat_i,
    output wire [WBM_DATA_WIDTH-1:0]   wbm_dat_o,
    input  wire                        wbm_we_i,
    input  wire [WBM_SELECT_WIDTH-1:0] wbm_sel_i,
    input  wire                        wbm_stb_i,
    output wire                        wbm_ack_o,
    output wire                        wbm_err_o,
    output wire                        wbm_rty_o,
    input  wire                        wbm_cyc_i,

    output wire [ADDR_WIDTH-1:0]       wbs_adr_o,
    input  wire [WBS_DATA_WIDTH-1:0]   wbs_dat_i,
    output wire [WBS_DATA_WIDTH-1:0]   wbs_dat_o,
    output wire                        wbs_we_o,
    output wire [WBS_SELECT_WIDTH-1:0] wbs_sel_o,
    output wire                        wbs_stb_o,
    input  wire                        wbs_ack_i,
    input  wire                        wbs_err_i,
    input  wire                        wbs_rty_i,
    output wire                        wbs_cyc_o
);
```

Outputs may equally be declared `output reg`; nothing outside the module depends
on which form you choose.

## Coding constraints

* Synthesizable Verilog-2001 or SystemVerilog-2012. `iverilog -g2012` must
  accept the sources, and Yosys must synthesize them.
* No initial values on registers as a substitute for reset behaviour: the reset
  contract in `/app/spec/functional.md` §3 must hold on real hardware, where
  registers come up unknown. It is fine to write initial values in addition.
* No `$display`, `$finish`, `$readmemh`, delays, or other non-synthesizable
  constructs in the synthesized path.
* No latches and no gated or divided clocks. `clk` is the only clock; every
  register is clocked by its rising edge.
* No tri-state drivers, and no `x`/`z` assignments to outputs.
