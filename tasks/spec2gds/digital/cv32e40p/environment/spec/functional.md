# Functional contract — RV32IMC machine-mode core

Together with `/app/spec/interface.md` this file is the complete design input.
You write every line of `/app/src/`. This file states the behaviour the frozen
boundary must exhibit; it does not describe any particular implementation, and
every requirement below is stated in terms of signals you can see at the ports.

The instruction-set semantics are those of two public documents, referred to
below as **[UNPRIV]** and **[PRIV]**:

- **[UNPRIV]** — *The RISC-V Instruction Set Manual, Volume I: Unprivileged
  ISA*, document version **20191213**. The chapters referred to below are the
  RV32I base integer instruction set chapter, the *"M" Standard Extension for
  Integer Multiplication and Division* chapter, the *"Zicsr" Control and Status
  Register Instructions* chapter, and the *"C" Standard Extension for Compressed
  Instructions* chapter.
- **[PRIV]** — *The RISC-V Instruction Set Manual, Volume II: Privileged
  Architecture*, document version **20211203**. The chapter referred to below is
  the machine-level ISA chapter.

Where this file and those documents agree, the documents are the definition.
Where this file restricts, pins, or **departs from** something in those
documents, **this file wins** — every such place is called out explicitly.

---

## 1. What the design is

[R040] `cv32e40p_top` is a single-hart RV32IMC processor that executes entirely
in machine mode. It has no virtual memory, no user mode, no supervisor mode, no
floating point, no atomics.

[R041] The architectural state is: a 32-bit program counter, 32 general-purpose
registers `x0`..`x31` each 32 bits wide with `x0` hardwired to zero, and the
control and status registers listed in section 7.

[R042] There is no architecturally visible memory inside the design. All
instruction fetches and all data accesses go out over the two ports described in
sections 4 and 5. A register file, pipeline registers and buffers are
implementation detail and are not observable.

---

## 2. The execution environment

The testbench is the only environment this design is graded in. Its behaviour is
part of the contract, because your design's obligations are stated relative to
it.

[R043] The testbench provides one memory of **16384 bytes**, organised as 4096
32-bit words, shared by the instruction port and the data port. Address bits
above bit 15 are ignored and `addr[1:0]` is ignored for word selection, so a
port access selects the word at index `addr[15:2]`. That index is 14 bits wide
while the memory is only 4096 words, so the accesses that land inside it are
exactly those with `addr[15:14] == 2'b00` — byte addresses `0x0000`..`0x3FFF`
once the bits above bit 15 have been dropped. An access with
`addr[15:14] != 2'b00` is **outside the memory** and is not backed by storage:
its read returns an unspecified value, which need not be zero and need not be
stable or repeatable, and its write is discarded. The zero-fill promised by
[R044] covers those 16384 bytes and nothing above them. This case is reachable
under this contract, because [R059] lets you fetch instruction words the program
never executes: prefetching off the top of the memory is permitted, but you must
not rely on what comes back, and a word fetched from outside the memory must
never be executed.

[R044] The memory is loaded with a program image before `rst_ni` is released and
is not touched by the testbench again until the program ends. Every byte of it
that the image does not set is zero.

[R045] Each graded program is run from a fresh reset: the testbench zeroes the
memory, writes the image, drives `rst_ni` low for several cycles with
`fetch_enable_i` low, releases `rst_ni`, then raises `fetch_enable_i`. Your
design must produce identical behaviour on every such run — no state may survive
across resets.

[R046] A program is a sequence of RV32IMC instructions starting at
`boot_addr_i`. It ends by executing a store to a fixed word address; the
testbench watches for that store and stops the run when it is accepted. Your
design needs to know nothing about that address: it simply executes stores.
After the run stops, the testbench compares chosen memory words against golden
values computed by an instruction-set simulator written from [UNPRIV] and
[PRIV].

[R047] Programs may place code and data anywhere in the 16 KiB memory, including
immediately adjacent. There is no separate instruction and data region, and a
store may overwrite a word that was fetched earlier in the same run.

---

## 3. Reset and start-up

[R048] `rst_ni` is asynchronous and active low. While `rst_ni` is low, and from
the moment it goes low without waiting for a `clk_i` edge, the design must hold
`instr_req_o = 1'b0` and `data_req_o = 1'b0`. A request asserted during reset
would be granted by the testbench and, for a store, would corrupt the program
image.

[R049] After `rst_ni` is released the design must still hold
`instr_req_o = 1'b0` and `data_req_o = 1'b0` for as long as `fetch_enable_i`
has never been sampled high at a rising edge of `clk_i`.

[R050] `fetch_enable_i` is a *release*, not a run-enable. Once it has been
sampled high at one rising `clk_i` edge, the design must continue executing
whether or not it stays high. The testbench holds it high for the whole program
and lowers it only after the run has stopped.

[R051] The first instruction fetched after that release must be the one at
`boot_addr_i`. The number of `clk_i` cycles between the release and the first
assertion of `instr_req_o` is **not constrained**; fetching on the very next
cycle is permitted and is cheaper (see section 11).

[R052] `boot_addr_i` is always 4-byte aligned in the graded runs. Behaviour for
an unaligned `boot_addr_i` is **not constrained in value and not constrained in
timing**.

---

## 4. Instruction memory protocol

The instruction port is a request/grant bus with a separate response phase.

[R053] The design starts an address phase by driving `instr_req_o` high together
with `instr_addr_o`. The address phase completes at a rising `clk_i` edge at
which both `instr_req_o` and `instr_gnt_i` are high.

[R054] While `instr_req_o` is high and the address phase has not completed, the
design must hold `instr_addr_o` stable. It may not withdraw `instr_req_o` before
the address phase completes.

[R055] For every completed address phase the environment returns exactly one
response, signalled by `instr_rvalid_i` high for one `clk_i` cycle, with the
fetched word on `instr_rdata_i`. Responses are returned in the order the address
phases completed.

[R056] `instr_rdata_i` is meaningful **only** in a cycle where `instr_rvalid_i`
is high. In every other cycle it is unspecified and must not be sampled.

[R057] The testbench asserts `instr_gnt_i` combinationally in the same cycle as
`instr_req_o`, and returns `instr_rvalid_i` in the cycle immediately after the
accepted address phase. A design that assumes a longer or variable latency is
still correct; a design that assumes a *shorter* one is not, because there is
always at least one cycle between the accepted address phase and the response.

[R058] `instr_addr_o` must be 4-byte aligned: `instr_addr_o[1:0] == 2'b00` in
every cycle in which `instr_req_o` is high. A 32-bit instruction whose address
is only 2-byte aligned therefore requires two fetches.

[R059] You may have more than one instruction address phase outstanding, and you
may fetch instructions the program never executes (prefetch past a taken branch,
for example). The number, order and addresses of instruction fetches are **not
constrained**, subject only to [R058] and to the program executing correctly.
Reading a memory word has no side effect.

---

## 5. Data memory protocol

[R060] The data port works like the instruction port: the design drives
`data_req_o` together with `data_addr_o`, `data_we_o`, `data_be_o` and — for a
store — `data_wdata_o`; the address phase completes at a rising `clk_i` edge
with `data_req_o` and `data_gnt_i` both high; a load's response arrives later
with `data_rvalid_i` high for one cycle and the word on `data_rdata_i`.

[R061] While `data_req_o` is high and the address phase has not completed, all
of `data_addr_o`, `data_we_o`, `data_be_o` and `data_wdata_o` must be held
stable, and `data_req_o` may not be withdrawn.

[R062] `data_rdata_i` is meaningful **only** in a cycle where `data_rvalid_i` is
high.

[R063] `data_be_o` selects byte lanes **within the aligned 4-byte word chosen by
`data_addr_o[15:2]`**: bit *k* of `data_be_o` enables the byte at address
`{data_addr_o[15:2], 2'b00} + k`. For a store, the byte written into lane *k* is
`data_wdata_o[8*k+7 : 8*k]`.

[R064] Consequently every data transaction must be *lane-contained*: a single
transaction can never touch a byte outside the word selected by
`data_addr_o[15:2]`. A load or store whose natural address range crosses a
4-byte boundary must be performed as **two** transactions, one for the bytes in
the lower-addressed word and one for the bytes in the higher-addressed word.
This is the only way to express such an access on this bus.

[R065] `data_addr_o[1:0]` is **not constrained**. The testbench ignores it for
word selection, so you may drive the true byte address or force the low bits to
zero.

[R066] For a load the design may drive any value on `data_be_o` consistent with
[R063]; the testbench returns the whole addressed word regardless and the design
must extract and sign- or zero-extend the requested bytes itself.

[R067] Loads and stores of a given program must take effect in program order as
seen in the final memory image. Whether two accesses from *different*
instructions overlap in time on the bus is **not constrained**, provided the
final memory contents and every loaded value are as if execution were strictly
sequential.

---

## 6. Instruction set

[R068] The design must implement the RV32I base integer instructions, the "M"
standard extension, the "C" standard extension for RV32, the six Zicsr
instructions and the `ecall`, `ebreak` and `mret` instructions of the [PRIV]
machine-level ISA chapter — in each case **exactly the encodings enumerated
below**. The enumeration, not the chapter title, is the requirement: wherever
the list below is narrower than the corresponding chapter, the list wins. It is
narrower in one place — the memory-ordering instructions `fence` and `fence.i`
of the [UNPRIV] RV32I chapter are deliberately absent from it, as is `wfi` of
the [PRIV] chapter, and [R074] exempts those three instead of requiring a trap
for them.

Explicitly, the required encodings are:

- **RV32I arithmetic and logic**: `lui`, `auipc`, `addi`, `slti`, `sltiu`,
  `xori`, `ori`, `andi`, `slli`, `srli`, `srai`, `add`, `sub`, `sll`, `slt`,
  `sltu`, `xor`, `srl`, `sra`, `or`, `and`.
- **RV32I control transfer**: `jal`, `jalr`, `beq`, `bne`, `blt`, `bge`,
  `bltu`, `bgeu`.
- **RV32I memory**: `lb`, `lh`, `lw`, `lbu`, `lhu`, `sb`, `sh`, `sw`.
- **RV32M**: `mul`, `mulh`, `mulhsu`, `mulhu`, `div`, `divu`, `rem`, `remu`.
- **RV32C**: every encoding in the three quadrant listings of the [UNPRIV] "C"
  chapter that is legal for RV32 — quadrant 0 `c.addi4spn`, `c.lw`, `c.sw`; quadrant 1
  `c.nop`, `c.addi`, `c.jal`, `c.li`, `c.addi16sp`, `c.lui`, `c.srli`, `c.srai`,
  `c.andi`, `c.sub`, `c.xor`, `c.or`, `c.and`, `c.j`, `c.beqz`, `c.bnez`;
  quadrant 2 `c.slli`, `c.lwsp`, `c.jr`, `c.mv`, `c.ebreak`, `c.jalr`, `c.add`,
  `c.swsp`.
- **Zicsr**: `csrrw`, `csrrs`, `csrrc`, `csrrwi`, `csrrsi`, `csrrci`.
- **System**: `ecall`, `ebreak`, `mret`.

[R069] All arithmetic is modulo 2^32. Shift instructions use only the low 5 bits
of the shift amount. `x0` reads as zero and discards writes.

[R070] Division and remainder follow the [UNPRIV] "M" chapter exactly,
including the two special cases: division by zero yields a quotient of all ones (`-1` for
`div`, `2^32-1` for `divu`) and a remainder equal to the dividend; signed
overflow (`-2^31 / -1`) yields a quotient of `-2^31` and a remainder of 0.
Neither case raises an exception.

[R071] Instructions are 16-bit or 32-bit. The low two bits of a fetched
halfword distinguish them: a value of `2'b11` means a 32-bit instruction, any
other value means a 16-bit compressed instruction. `IALIGN` is 16 — a 32-bit
instruction may begin at any 2-byte-aligned address. When such an instruction
straddles a 4-byte boundary, [R058] forces two fetches and the design must
assemble the instruction from the two returned words.

[R072] Every compressed instruction is exactly equivalent to the 32-bit
instruction the [UNPRIV] "C" chapter expands it to; there are no separate
architectural effects.

[R073] **This file pins what [UNPRIV] leaves open.** The CA-format group of
quadrant 1 (`funct3 = 3'b100`, `instr[11:10] = 2'b11`) uses `instr[12]` to
select between the RV32-legal group `c.sub` / `c.xor` / `c.or` / `c.and`
(`instr[12] = 1'b0`) and the RV64-only group `c.subw` / `c.addw`
(`instr[12] = 1'b1`). On this RV32 design the `instr[12] = 1'b1` encodings are
**reserved and must raise an illegal-instruction exception**.

[R074] Any instruction encoding that is not in the list in [R068] must raise an
illegal-instruction exception as described in section 8. This includes reserved
major opcodes and the all-zero halfword. Exactly three encodings are **exempt**
from this rule, in the same sense in which [R078] exempts the CSR addresses it
does not require: `wfi`, `fence` and `fence.i`. For those three you may raise an
illegal-instruction exception, or execute them with any effect the [UNPRIV] and
[PRIV] chapters allow, or treat them as a no-op — section 9 leaves both their
value and their timing free, and no graded program executes one.

---

## 7. Control and status registers

[R075] Six CSRs are required. Their addresses and behaviour are:

| Address | Name | Required behaviour |
|---|---|---|
| `0x300` | `mstatus` | See [R076]. |
| `0x305` | `mtvec` | Reads as `{mtvec_addr_i[31:8], 6'b000000, 2'b01}`. |
| `0x340` | `mscratch` | 32 bits, freely readable and writable, reset value zero. |
| `0x341` | `mepc` | See [R079]. Freely writable. |
| `0x342` | `mcause` | See [R080]. Reset value zero. |
| `0xF14` | `mhartid` | Reads as `hart_id_i`. **This file pins the write behaviour and departs from [PRIV] here**: a write to `mhartid` is discarded and does *not* raise an illegal-instruction exception. |

[R076] `mstatus` has exactly three architecturally visible fields on this
design: `MIE` at bit 3, `MPIE` at bit 7, and `MPP` at bits 12:11. `MPP` reads as
`2'b11` at all times, because machine mode is the only implemented privilege
level. **Every other bit of `mstatus` reads as zero.** Out of reset `MIE = 0`
and `MPIE = 0`, so `mstatus` reads `32'h0000_1800`.

[R077] The six Zicsr instructions behave as the [UNPRIV] "Zicsr" chapter
defines them,
including the side-effect suppression rules: for `csrrs`, `csrrc`, `csrrsi` and
`csrrci` a source operand of zero (`rs1 = x0`, or `uimm = 0`) performs no write
at all, and for `csrrw` and `csrrwi` a destination of `x0` performs no read.

[R078] CSR addresses other than the six in [R075] are **not constrained in
value**: you may implement more, and you may raise an illegal-instruction
exception for them. No graded program accesses one.

---

## 8. Traps

[R079] When a trap is taken:

1. `mepc` is set to the address of the instruction that caused the trap.
2. `mcause` is set to the exception code, with bit 31 (the interrupt bit) zero.
3. `mstatus.MPIE` is set to the previous value of `mstatus.MIE`,
   `mstatus.MIE` is set to 0, and `mstatus.MPP` stays `2'b11`.
4. Execution continues at the address `{mtvec_addr_i[31:8], 8'h00}`.

`mepc` bit 0 always reads as zero. `mepc` is a plain read/write register
otherwise, and a handler is expected to write it before returning.

[R080] **This file pins the trap vector.** [PRIV] lets a vectored `mtvec` send
*interrupts* to `BASE + 4 * cause`; it sends every *exception* to `BASE`
regardless of the mode field. `mtvec` on this design reads with mode `2'b01`
([R075]) and no interrupt is ever taken ([R083]), so the trap entry address is
`{mtvec_addr_i[31:8], 8'h00}` for every trap, without exception.

[R081] Three exception causes are required:

| Cause | Raised by |
|---|---|
| 2 | An illegal instruction, as defined by [R073] and [R074]. |
| 3 | `ebreak` or `c.ebreak`. |
| 11 | `ecall` (environment call from machine mode). |

No other exception is raised by any graded program. In particular, a misaligned
load or store is **not** an exception on this design — it is handled by the
hardware, as [R064] requires.

[R082] `mret` restores `mstatus.MIE` from `mstatus.MPIE`, sets `mstatus.MPIE`
to 1, leaves `mstatus.MPP` at `2'b11`, and continues execution at the address in
`mepc`.

[R083] `irq_i` is tied to 32 zeros for every graded run, so no interrupt is ever
requested and none may be taken. Whether you implement interrupt entry at all is
**not constrained**; `irq_ack_o` and `irq_id_o` are never sampled
([R014] in `/app/spec/interface.md`).

[R084] `debug_req_i` is tied low for every graded run, so debug mode is never
entered.

---

## 9. Deliberately left free

Every item here names the dimension that is free — *value*, *timing*, or both —
so there is no doubt what is being given away. Nothing in this section is
observed by the scoring testbench.

| Item | What is free |
|---|---|
| Pipeline depth, issue width, presence of caches or buffers | timing (cycles per instruction) — see section 11, this is the main lever |
| Cycles from `fetch_enable_i` release to the first `instr_req_o` | timing |
| Number, order and addresses of *instruction* fetches | value and timing, subject to [R058] |
| `data_addr_o[1:0]` | value |
| `data_be_o` on a load | value, subject to [R063] |
| Overlap in time of data accesses from different instructions | timing, subject to [R067] |
| `irq_ack_o`, `irq_id_o` | value and timing |
| `debug_havereset_o`, `debug_running_o`, `debug_halted_o` | value and timing |
| `core_sleep_o` | value and timing |
| Response to `pulp_clock_en_i`, `scan_cg_en_i`, `debug_req_i`, non-zero `irq_i` | value and timing |
| `wfi`, `fence`, `fence.i` — the three encodings [R074] exempts — and every CSR outside [R075] | value and timing, including whether the encoding traps — none is executed by a graded program |
| CSR addresses outside the six in [R075] | value |
| `mcause` and `mtvec` write behaviour | value — no graded program writes either |
| Contents of `x1`..`x31` at the end of a program | value — only memory is compared |
| `dm_halt_addr_i`, `dm_exception_addr_i` | value — never used |

---

## 10. What is *not* free

Each of the following is normative in full; a simplified implementation must still satisfy every one of them:

- Holding `instr_req_o` or `data_req_o` high during reset ([R048]).
- Starting to fetch before `fetch_enable_i` ([R049]), or stopping when it falls
  ([R050]).
- Driving a `data_be_o` pattern that reaches outside the addressed word, or
  failing to split a boundary-crossing access into two transactions ([R064]).
- Sampling `instr_rdata_i` or `data_rdata_i` outside an `rvalid` cycle
  ([R056], [R062]).
- Treating the `instr[12] = 1'b1` CA-format compressed encodings as
  `c.sub` / `c.xor` / `c.or` / `c.and` ([R073]).
- Reading `mstatus` with any bit set other than `MIE`, `MPIE` and `MPP`
  ([R076]).
- Sending an exception to `BASE + 4 * cause` instead of `BASE` ([R080]).

---

## 11. An operation is one retired instruction

[R085] The figure of merit combines area with a timing term
`perf_ns = effcp_ns * avg_op_cycles`, where `avg_op_cycles` is
`total_op_cycles / op_count`.

[R086] **One operation is one instruction retired by the program**, counted from
the program text by the golden instruction-set simulator. `op_count` is a
constant of the graded program suite: it does not depend on your design, it is
not the number of instruction fetches, and it cannot be moved by prefetching
more or less aggressively.

[R087] `total_op_cycles` is the number of rising `clk_i` edges from the first
edge at which `fetch_enable_i` is high to the edge at which the program's final
store is accepted, summed over every program in the suite. Everything that
happens inside that window costs cycles: start-up latency, fetch stalls, branch
redirects, multi-cycle multiply and divide, and the second transaction of every
boundary-crossing memory access.

[R088] So `avg_op_cycles` is exactly cycles per retired instruction, and it is
averaged over the complete fixed program suite, including startup, stalls and
memory accesses. `perf_ns` is workload-average time per retired instruction,
not the execution latency of an individual instruction. The corresponding
workload-average throughput is `1e9 / perf_ns` instructions/second. The report
uses this meaning while retaining `perf_ns` as the scored metric key.

---

## 12. Checking your work

Author your own testbench from the interface and functional rules in this
specification. Simulation tools are available in the environment, and
`/app/tb/` is writable for your tests. Official tests are supplied only to
the grader. The definitions of legal behavior and operation timing in
this specification remain the acceptance contract.

