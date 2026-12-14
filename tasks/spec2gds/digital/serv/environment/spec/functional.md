# `serv_synth_wrapper` — Functional Specification

This file says what the design must **compute**. The module boundary — port
names, widths, directions, the bus handshakes, the reset discipline and the
external register-file RAM — is in `/app/spec/interface.md`, and nothing here
repeats it except where a behaviour needs it.

The authority for instruction semantics is the RISC-V specification: *The RISC-V
Instruction Set Manual, Volume I: Unprivileged ISA*, the RV32I base integer
chapter and the Zicsr chapter, and *Volume II: Privileged Architecture*,
machine-level ISA. Where this file narrows the architecture — and it does, in
§7 and §8 — **this file wins**: it describes the machine that is graded, not the
full architecture.

Requirement tags `[R0nn]` label individual obligations so that the sections
below, and `/app/spec/interface.md`, can cross-reference each other precisely.

---

## 1. What the design is

`[R040]` A single-hart, machine-mode-only RISC-V processor core implementing the
RV32I base integer instruction set, the Zicsr CSR instructions, and `ECALL`,
`EBREAK` and `MRET`. It fetches instructions over the instruction bus, performs
data accesses over the data bus, and keeps its architectural registers in the
external RAM described in `/app/spec/interface.md` section 5.

`[R041]` Only machine mode (M) exists. There is no user or supervisor mode, no
privilege stack beyond the single interrupt-enable pair of §8, no address
translation and no `WFI`.

`[R042]` Out of scope, and never executed by the graded programs: the M
(multiply/divide), A, F, D and C extensions; `FENCE` and `FENCE.I`; every CSR
other than the seven of §7; compressed (16-bit) instructions. Every instruction
the design will be given is 32 bits wide at a 4-byte-aligned address.

`[R043]` The design is a *core*, not a system: it contains no memory, no timer,
no interrupt controller and no register file. Everything it reads or writes goes
out over one of the three port groups.

---

## 2. Reset, and the first instruction

`[R044]` After reset is released, the first instruction is fetched from address
`32'h0000_0000`. That is the reset vector; there is no boot ROM and no
configurable vector.

`[R045]` Instructions execute in increasing address order — each one at
`PC + 4` — until a jump, a taken branch, a trap or an `MRET` changes the flow.

`[R046]` Every architectural register the design can observe starts at zero,
because the environment clears the whole register-file RAM before releasing reset
(`/app/spec/interface.md` section 5, consequence 6). The design must **not**
initialise them itself, and must not depend on any other initial value.

`[R047]` The state of any bit that does **not** live in the register-file RAM —
`mstatus.MIE`, `mcause`, and the interrupt-enable bit of §7 — is *unspecified*
after reset, in **value**: it may come up 0, 1, or anything else. Every graded
program writes those bits before reading them. Resetting them is allowed but not
required (§10).

---

## 3. Instruction fetch: one fetch, one instruction

`[R048]` **Every acknowledged instruction fetch corresponds to exactly one
executed instruction, and every executed instruction to exactly one acknowledged
fetch.** The design must not fetch an instruction it does not go on to execute,
must not fetch the same instruction twice, and must not execute an instruction it
did not fetch. Concretely: no prefetching past a branch, no speculative fetch of
both branch paths, no fetching ahead into a stalled pipeline slot that is later
discarded, and no re-fetch after a trap.

`[R049]` The fetch address is the address of the instruction about to be
executed.

`[R050]` The fetch order is the execution order.

`[R048]` is load-bearing twice over: it is a functional requirement — the
grading environment counts acknowledged fetches and compares that count with the
number of instructions the program contains — and it is the definition of the
"operation" the figure of merit divides by (§11). A design that fetches one extra
word per taken branch fails, even if every computed value is right.

---

## 4. Architectural state, and where it lives

The 32 general-purpose registers and four of the CSRs live in the external RAM.
That is not an implementation detail: it is how the design's architectural state
is inspected, so the stored image is part of the contract.

`[R051]` Register index *r* of the RAM holds the 32-bit value of the
corresponding architectural register, in the sixteen 2-bit words
`r*16 + 0 .. r*16 + 15`, word *j* holding bits `[2*j+1 : 2*j]`
(`/app/spec/interface.md` section 5, consequence 4).

`[R052]` The index map is fixed:

| index | register |
|---|---|
| 0 .. 31 | `x0` .. `x31` |
| 32 | `mscratch` |
| 33 | `mtvec` |
| 34 | `mepc` |
| 35 | `mtval` |

`[R053]` Once the instruction that changes one of these registers has completed —
i.e. by the time the next instruction's fetch is acknowledged — the stored image
of that register must equal its new architectural value. The design may write
only the words that changed, or all sixteen; what matters is the stored value.
The environment stops accepting register-file and memory writes at the edge that
acknowledges a program's final store (§9), so a write not committed by that edge
is never observed: the last instruction's effects must be complete by then.

`[R054]` An instruction must not change the stored image of any register other
than the one it writes. In particular, an instruction that writes no register
must leave all 576 words as they were.

`[R055]` **`x0` is not writable.** An instruction whose destination register is
`x0` must complete normally but must leave the sixteen words of register index 0
unchanged. The RAM does *not* enforce this: it has no write guard, its read-side
zero gate only affects what comes back on `i_rdata`
(`/app/spec/interface.md` section 5, consequence 3), and the stored words are
inspected directly. Reading `x0` yields zero without the design doing anything.

`[R056]` `mstatus` and `mcause` do **not** live in the RAM. They are observable
only through the CSR instructions of §7, and where they are stored is the
design's choice.

---

## 5. The base integer instruction set

Semantics, encodings and immediate formats are the RV32I chapter of the
Unprivileged ISA specification. All of the following must be implemented.

| group | instructions |
|---|---|
| register-register | `ADD` `SUB` `SLL` `SLT` `SLTU` `XOR` `SRL` `SRA` `OR` `AND` |
| register-immediate | `ADDI` `SLTI` `SLTIU` `XORI` `ORI` `ANDI` `SLLI` `SRLI` `SRAI` |
| upper immediate | `LUI` `AUIPC` |
| unconditional jump | `JAL` `JALR` |
| conditional branch | `BEQ` `BNE` `BLT` `BGE` `BLTU` `BGEU` |
| load | `LW` `LH` `LHU` `LB` `LBU` |
| store | `SW` `SH` `SB` |
| system | `ECALL` `EBREAK` `MRET`, and the six CSR instructions of §7 |

`[R057]` All arithmetic is 32-bit and wraps modulo 2^32. Overflow is never
detected and never traps.

`[R058]` `SLT` and `BLT`/`BGE` compare as signed; `SLTU` and `BLTU`/`BGEU` compare
as unsigned. `SLTIU` compares against the *sign-extended* immediate, unsigned.

`[R059]` Shift amounts are the low five bits of the source (or of the immediate);
bits above that are ignored. `SRA`/`SRAI` shift in copies of bit 31, `SRL`/`SRLI`
shift in zeros.

`[R060]` `LUI` writes `imm[31:12] << 12`. `AUIPC` writes `PC + (imm[31:12] << 12)`,
where `PC` is the address of the `AUIPC` itself.

`[R061]` `JAL` and `JALR` write `PC + 4` into `rd` and then jump; `JALR` clears
bit 0 of the computed target. Branch and jump offsets are relative to the
instruction's own address.

`[R062]` `x0` reads as zero as a source operand, in every instruction.

---

## 6. Loads and stores

`[R063]` The effective address is `rs1 + sign_extend(imm)`, computed modulo 2^32.

`[R064]` The bus address is the address of the **containing 32-bit word**, with
bits `[1:0]` zero; the position inside the word is carried by `o_dbus_sel`, and
for a store the bytes appear in `o_dbus_dat` at the lanes they occupy in that word
(`/app/spec/interface.md` section 4).

* `SW` selects all four lanes; `SH` selects lanes `{1,0}` or `{3,2}` according to
  address bit 1; `SB` selects the one lane addressed by bits `[1:0]`.

`[R065]` A load returns the whole word; extracting the addressed part is the
design's job. `LW` takes the word, `LH`/`LB` sign-extend the addressed
half/byte, `LHU`/`LBU` zero-extend it.

`[R066]` An access is misaligned when `LW`/`SW` has address bits `[1:0]` non-zero,
or `LH`/`LHU`/`SH` has address bit 0 set. Byte accesses are never misaligned.

`[R067]` A misaligned access **traps and performs no bus transaction**: nothing
is written, nothing is read, `rd` is not updated. The trap is taken as §8
describes, with cause 4 for a load and 6 for a store, and `mtval` set to the
misaligned effective address as computed by `[R063]` (the byte address, not the
word address).

`[R068]` The data bus carries exactly the accesses the program asks for: one
transaction per executed load or store, none for any other instruction, and no
dummy, speculative or repeated transaction. A store that is acknowledged has
changed memory, so an extra one is not invisible.

---

## 7. Control and status registers

Six CSR instructions, from the Zicsr chapter: `CSRRW`, `CSRRS`, `CSRRC` and the
immediate forms `CSRRWI`, `CSRRSI`, `CSRRCI`.

`[R069]` Each of them reads the CSR's old value into `rd` and writes a new value
back:

| instruction | value written |
|---|---|
| `CSRRW` / `CSRRWI` | the source, outright |
| `CSRRS` / `CSRRSI` | old value **or** source |
| `CSRRC` / `CSRRCI` | old value **and not** source |

The immediate forms use the 5-bit zero-extended `uimm` field in place of `rs1`.

`[R070]` `CSRRS`/`CSRRC`/`CSRRSI`/`CSRRCI` with a source of zero must leave the CSR's
value unchanged. `CSRRW`/`CSRRWI` with `rd` = `x0` need not read.

`[R071]` Exactly seven CSRs are in scope. Any access to any other CSR address is
outside the contract in **both** dimensions (value and effect); the graded
programs never issue one.

| CSR | address | width in scope |
|---|---|---|
| `mstatus` | `0x300` | bit 3 (`MIE`) writable; see `[R072]` |
| `mie` | `0x304` | bit 7 (`MTIE`) writable; see `[R073]` |
| `mtvec` | `0x305` | all 32 bits |
| `mscratch` | `0x340` | all 32 bits |
| `mepc` | `0x341` | all 32 bits |
| `mcause` | `0x342` | bits 3:0 and bit 31; see `[R075]` |
| `mtval` | `0x343` | all 32 bits |

`[R072]` **`mstatus` reads back `0x0000_1800 | (MIE << 3)`.** Bit 3 is the
machine interrupt enable; bits 12:11 read as `2'b11` (`MPP`, machine); every other
bit reads 0. A write to `mstatus` changes bit 3 and nothing else — in particular
bits 12:11 are not writable and cannot be cleared.

`[R073]` **`mie` is write-only in this contract.** Bit 7 (`MTIE`, the machine
timer interrupt enable) is stored and is what `[R080]` reads; no other bit of
`mie` has any effect. The value a *read* of `mie` returns is free (§10): no
graded program reads it, so nothing depends on it. `MTIE` is nonetheless fully
observable — through whether a timer interrupt is taken.

`[R074]` `mtvec` and `mscratch` are plain 32-bit read/write registers stored at
RAM indices 33 and 32. `mtvec` is the trap entry address, used directly: there is
no vectored mode and no masking of its low bits. The graded programs only ever
write 4-byte-aligned values with bits `[1:0]` zero; what a design does with a
`mtvec` whose low bits are set is free (§10).

`[R075]` `mcause` reads back `{interrupt, 27'b0, cause[3:0]}`: bit 31 is the
interrupt flag, bits 3:0 the cause code, all other bits read 0. A software write
to `mcause` stores bit 31 and bits 3:0 and discards the rest.

`[R076]` `mepc` and `mtval` are 32-bit read/write registers stored at RAM indices
34 and 35. Both are also written by the trap entry of §8, and `mepc` is read by
`MRET`. A software write to either takes effect for the following instruction, so
the idiom "read `mepc`, add 4, write it back, `MRET`" must return to the
instruction after the trapping one.

---

## 8. Traps, interrupts and `MRET`

`[R077]` Five trap sources are in scope:

| source | cause | `mtval` |
|---|---|---|
| `EBREAK` | 3 | unspecified (value free) |
| `ECALL` | 11 | unspecified (value free) |
| misaligned load | 4 | the misaligned effective address |
| misaligned store | 6 | the misaligned effective address |
| machine timer interrupt | 7, with bit 31 set | unspecified (value free) |

`[R078]` On any trap, in the same step:

1. `mepc` receives the address of the instruction that trapped — for `ECALL`,
   `EBREAK` and a misaligned access, the address of that instruction itself; for
   an interrupt, the address of the instruction that was about to execute and did
   not (`[R080]`);
2. `mcause` receives the code and interrupt flag of `[R077]`;
3. `mtval` receives the value of `[R077]` where it is specified;
4. `mstatus.MIE` is saved into the previous-interrupt-enable bit and then
   **cleared**;
5. execution continues at the address in `mtvec`.

`[R079]` The trapping instruction has **no other effect**: no register write, no
memory write, no `PC + 4`. A misaligned access performs no bus transaction
(`[R067]`).

`[R080]` A machine timer interrupt is taken when, and only when, all three of
`i_timer_irq`, `mstatus.MIE` and `mie.MTIE` are set. It is taken *instead of* an
instruction, at an instruction boundary: the instruction that would have executed
does not, and `mepc` is its address. `i_timer_irq` is a level the design cannot
clear (`/app/spec/interface.md` section 6), so `[R078]` step 4 is what stops the
handler from being re-entered immediately. **How many cycles pass** between the
input rising and the trap being taken is free (§10); *that* the trap is taken, and
with which `mepc`, is not.

`[R081]` `MRET` (`32'h3020_0073`) sets the PC to `mepc` and restores
`mstatus.MIE` from the bit `[R078]` step 4 saved it into.

`[R082]` That saved bit — `mstatus.MPIE`, bit 7 — is **not readable and not
writable from software**: a read of `mstatus` returns 0 in bit 7 (`[R072]`), and a
write to `mstatus` does not change it. Its only observable effect is through
`[R081]`: after `MRET`, `mstatus.MIE` reads back the value it had before the trap.

`[R083]` A trap taken while already in a handler follows exactly the same rules;
there is no nesting depth and no special case. Because a trap overwrites `mepc`
and `mtval`, a handler that traps loses its return address, and that is the
program's problem, not the design's.

`[R084]` An instruction-address-misaligned trap (cause 0) is **not** in scope: no
graded program produces a misaligned instruction address. What the design does
with one is free in both dimensions (§10).

---

## 9. The environment the programs run in

Not requirements on the design — it must treat every address identically — but
worth knowing when reading a program:

* An 8 KiB memory at address `32'h0000_0000`, shared between the two buses, holds
  the program and its data. Both buses see the same contents, so a store followed
  by a fetch of the same word fetches the stored value.
* A store to an address whose top nibble is `4'h8` arms the timer interrupt: one
  cycle after that store is acknowledged, `i_timer_irq` goes high and stays high.
  The store writes no memory and the transaction is acknowledged normally.
* A store to an address whose top nibble is `4'h9` ends the program. The
  acknowledging edge of that store is the last edge of the run; every program in
  both suites ends with one.

`[R085]` A program must be able to run to that final store within 300000 clock
cycles of reset being released. The longest graded program retires a few hundred
instructions, so a design needs to average well under a thousand cycles per
instruction to be safe; this bound exists to stop a deadlocked design from
hanging the run, not to constrain a reasonable one.

---

## 10. Deliberately left free

Nothing below is part of the contract. Each entry names the dimension that is
free — the **value**, the **timing**, or both.

* **The number of clock cycles any instruction takes** — timing. One cycle,
  thirty-two cycles, or a different number per instruction class; the contract
  fixes no latency anywhere. It is priced by the figure of merit (§11), not
  constrained.
* **The microarchitecture**, entirely: bit-serial, word-parallel, multi-cycle,
  pipelined; how many adders exist; whether the shifter is a barrel or an
  iterative one; how instructions are decoded; the state encoding; the internal
  module hierarchy and how many submodules there are. The frozen boundary is the
  top module only.
* **The state of `mstatus.MIE`, `mie.MTIE` and `mcause` immediately after reset**
  — value (`[R047]`).
* **`mtval` after `ECALL`, `EBREAK` or a timer interrupt** — value. It may keep
  its previous value, hold the trapping instruction's address, hold a partially
  shifted intermediate, or anything else. Only the two misaligned-access cases
  pin it (`[R077]`).
* **The number of cycles between `i_timer_irq` rising and the trap being taken** —
  timing (`[R080]`). It may be the very next instruction boundary or several
  instructions later; `mepc` must be the address of whichever instruction did not
  execute.
* **The value a read of `mie` returns** — value (`[R073]`). Returning zero,
  returning the stored `MTIE`, or returning anything else are all in contract.
* **Whether `mstatus.MPIE` is set to 1 by `MRET`**, as the Privileged
  specification says — value. It is unreadable either way (`[R082]`), so only the
  `MIE` restore is observable.
* **What a `mtvec` with bits `[1:0]` set does** — both dimensions (`[R074]`).
* **What any CSR address outside the seven of `[R071]` does** — both dimensions,
  including whether it traps.
* **What an instruction-address-misaligned jump does** — both dimensions
  (`[R084]`).
* **What an undefined or reserved instruction encoding does** — both dimensions.
  No graded program contains one. There is no illegal-instruction trap in scope.
* **The read address presented on `o_raddr` when the design does not need a read**
  — value, subject to the index-range rule of `/app/spec/interface.md` section 5,
  consequence 5. The RAM reads every cycle whether the design wants it to or not.
* **The value driven on `o_dbus_dat` outside the selected lanes** — value
  (`[R064]`).
* **Everything before the first release of `i_rst`** — both dimensions, except
  that the two `cyc` outputs must be low (`/app/spec/interface.md` section 2).

---

## 11. What is being optimised

The figure of merit combines three numbers:

* **the average number of clock cycles per instruction**, i.e. the total cycles a
  program takes divided by the number of instructions it retires;
* **the clock period the routed layout closes at** — how fast the design can
  actually be run after synthesis and place-and-route;
* **the die area** of that layout, with fixed-workload energy also participating
  as defined in the task's evaluation formula.

An **operation is one retired instruction** — one acknowledged instruction fetch,
which `[R048]` makes the same thing. Every instruction counts equally: a
multi-cycle load costs what it costs, and there is no credit for retiring cheap
instructions faster.

`avg_op_cycles = total_op_cycles / op_count` uses the summed complete program
windows, including startup, stalls and memory accesses, and the summed
acknowledged-fetch count under the fixed program and bus-wait policy.
`perf_ns = effcp_ns * avg_op_cycles` is the workload-average time per instruction.
The reciprocal `1e9 / perf_ns` is instruction throughput in instructions/second
on this workload; neither quantity measures a single instruction's own latency.

Fewer cycles per instruction is better, a shorter closing period is better, and
less area is better. They trade against each other, and the trade is the task:
a wide word-parallel datapath retires an instruction in a handful of cycles but
costs area and lengthens the critical path; a narrow serial datapath is tiny and
fast per cycle but spends many cycles per instruction. Both extremes are legal,
and so is everything in between — a design that serialises only the shifter, or
only the register-file access, or that overlaps the fetch of one instruction with
the execution of the previous one (within `[R048]`).

Two structural facts are worth keeping in view while choosing. The register file
is **outside** the design and is 2 bits wide with a one-cycle read latency and no
write bypass (`/app/spec/interface.md` section 5), so a word-parallel datapath
must spend sixteen accesses to assemble a 32-bit operand — that cost is in the
cycle count, not in the area. And every bus transaction takes one wait state
(`/app/spec/interface.md` sections 3 and 4), so at least two cycles per
instruction go to the fetch alone.

---

## 12. Summary of the numeric quantities

| quantity | value |
|---|---|
| XLEN | 32 |
| reset vector | `32'h0000_0000` `[R044]` |
| GPRs | 32, at RAM indices 0..31 `[R052]` |
| RF-backed CSRs | `mscratch` 32, `mtvec` 33, `mepc` 34, `mtval` 35 `[R052]` |
| CSRs in scope | 7 `[R071]` |
| `mstatus` read value | `0x1800 \| (MIE << 3)` `[R072]` |
| `mie` read value | free `[R073]` |
| `mcause` read value | `{interrupt, 27'b0, cause[3:0]}` `[R075]` |
| trap causes | 3, 4, 6, 11, and 7 with bit 31 `[R077]` |
| per-program cycle budget | 300000 `[R085]` |
| instruction width | 32 bits, 4-byte aligned `[R042]` |

---

## 13. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

