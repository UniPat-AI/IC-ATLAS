# Interface contract — `serv_synth_wrapper`

This file freezes the module boundary. Nothing here may be renamed, resized,
reordered in width, or given a different direction: the submitted design is
synthesised, placed and routed, and the resulting gate-level netlist is
re-simulated against a testbench that instantiates the port list below by name.
A missing or misspelled port is a compile failure of that testbench, which is
scored as a total functional failure.

Observable behaviour — what the design must *compute* — is in
`/app/spec/functional.md`; this file is the boundary only. Tags `[R0nn]` are unique across the two files.


## 1. Module

```verilog
module serv_synth_wrapper (
   input  wire        clk,
   input  wire        i_rst,
   input  wire        i_timer_irq,
   output wire [31:0] o_ibus_adr,
   output wire        o_ibus_cyc,
   input  wire [31:0] i_ibus_rdt,
   input  wire        i_ibus_ack,
   output wire [31:0] o_dbus_adr,
   output wire [31:0] o_dbus_dat,
   output wire [3:0]  o_dbus_sel,
   output wire        o_dbus_we,
   output wire        o_dbus_cyc,
   input  wire [31:0] i_dbus_rdt,
   input  wire        i_dbus_ack,
   output wire [9:0]  o_waddr,
   output wire [1:0]  o_wdata,
   output wire        o_wen,
   output wire [9:0]  o_raddr,
   input  wire [1:0]  i_rdata);
```

`[R001]` Nineteen ports, exactly these names. `reg`/`wire` on an output is free; the
declared width and direction are not.

`[R002]` The module is instantiated **with no parameter override**. Parameters may exist,
but every default must already be the configuration being graded, because the
netlist that is re-simulated carries no parameters at all. Do not require a
`defparam`, a top-level generic, or a `` `define `` supplied from a command line.

`[R003]` All Verilog sources ship as `/app/src/*.v` in one flat directory, so no two files
may share a basename and an `` `include `` of a file outside that directory will
not resolve. `[R004]` The design must be synthesisable: no delays, no `initial` blocks
relied upon for correctness, no system tasks, no multi-driven nets, no
`` `ifdef ``-gated behaviour that changes what the netlist does.


## 2. Clock and reset

`[R005]` `clk` is the single clock. Every flop in the design is clocked on its **rising**
edge; there is no second clock, no derived clock, no gated clock domain that the
graded netlist would present as a second clock, and no negative-edge storage.

`[R006]` `i_rst` is **synchronous and active high**. It is sampled on the rising edge of
`clk` like any other input, and it is released only at a falling edge, so it is
always stable across the edge that samples it.

* `[R007]` The environment holds `i_rst` at 1 for at least four rising edges of `clk`
  before releasing it. A design that needs more than four is out of contract.
* `[R008]` From the second rising edge of an assertion onward, and for as long as the
  assertion lasts, `o_ibus_cyc` and `o_dbus_cyc` must both be 0. The first
  rising edge is exempt so that a design coming up from an all-unknown state has
  one edge in which to settle.
* `[R009]` The first instruction fetch after release presents `o_ibus_adr = 32'h0000_0000`.
  Reset therefore also defines the reset vector; see `/app/spec/functional.md`
  section 2.
* `[R010]` `i_rst` may be asserted again at any time, and must re-establish the same *specified* state:
  `[R008]`, `[R009]` and section 2 of `/app/spec/functional.md` hold again, while whatever that section
  leaves unspecified after reset may carry over. Each program is run from a fresh assertion.

There is no asynchronous reset port and no reset-release synchroniser to build:
`i_rst` is already synchronous to `clk`.


## 3. Instruction bus

`[R011]` A three-wire request / one-wire acknowledge port, one 32-bit read per
fetch. Instruction fetches are reads only; there is no instruction write path.

| port | dir | meaning |
|---|---|---|
| `o_ibus_adr[31:0]` | out | byte address of the instruction word. Bits [1:0] are always 0. |
| `o_ibus_cyc` | out | 1 while a fetch is outstanding. |
| `i_ibus_rdt[31:0]` | in | the instruction word, valid only in the acknowledge cycle. |
| `i_ibus_ack` | in | 1 for exactly one cycle, acknowledging the outstanding fetch. |

Rules the design must obey:

1. `[R012]` To fetch, drive `o_ibus_adr` and raise `o_ibus_cyc`. Both must be held
   unchanged until the rising edge at which `i_ibus_ack` is 1. Changing
   `o_ibus_adr` while `o_ibus_cyc` is 1 and `i_ibus_ack` is 0 is illegal.
2. `[R013]` `i_ibus_rdt` is guaranteed valid at the rising edge at which `i_ibus_ack` is 1, and
   at no other edge: nothing may be assumed about it before or after that edge. A design that
   needs the instruction word later must capture it at that edge.
3. `[R014]` `o_ibus_cyc` may go low in the cycle after the acknowledge, or stay high to
   request the next fetch immediately.

Rules the environment guarantees, which the design may rely on:

4. `[R015]` The environment samples a fetch request at the first rising edge at which
   `o_ibus_cyc` is 1 **and** `i_ibus_ack` is 0, and answers with
   `i_ibus_ack = 1` and valid `i_ibus_rdt` for exactly the next cycle. A fetch
   therefore takes one wait state, and `i_ibus_ack` is never 1 for two
   consecutive cycles.
5. `[R016]` `i_ibus_ack` is never 1 while `o_ibus_cyc` is 0.
6. `[R017]` There is no error response and no timeout. Every fetch is answered.


## 4. Data bus

The same handshake, plus a write direction and byte lanes.

| port | dir | meaning |
|---|---|---|
| `o_dbus_adr[31:0]` | out | byte address of the accessed word. Bits [1:0] are always 0. |
| `o_dbus_dat[31:0]` | out | write data, positioned in the addressed word's byte lanes. |
| `o_dbus_sel[3:0]` | out | byte lane mask; bit *n* selects `o_dbus_dat[8n+7 : 8n]`. |
| `o_dbus_we` | out | 1 for a write, 0 for a read. |
| `o_dbus_cyc` | out | 1 while a data access is outstanding. |
| `i_dbus_rdt[31:0]` | in | the whole 32-bit word at `o_dbus_adr`, valid only in the acknowledge cycle. |
| `i_dbus_ack` | in | 1 for exactly one cycle, acknowledging the outstanding access. |

Rules the design must obey:

1. `[R018]` `o_dbus_adr` is the address of the containing **word**, with bits [1:0] zero,
   never the byte address of a sub-word access. The position within the word is
   carried by `o_dbus_sel` alone.
2. `[R019]` `o_dbus_adr`, `o_dbus_dat`, `o_dbus_sel` and `o_dbus_we` must be held
   unchanged from the cycle in which `o_dbus_cyc` rises until the rising edge at
   which `i_dbus_ack` is 1.
3. `[R020]` For a write, the bytes to be written must appear in `o_dbus_dat` at the byte
   position they occupy in the addressed word, and `o_dbus_sel` must select
   exactly those lanes. Data outside the selected lanes is ignored, so it may be
   anything, including a replication of the written bytes.
4. `[R021]` For a read, `o_dbus_we` is 0 and `o_dbus_sel` is not interpreted: the whole
   word is returned. Extracting and sign-extending the requested part is the
   design's job.
5. `[R022]` The design must not issue a data access and an instruction fetch that it
   cannot both hold. The two ports are independent and may be outstanding at the
   same time.

Rules the environment guarantees:

6. `[R023]` Same as instruction-bus rules 4, 5 and 6: one wait state, a single-cycle
   acknowledge, never acknowledged while `o_dbus_cyc` is 0, always answered.
7. `[R024]` A write is committed at the acknowledging edge, in the selected lanes only.
8. `[R025]` `i_dbus_rdt` reflects committed writes: a read of a word written by an
   earlier acknowledged store returns the stored value.


## 5. Register-file RAM port

`[R026]` The register file is **not** inside this module. It is an external synchronous
RAM the environment provides, and the five ports below are how the design uses
it. This is what makes the module small; it is also how the graded testbench
observes architectural register state, so the encoding is normative.

| port | dir | meaning |
|---|---|---|
| `o_waddr[9:0]` | out | write address, sampled every rising edge. |
| `o_wdata[1:0]` | out | write data, sampled every rising edge. |
| `o_wen` | out | 1 to commit `o_wdata` to `o_waddr` at this rising edge. |
| `o_raddr[9:0]` | out | read address, sampled every rising edge. |
| `i_rdata[1:0]` | in | data read from the address presented one cycle earlier. |

`[R027]` The RAM the environment models is exactly this:

```
576 words of 2 bits, one write port and one read port, both synchronous to clk.

  at every rising edge:  if (o_wen) ram[o_waddr] <= o_wdata;
                         i_rdata_raw <= ram[o_raddr];
                         zero        <= (o_raddr[9:4] == 6'd0);
  i_rdata = zero ? 2'b00 : i_rdata_raw;
```

Consequences the design must be built around:

1. `[R028]` **The read port has no enable.** There is no `o_ren` output. The environment
   reads at *every* rising edge, using whatever `o_raddr` shows. Presenting a
   don't-care read address is harmless as long as its register-index field is a
   defined value not above 35 (consequence 5); expecting the read not to happen
   at all is not.
2. `[R029]` **Read latency is exactly one cycle, and there is no write bypass.**
   `i_rdata` at edge *n+1* is the word that `o_raddr` selected at edge *n*, as it
   stood *before* any write committed at edge *n*. A word written at edge *n* is
   therefore first returned by a read addressed at edge *n+1*, appearing on
   `i_rdata` at edge *n+2*. There is no combinational read path: `i_rdata` never
   depends on `o_raddr` in the same cycle.
3. `[R030]` **A read whose register-index field is zero returns `2'b00`.** The design does
   not have to special-case register `x0` on the read side. It must still not
   *rely* on the RAM refusing writes to index 0 — the RAM has no such guard, and
   the graded testbench inspects the stored words directly (see
   `/app/spec/functional.md` section 4).
4. `[R031]` Address layout, which is the load-bearing part:

   ```
   o_waddr = { register_index[5:0], word_index[3:0] }
   o_raddr = { register_index[5:0], word_index[3:0] }

   address = register_index * 16 + word_index
   word_index j holds bits [2*j+1 : 2*j] of that register, j = 0 .. 15
   ```

   so bits [1:0] of a register live at `register_index*16 + 0`, bits [3:2] at
   `+1`, and bits [31:30] at `+15`.

5. `[R032]` Register indices:

   | index | register |
   |---|---|
   | 0 .. 31 | general-purpose registers `x0` .. `x31` |
   | 32 | `mscratch` |
   | 33 | `mtvec` |
   | 34 | `mepc` |
   | 35 | `mtval` |

   `register_index` is six bits wide, so 36 .. 63 are encodable, but the
   environment's RAM has only 576 words and nothing above 35 exists in it.
   A `register_index` above 35 must never appear on `o_waddr` while `o_wen` is
   high, and must never appear on `o_raddr` at all: such a read returns undefined
   data on `i_rdata` rather than being ignored, because there is no read enable
   to suppress it.

6. `[R033]` The environment clears all 576 words to zero before releasing reset for each
   program. Every general-purpose register and each of the four CSRs above
   therefore starts at 0, and the design need not — and must not attempt to —
   initialise them itself.


## 6. Timer interrupt input

`[R034]` `i_timer_irq` is a level input. It is the machine timer interrupt pending
condition, i.e. the value of `mip.MTIP` as seen by this core; the core does not
own it and cannot clear it. It is asynchronous to nothing — it is driven from a
flop clocked by the same `clk` — and it may stay high indefinitely once raised.
How the design responds to it is specified in `/app/spec/functional.md`
section 8.


## 7. What is deliberately not on the boundary

* `[R035]` No enable, ready, busy, halt or done output. The design's progress is
  observable only through the three ports groups above.
* `[R036]` No debug, trace or formal-verification port.
* No read-enable for the register-file RAM (section 5, consequence 1).
* `[R037]` No error, retry or abort signal on either bus.
* `[R038]` No second clock, no clock enable input, no scan or test port.
* `[R039]` No instruction-side write path and no cache-maintenance port.
