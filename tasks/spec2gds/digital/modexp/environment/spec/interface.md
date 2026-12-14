# Montgomery product core — frozen interface

This file and `/app/spec/functional.md` are the contract. The interface below is
**frozen**: a submission may change anything inside the module, but the module
name, the port names, the port directions and the port widths must stay exactly
as written here. The measured netlist is re-simulated against a testbench that
binds by name to these ports and to nothing else, and the timing frame names
these ports, so a renamed, widened or dropped port is a measurement failure
rather than a design choice.

Your RTL goes in `/app/src/`, in as many files as you like. Exactly one module
in that set is named `montprod` and carries exactly the ports below; it is the
module everything else is measured through.

---

## 1. Module

```verilog
module montprod(
                input wire           clk,
                input wire           reset_n,

                input wire           calculate,
                output wire          ready,

                input       [7 : 0]  length,

                output wire [7 : 0]  opa_addr,
                input wire  [31 : 0] opa_data,

                output wire [7 : 0]  opb_addr,
                input wire  [31 : 0] opb_data,

                output wire [7 : 0]  opm_addr,
                input wire  [31 : 0] opm_data,

                output wire [7 : 0]  result_addr,
                output wire [31 : 0] result_data,
                output wire          result_we
               );
```

The module name is `montprod` and it takes **no parameters**. The netlist that
gets re-simulated at grading carries no parameter, so a parameterised top would
be measured at whatever value the elaboration happened to pick.

Copy the declaration above verbatim. Every identifier in it is part of the
frozen interface.

---

## 2. Ports

| port | dir | width | role |
|---|---|---|---|
| `clk` | in | 1 | single clock; the whole module is synchronous to its rising edge |
| `reset_n` | in | 1 | active-low reset (§3) |
| `calculate` | in | 1 | start request (§4) |
| `ready` | out | 1 | idle/complete flag (§4) |
| `length` | in | 8 | operand length in 32-bit words (§5) |
| `opa_addr` | out | 8 | read address into operand memory A |
| `opa_data` | in | 32 | read data from operand memory A |
| `opb_addr` | out | 8 | read address into operand memory B |
| `opb_data` | in | 32 | read data from operand memory B |
| `opm_addr` | out | 8 | read address into operand memory M |
| `opm_data` | in | 32 | read data from operand memory M |
| `result_addr` | out | 8 | write address into the result memory |
| `result_data` | out | 32 | write data into the result memory |
| `result_we` | out | 1 | write enable for the result memory |

Fourteen ports, no others. In particular there is **no** valid/strobe input on
the operand data ports, **no** error output, **no** interrupt and **no** second
clock. The complete output surface is `ready`, the three address buses, and the
result write port.

Note the spelling of the length port: it is `length`, not `len` or `size`. The
declaration above writes it as `input [7 : 0] length`, without the `wire`
keyword, which is an implicit net; `input wire [7 : 0] length` is the same port.
Either spelling is fine as long as the port name, direction and width match.

The testbenches compiled against your RTL open with `` `default_nettype wire ``
and set their own timescale, and they are compiled in the same unit as your
files. So a submission that sets `` `default_nettype none `` in its own files
should restore `` `default_nettype wire `` at the end of each file, and a
submission that sets a `` `timescale `` should expect the testbench's own to be
in force for the testbench's own delays.

---

## 3. Clock and reset

* One clock, `clk`. **Every** flip-flop in the design is clocked by its rising
  edge. There is no gated, divided, inverted or generated clock in the frozen
  interface, and the timing frame that measures the submission creates exactly
  one clock, on `clk`.
* `reset_n` is **active low**. Whether it is applied synchronously or
  asynchronously is a submission's choice inside the assertion window that §3 of
  `/app/spec/functional.md` states; that section is the whole reset protocol.

---

## 4. The two-wire handshake

`calculate` and `ready` are the whole control interface. There is no register
map, no command word and no status word.

* `ready` high means the core is idle and will accept a request — except in the
  accepting cycle itself, where it may still read high while `result_we` is low.
* `calculate` sampled high at a rising edge **while `ready` is high** starts one
  Montgomery product. That rising edge is the *accepting edge*.
* `ready` low means an operation is in progress; its return to high, from the
  second falling edge after the accepting edge on, means the result is written.

Timing, the free windows and the cycle-count band are in §4 of
`/app/spec/functional.md`.

---

## 5. The four memories

The core does not hold the operands. It reads them out of three externally
supplied memories and writes its result into a fourth. All four are 32 bits
wide and addressed by a byte-wide word address, so up to 256 words each.

**Read side** — `opa_data`, `opb_data`, `opm_data`. The environment is a
**synchronous, registered-read, one-cycle-latency** memory: the word presented on
a data port during a cycle is the word at the address the corresponding address
port carried in the *previous* cycle. Equivalently, the environment contains

```verilog
always @(posedge clk)
  opX_data <= memX[opX_addr];
```

for each of the three ports. There is no read enable, no ready and no way to
stall the environment; a read is unconditional and always takes exactly one
cycle. Nothing in the interface lets the core ask for a word sooner, so the
address a submission drives in one cycle is a commitment it can only use in the
next one.

**Write side** — `result_addr`, `result_data`, `result_we`. When `result_we` is
high at a rising edge, the environment stores `result_data` at `result_addr`.
`result_data` and `result_addr` are ignored when `result_we` is low.

Which words of each memory hold what, and the word ordering, are in §5 and §6 of
`/app/spec/functional.md`.

---

## 6. What the frozen interface does *not* fix

Everything behind the ports. Specifically, and deliberately:

* how much internal storage the design has, and how it is organised;
* how many operand reads happen per bit of the multiplier, and in what order the
  address buses are driven;
* how many clock cycles an operation takes, within the band of §4 of
  `/app/spec/functional.md`;
* the width of the internal adders and shifters, and whether the design carries
  one, two or no separate adders;
* the number of states in the control logic, and the module hierarchy — a
  submission may be one flat module or a dozen nested ones, as long as the
  top-level module is named `montprod` and carries exactly the ports above.
