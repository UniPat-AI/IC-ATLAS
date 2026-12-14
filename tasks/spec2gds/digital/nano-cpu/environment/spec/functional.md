# Nano CPU observable behavior

## Reset and execution control

- **R004.** `reset` is active high and asynchronous. While asserted it forces `state=8'h00`, `code_add=0`, `data_add=0`, `stk_add=0`, `io_add=0`, `flags=0`, `r_out=0`, and all three write enables low. Reset also clears all programmer-visible registers and pointers.
- **R005.** After reset is deasserted, the processor remains stopped while `run=0` and none of `int0`, `int1`, or `int2` is asserted. The first legal transaction may be either a high `run` or an asserted interrupt request sampled on a rising edge while stopped. If `run` and any interrupt request are sampled together while stopped, `run` has priority and starts a program at byte address `12'h000`; otherwise an asserted interrupt starts the service behavior in R025. The environment may lower `run` after its accepting edge. Keeping `run` high causes a stopped processor to start again.
- **R006.** Opcode `8'hFF` stops execution. Any unassigned opcode also stops execution. `8'h00` is a one-byte no-op. During ordinary sequential execution, instruction bytes are consumed from increasing 12-bit addresses with modulo-4096 wraparound.

## Programmer-visible model

- **R007.** The architectural registers are `A`, `B`, `I`, `J`, `N`, `M` (16 bits), `R` and `ACC` (32 bits), `IP` (12 bits), `DP` (11 bits), `SP` and `USP` (8 bits), and `PP` (8 bits). `r_out` continuously exposes `R`; `flags` continuously exposes the flag register.
- **R008.** Multi-byte operands are big-endian. A 16-bit immediate `k` is encoded high byte then low byte. Program targets use the low nibble of the high byte and the following low byte. Data addresses use the low three bits of the high byte and the following low byte.
- **R009.** Flags are ordered as bit 0 `Z16`, bit 1 `N16`, bit 2 `O16`, bit 3 `CO16`, bit 4 `Z32`, bit 5 `N32`, bit 6 `O32`, bit 7 `CO32`. For a 33-bit working result `W`, `Z16=(W[15:0]==0)`, `N16=W[15]`, `O16=W[16]`, `Z32=(W[31:0]==0)`, `N32=W[31]`, and `O32=W[32]`. Add-family `CO16`/`CO32` indicate that equal-sign `A` and `B` produced the opposite sign at bit 15/31; this `A`/`B` sign test also applies to accumulate and multiply-accumulate flag updates. Compare instructions clear both `CO` bits. Multiply-family `CO16`/`CO32` are set exactly when the operands have equal signs and the corresponding result sign bit is one. Shift instructions clear both `CO` bits. Logical operations set `Z16` and `Z32` from the 16-bit result and clear the other six flags.

## Instruction encoding

The notation `RL`/`RH` means the low/high 16 bits of `R`; `ACCL`/`ACCH` likewise names halves of `ACC`. `RAM[a]`, `STACK[a]`, and `PORT[a]` denote the external interfaces.

- **R010. Control flow:** `01 JMP k12`; `02/03/04/05 JZ16/JN16/JO16/JCO16 k12`; `06/07/08/09 JZ32/JN32/JO32/JCO32 k12`; `0A/0B/0C/0D JNZ16/JP16/JNO16/JNCO16 k12`; `0E/0F/10/11 JNZ32/JP32/JNO32/JNCO32 k12`; `12 CALL k12`; `13 RET`; `14 RETI`. A taken branch loads `IP=k12`; a not-taken conditional skips its two operand bytes. `CALL` pushes one 16-bit stack word whose low 12 bits are the address immediately after the two-byte target operand and whose high four bits are zero, then loads `IP=k12`; `RET` restores `IP` from the low 12 bits of that word. Address calculation wraps modulo 4096.
- **R011. Stack:** `15..1A` push `A,B,I,J,N,M`; `1B..20` pop into `A,B,I,J,N,M`. Push writes `STACK[SP]` then increments `SP`; pop decrements `SP` then reads `STACK[SP]`.
- **R012. Register moves:** `21 A=B`; `22 A=I`; `23 A=J`; `24 A=RL`; `25 A=RH`; `26 B=A`; `27 B=RL`; `28 B=RH`; `29 ACC=R`; `2A ACCL=A`; `2B ACCL=B`; `2C ACCH=A`; `2D ACCH=B`; `2E A=ACCL`; `2F B=ACCL`; `30 A=ACCH`; `31 B=ACCH`.
- **R013. Pointer moves:** `32 A={8'h00,SP}`; `33 B={8'h00,SP}`; `34 A={8'h00,USP}`; `35 B={8'h00,USP}`; `36 USP=SP`; `37 USP=A[7:0]`; `38 USP=B[7:0]`; `39 USP=R[7:0]`; `3A USP=k8`.
- **R014. Immediate loads:** `3B A=k16`; `3C B=k16`; `3D I=k16`; `3E J=k16`; `3F N=k16`; `40 M=k16`.
- **R015. Direct data access:** `41 RAM[a11]=A`; `42 RAM[a11]=B`; `43 RAM[a11]=RL`; `44 RAM[a11]=RH`; `45 A=RAM[a11]`; `46 B=RAM[a11]`. Each has a two-byte address operand.
- **R016. Indirect data access:** Instructions `47..54` first read an 11-bit pointer from `RAM[a11]`. `47/48/49/4A` write `A/B/RL/RH` to `RAM[pointer]`; `4B/4C` read `RAM[pointer]` into `A/B`; `4D/4E/4F/50` write `A/B/RL/RH` to `RAM[pointer]` and then write `pointer+1` back to `RAM[a11]`; `51/52` read `RAM[pointer]` into `A/B` and write `pointer+1` back; `53/54` read `RAM[pointer-1]` into `A/B` and write `pointer-1` back to `RAM[a11]`.
- **R017. User-stack access:** `55/56/57/58` write `A/B/RL/RH` to `STACK[USP]`; `59/5A` read `STACK[USP]` into `A/B`. These do not change `SP` or `USP`.
- **R018. Arithmetic:** `5B R=unsigned(A)+unsigned(B)`; `5C R=signed(A)+signed(B)` sign-extended to 32 bits; `5D ACC=ACC+R`; `5E R=unsigned(A)*unsigned(B)`; `5F R=signed(A)*signed(B)`; `60 ACC=ACC+unsigned(A)*unsigned(B)`; `61 ACC=ACC+signed(A)*signed(B)`; these two instructions leave `R` unchanged. Results wrap to 32 bits.
- **R019. Shift and logic:** `62 R=ACC >> A[5:0]` logical; `63 R=$signed(ACC) >>> A[5:0]`; `64 R=ACC << A[5:0]`; `65 RL=~A`; `66 RL=~B`; `67 RL=A&B`; `68 RL=A|B`; `69 RL=A^B`. Logic results zero-fill `RH`.
- **R020. Counters and compares:** `6A USP=USP+1`; `6B I=I+1`; `6C J=J+1`; `6D USP=USP-1`; `6E I=I-1`; `6F J=J-1`; `70 R=I-N`; `71 R=J-M`; `72` increments `RAM[a11]`, writes it back, then sets `R` to that value minus `RAM[a11+1]`; `73` is the analogous decrement. Arithmetic wraps at the destination width.
- **R021. Peripheral access:** `74 PORT[a8]=A[7:0]`; `75 A={8'h00,PORT[a8]}`; `76 PORT[a8]=k8`, encoded as opcode, data byte, address byte.

## External-memory timing and completion

- **R022.** Code, data, and stack sources respond combinationally to their address outputs. The processor may take multiple cycles per instruction and exposes no wait input.
- **R023.** For stores, the matching write-enable identifies the sole commit cycle; address and output data are valid throughout that cycle. Reads are sampled on a rising edge while the address is presented.
- **R024.** Program completion is observed when `state` returns to `8'h00` after having left it. There is no separate done pulse. A terminating program uses opcode `FF`.

Both functional suites use the workload-related watchdog
`256 + 1024 * (instruction_budget + interrupt_budget)` rising edges, counted
from the accepting run/interrupt edge through completion. `instruction_budget`
is an upper bound on the dynamic number of executed instructions along the
tested path, including service routines, calls, returns and STOP;
`interrupt_budget` counts serviced requests. The four original benchmark
programs and the smoke program each execute six instructions and no interrupts,
so each uses 6400 clocks. Additional tests declare their own path budget.
The 1024-clock allowance covers serialized arithmetic (including 63-bit shifts)
and multi-cycle external-memory control with wide margin, plus 256 startup
clocks. Implementations may use different cycles per instruction within
the stated limit; useful-work performance is measured separately.

## Interrupts

- **R025.** Requests have fixed priority `int0`, then `int1`, then `int2`, with vectors `12'hFFD`, `12'hFFA`, and `12'hFF7`. A request can start service while stopped or interrupt execution. An interrupt taken during execution preserves return `IP`, `R`, and flags on the external stack; one taken while stopped creates no saved frame. `RETI` restores a saved frame when present and otherwise stops.
- **R026.** Interrupt enable filtering is external to `Nano_cpu`. On entry the core addresses peripheral location `8'h01`, reads `io_i`, writes that value back with the selected request bit set, and prevents nested service until `RETI`. Software clears the external pending flag before `RETI` if retriggering is not desired.
- **R029.** Interrupt requests are level-sensitive and are not accepted as one-edge pulses. For a legal interrupt transaction, select the highest-priority asserted request at the accepting rising edge, then keep that request asserted and every higher-priority request deasserted until `code_add` first presents its vector address. Lower-priority requests may change during this interval because they cannot change the selection. The selected request may be withdrawn after the vector address becomes visible. Changing the selected request or a higher-priority request earlier is outside this interface contract.

## Corner conditions

- **R027.** Address and pointer arithmetic wraps at the declared port width. Arithmetic destinations wrap at 16 or 32 bits as stated. There are no alignment restrictions.
- **R028.** Reset dominates all other inputs. Requests coincident with reset have no effect. Outside reset, an interrupt observed at an instruction-fetch boundary takes precedence over decoding that fetched opcode.
