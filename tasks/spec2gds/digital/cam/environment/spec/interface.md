# `cam` — frozen module interface

This file freezes the module boundary. It is normative: the names, the
directions and the widths below are part of the contract and may not be
changed, extended or reordered by name. The behaviour behind this
boundary is specified in `/app/spec/functional.md`.

## 1. Module name and parameters

The top-level module shall be named **`cam`**.

`cam` shall be instantiable **with no parameter override at all**. It may
declare parameters, but every parameter must default to the frozen value
in the table below, so that

```verilog
cam dut ( .clk(clk), .rst(rst), /* ... */ );
```

elaborates to the frozen configuration. Declaring no parameters is
equally acceptable.

| quantity | frozen value | meaning |
|---|---|---|
| data width | **64** | width of a stored value and of a query |
| address width | **5** | width of a row address |
| number of rows | **32** | `2**5`; row addresses 0 … 31 |

The reason parameters must not be needed is that the module is elaborated
and simulated at its default parameters only; a parameterised
configuration that is reachable only through an override is not part of
the deliverable and will not be exercised.

## 2. Port list

Exactly these twelve ports, and no others:

| port | dir | width | type |
|---|---|---|---|
| `clk`          | input  | 1  | clock |
| `rst`          | input  | 1  | synchronous reset, active high |
| `write_addr`   | input  | 5  | row address for a write or delete |
| `write_data`   | input  | 64 | value to store on a write |
| `write_delete` | input  | 1  | 1 selects delete, 0 selects write |
| `write_enable` | input  | 1  | request a write/delete operation |
| `write_busy`   | output | 1  | 1 while no operation can be accepted |
| `compare_data` | input  | 64 | query value, searched every cycle |
| `match_many`   | output | 32 | one bit per row: this row holds the query |
| `match_single` | output | 32 | one-hot selection of the winning row |
| `match_addr`   | output | 5  | address of the winning row |
| `match`        | output | 1  | 1 if any row holds the query |

A conforming declaration, given verbatim so there is no ambiguity about
widths or ordering:

```verilog
module cam #(
    parameter DATA_WIDTH  = 64,
    parameter ADDR_WIDTH  = 5
)
(
    input  wire                     clk,
    input  wire                     rst,

    input  wire [ADDR_WIDTH-1:0]    write_addr,
    input  wire [DATA_WIDTH-1:0]    write_data,
    input  wire                     write_delete,
    input  wire                     write_enable,
    output wire                     write_busy,

    input  wire [DATA_WIDTH-1:0]    compare_data,
    output wire [2**ADDR_WIDTH-1:0] match_many,
    output wire [2**ADDR_WIDTH-1:0] match_single,
    output wire [ADDR_WIDTH-1:0]    match_addr,
    output wire                     match
);
```

Notes on the boundary:

* `match_many[i]` and `match_single[i]` refer to row `i`. Bit 0 is row 0.
* `output wire` versus `output reg` is free; so is adding extra
  parameters, as long as clause 1 holds.
* There is no clock enable, no second clock, and no asynchronous reset
  port. `clk` is the only clock and the design shall be synchronous to
  its **rising** edge.
* There is no output for occupancy, no error output, and no separate
  search-enable input. `compare_data` is searched unconditionally.

## 3. Clock and reset at the boundary

* All sequential state shall be clocked by the rising edge of `clk`.
* `rst` is **synchronous** and **active high**: it takes effect through
  the rising edge of `clk` that samples it as 1. No logic may use `rst`
  asynchronously.
* No signal other than `clk` may be used as a clock, and `clk` may not be
  gated by, inverted for, or divided down for any part of the design.
  A negative-edge-triggered flop anywhere in the design is a violation.

The reason for clause 3's last bullet is that the delivered design is
re-simulated as a gate-level netlist against a single-clock timing
constraint on `clk`; latches, generated clocks and negative-edge flops
are outside that constraint.
