# `chacha` — frozen module interface

This file freezes the module boundary. It is normative: the module name,
the port names, the directions and the widths below are part of the
contract and may not be changed, extended, renamed or dropped. The
behaviour behind this boundary is specified in
`/app/spec/functional.md`.

## 1. Module name and parameters

The top-level module shall be named **`chacha`**.

`chacha` shall be instantiable **with no parameter override at all**, i.e.

```verilog
chacha dut (.clk(clk), .reset_n(reset_n), /* ... */);
```

shall elaborate to the deliverable configuration. Declaring no parameters
is the simplest way to satisfy this; declaring parameters is also
acceptable as long as every one of them defaults to the value the
deliverable is meant to have. Nothing about the module is configurable
from the outside: the key is programmed through registers and may be 128
or 256 bits at run time, the round count is programmed through a
register, and the data block is always 512 bits, as fixed by the register
map in `/app/spec/functional.md` §2.

The reason parameters must not be needed is that the module is elaborated
and simulated at its default parameters only. A configuration that is
reachable only through an override is not part of the deliverable and will
not be exercised.

## 2. Port list

Exactly these seven ports, and no others:

| port | dir | width | meaning |
|---|---|---|---|
| `clk`        | input  | 1  | clock; the only clock in the design |
| `reset_n`    | input  | 1  | synchronous reset, active **low** |
| `cs`         | input  | 1  | chip select: 1 marks a bus cycle |
| `we`         | input  | 1  | write enable: with `cs`, 1 writes and 0 reads |
| `addr`       | input  | 8  | register address |
| `write_data` | input  | 32 | data to be written |
| `read_data`  | output | 32 | data read back, combinational |

A conforming declaration, given verbatim so there is no ambiguity about
widths or ordering:

```verilog
module chacha(
              input wire           clk,
              input wire           reset_n,
              input wire           cs,
              input wire           we,
              input wire [7 : 0]   addr,
              input wire [31 : 0]  write_data,
              output wire [31 : 0] read_data
             );
```

Notes on what is and is not free here:

* `output wire` versus `output reg` for `read_data` is free, and so is the
  order in which the ports are written in your source; connections are
  made by name.
* The address port is spelled `addr`. Not `address`, not `adr`.
* There is no clock enable, no second clock, no asynchronous reset port,
  no interrupt, no error output, and **no `ready` or `valid` port**. All
  status is read through the STATUS register defined in
  `/app/spec/functional.md` §2. `read_data` is the entire output surface
  of the module.
* There is no write-acknowledge and no wait-state mechanism. Every bus
  cycle completes in the cycle it is presented in; the core may never
  stall the bus, not even while an operation is in flight.
* Bit numbering inside the 32-bit words is byte-oriented and is specified
  in `/app/spec/functional.md` §3. It is part of the contract, not a free
  choice.

## 3. The bus timing at the boundary

`read_data` shall be **combinational** in `cs`, `we`, `addr` and the
readable state: the value a read cycle returns is the value present
during that same cycle, not one captured at its end.

Concretely, with cycle numbering as defined in
`/app/spec/functional.md`: if `cs` is 1, `we` is 0 and `addr` holds *A*
throughout cycle *n*, then `read_data` shall hold the value that
`/app/spec/functional.md` §2 assigns to address *A* throughout cycle *n*,
except for a settling interval after each of the four inputs changes.
Reads are sampled well inside the cycle rather than at its edges, so
propagation delay through the read path is not a problem; a read that is
only correct in the *following* cycle is a violation.

There is no read strobe and no read data valid. A read has no side
effects whatsoever: it may not clear a flag, advance a pointer, consume a
result or start an operation.

## 4. Clock and reset at the boundary

* All sequential state shall be clocked by the **rising** edge of `clk`.
* `reset_n` is **synchronous** and **active low**: it takes effect through
  the rising edge of `clk` that samples it as 0. No logic may use
  `reset_n` asynchronously — in particular it may not appear in the event
  list of an `always` block.
* No signal other than `clk` may be used as a clock, and `clk` may not be
  gated by, inverted for, or divided down for any part of the design.
  A negative-edge-triggered flop anywhere in the design is a violation,
  and so is a level-sensitive latch.
* Every flip-flop whose value can be observed through `read_data`, and
  every flip-flop that gates the acceptance of a command, shall be driven
  to a defined value by reset. A flop that is only ever initialised by an
  `initial` block or by a declaration initialiser holds an unknown value
  in a gate-level netlist, and an unknown value that reaches `read_data`
  is a failure of the contract in `/app/spec/functional.md` §4.

The reason for the last two clauses is that the delivered design is
re-simulated as a gate-level netlist against a single-clock timing
constraint on `clk`, starting from an all-unknown state and using only
`reset_n` to bring the design up. Latches, generated clocks and
negative-edge flops are outside that constraint, and declaration
initialisers do not survive synthesis.
