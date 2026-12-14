# `i2c_master_axil` — interface specification (normative, frozen)

This file freezes the module boundary. Names, directions and widths below are
exact and must be reproduced character-for-character in the implementation; the
module is instantiated **by port name**, so a renamed, missing or extra port is a
build failure, not a warning.

Behaviour is specified in `functional.md`. Where this file states a width or a
direction and `functional.md` describes what the signal does, the two are
describing the same contract.

## 1. Module

```verilog
module i2c_master_axil #
(
    parameter DEFAULT_PRESCALE = 1,
    parameter FIXED_PRESCALE = 0,
    parameter CMD_FIFO = 1,
    parameter CMD_FIFO_DEPTH = 32,
    parameter WRITE_FIFO = 1,
    parameter WRITE_FIFO_DEPTH = 32,
    parameter READ_FIFO = 1,
    parameter READ_FIFO_DEPTH = 32
)
(
    input  wire        clk,
    input  wire        rst,

    /*
     * Host interface
     */
    input  wire [3:0]  s_axil_awaddr,
    input  wire [2:0]  s_axil_awprot,
    input  wire        s_axil_awvalid,
    output wire        s_axil_awready,
    input  wire [31:0] s_axil_wdata,
    input  wire [3:0]  s_axil_wstrb,
    input  wire        s_axil_wvalid,
    output wire        s_axil_wready,
    output wire [1:0]  s_axil_bresp,
    output wire        s_axil_bvalid,
    input  wire        s_axil_bready,
    input  wire [3:0]  s_axil_araddr,
    input  wire [2:0]  s_axil_arprot,
    input  wire        s_axil_arvalid,
    output wire        s_axil_arready,
    output wire [31:0] s_axil_rdata,
    output wire [1:0]  s_axil_rresp,
    output wire        s_axil_rvalid,
    input  wire        s_axil_rready,

    /*
     * I2C interface
     */
    input  wire        i2c_scl_i,
    output wire        i2c_scl_o,
    output wire        i2c_scl_t,
    input  wire        i2c_sda_i,
    output wire        i2c_sda_o,
    output wire        i2c_sda_t
);
```

Top module name: **`i2c_master_axil`**. Clock port: **`clk`**. There are
**twenty-seven ports** (`clk` plus twenty-six others) and eight parameters — the
same twenty-seven rows as the port table in §3, and the same eight rows as §2.

## 2. Parameters

All eight parameters shall be declared, in the order and with the default values
shown above. Every requirement in `functional.md` is written for, and every check
is performed at, the **default values**; other values are permitted but never
required, and behaviour at other values is outside the contract (`functional.md`
§12).

| parameter | default | meaning |
|---|---|---|
| `DEFAULT_PRESCALE` | `1` | value the `Prescale` register holds after reset |
| `FIXED_PRESCALE` | `0` | when non-zero, the `Prescale` register is read-only |
| `CMD_FIFO` | `1` | when non-zero, commands are queued |
| `CMD_FIFO_DEPTH` | `32` | command queue capacity, in commands |
| `WRITE_FIFO` | `1` | when non-zero, write data bytes are queued |
| `WRITE_FIFO_DEPTH` | `32` | write-data queue capacity, in bytes |
| `READ_FIFO` | `1` | when non-zero, read data bytes are queued |
| `READ_FIFO_DEPTH` | `32` | read-data queue capacity, in bytes |

## 3. Port table

| port | dir | width | requirement |
|---|---|---|---|
| `clk` | in | 1 | [R003] |
| `rst` | in | 1 | [R004] [R005] |
| `s_axil_awaddr` | in | 4 | [R011] |
| `s_axil_awprot` | in | 3 | [R018] |
| `s_axil_awvalid` | in | 1 | [R010] |
| `s_axil_awready` | out | 1 | [R010] |
| `s_axil_wdata` | in | 32 | [R010] [R020]–[R023] |
| `s_axil_wstrb` | in | 4 | [R012] |
| `s_axil_wvalid` | in | 1 | [R010] |
| `s_axil_wready` | out | 1 | [R010] |
| `s_axil_bresp` | out | 2 | [R013] |
| `s_axil_bvalid` | out | 1 | [R010] |
| `s_axil_bready` | in | 1 | [R010] |
| `s_axil_araddr` | in | 4 | [R011] |
| `s_axil_arprot` | in | 3 | [R018] |
| `s_axil_arvalid` | in | 1 | [R014] |
| `s_axil_arready` | out | 1 | [R014] |
| `s_axil_rdata` | out | 32 | [R016] [R020]–[R023] |
| `s_axil_rresp` | out | 2 | [R015] |
| `s_axil_rvalid` | out | 1 | [R014] |
| `s_axil_rready` | in | 1 | [R014] |
| `i2c_scl_i` | in | 1 | [R050] [R060] |
| `i2c_scl_o` | out | 1 | [R050] |
| `i2c_scl_t` | out | 1 | [R051] |
| `i2c_sda_i` | in | 1 | [R050] [R057] |
| `i2c_sda_o` | out | 1 | [R050] |
| `i2c_sda_t` | out | 1 | [R051] |

## 4. Signal grouping

* **Clock and reset** — `clk`, `rst`. One clock domain; everything in this module
  is synchronous to `clk` ([R003]) and `rst` is synchronous and active-high
  ([R004]).
* **Host interface** — the nineteen `s_axil_*` ports form one AXI4-Lite slave
  port with a 4-bit address and a 32-bit data path, i.e. four word registers.
  Channel rules are in `functional.md` §4, the register map in §5.
* **I2C interface** — six ports carrying two open-drain bus wires. For each wire
  there is one input (the value present on the wire), one output value and one
  output enable; the encoding is fixed by [R050] and [R051]. There is no separate
  bidirectional port: the pad or the wired-AND is outside this module.

No other port exists. In particular there is no interrupt output, no separate
configuration port and no test port; the `Prescale` register in §5 is the only
configuration input.
