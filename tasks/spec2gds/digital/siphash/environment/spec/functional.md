# Functional contract

## Function

`siphash` processes caller-supplied 64-bit blocks using the SipHash ARX
construction. The caller supplies the 128-bit key, selects C compression rounds
and D finalization rounds, performs initialization, compresses every message
block including the final length/padding block, and then finalizes. The legal
round-count range is 1 through 15 for each count; reset selects SipHash-2-4.

For standard SipHash byte strings, pack the first byte of each 8-byte chunk into
the least-significant byte of the 64-bit `MI` value. The final partial chunk is
zero-filled and the message length modulo 256 is placed in bits `[63:56]`.
Thus a 14-byte message `00..0d` uses blocks `0x0706050403020100` and
`0x0e000d0c0b0a0908`. Message splitting and this padding block are caller
responsibilities; the module does not infer length. The following algorithm is
self-contained; no external RTL or documentation is needed to implement it.

### Complete Algorithm

All state variables and message blocks below are unsigned 64-bit words.
Addition wraps modulo `2^64`, `xor` is bitwise exclusive-or, and
`ROL(value,n)` rotates a 64-bit word left by n bits. Statements are sequential.

```text
SipRound:
    v0 = v0 + v1
    v1 = ROL(v1, 13) xor v0
    v0 = ROL(v0, 32)
    v2 = v2 + v3
    v3 = ROL(v3, 16) xor v2
    v0 = v0 + v3
    v3 = ROL(v3, 21) xor v0
    v2 = v2 + v1
    v1 = ROL(v1, 17) xor v2
    v2 = ROL(v2, 32)

INIT:
    k0 = (KEY1 << 32) | KEY0
    k1 = (KEY3 << 32) | KEY2
    v0 = k0 xor 0x736f6d6570736575
    v1 = k1 xor 0x646f72616e646f6d
    v2 = k0 xor 0x6c7967656e657261
    v3 = k1 xor 0x7465646279746573
    if CONFIG[0] == 1: v1 = v1 xor 0xee

COMPRESS (for each caller-supplied block, including final padding):
    block = (MI1 << 32) | MI0
    v3 = v3 xor block
    repeat C times: SipRound
    v0 = v0 xor block

FINALIZE:
    v2 = v2 xor (0xee if CONFIG[0] == 1 else 0xff)
    repeat D times: SipRound
    first = v0 xor v1 xor v2 xor v3
    WORD0 = first[31:0]; WORD1 = first[63:32]
    if CONFIG[0] == 1:
        v1 = v1 xor 0xdd
        repeat D times: SipRound
        second = v0 xor v1 xor v2 xor v3
        WORD2 = second[31:0]; WORD3 = second[63:32]

C = PARAM[3:0]; D = PARAM[7:4]
```

An empty byte string still supplies one all-zero padding block. A length
divisible by eight supplies all full blocks and then a separate padding block.
The first 64-bit result occupies the low half of the long-mode result. For the
standard key `00..0f`, long-mode SipHash-2-4 of an empty byte string is
`0x930255c71472f66de6a825ba047f81a3` in `{WORD3,WORD2,WORD1,WORD0}`.

## Reset

Reset is synchronous and active low. On every rising `clk` edge with
`reset_n=0`, the interface registers and operation state are reset. Immediately
after such an edge, observable reads have these values:

- `STATUS=0x00000001` (`READY=1`, `VALID=0`);
- `PARAM=0x00000042` (C=2, D=4);
- `WORD0..WORD3=0`;
- name and version constants retain their fixed combinational values;
- all other readable locations return zero.

Key, message, configuration, and saved result state are cleared. Deasserting
`reset_n` does not itself change state. Starting with the first rising edge for
which `reset_n=1`, configuration/key writes are legal, and the first command
shall be `INIT`. (`src/rtl/siphash.v:180-204`,
`src/rtl/siphash_core.v:149-171`)

## Command protocol

Commands are issued by one selected write to `CTRL`: `0x1` for `INIT`, `0x2`
for `COMPRESS`, or `0x4` for `FINALIZE`. For a portable transaction, exactly
one command bit shall be set; this is a contract assumption because the sources
define command priority but do not specify combined commands. Each command
write is a one-cycle event; software need not write zero afterward.

A command is legal only when `STATUS.READY=1`. As a contract assumption,
configuration, PARAM, key, and message writes shall also be performed while
ready. Behavior of a command while `READY=0`, of multiple command bits in one
write, or of round counts outside 1..15 is outside this contract. Input
registers shall remain unchanged from a command's acceptance until `READY`
returns to 1.

- `INIT` loads a fresh key-dependent state using the current key and CONFIG
  mode. `READY` remains 1 and `VALID` becomes 0. It must precede compression or
  finalization for each message.
- `COMPRESS` consumes the current 64-bit `MI` block. `READY` becomes 0 while the
  block is processed, then returns to 1. `VALID` is not asserted by compression.
  More blocks may then be written and compressed.
- `FINALIZE` consumes no new block. It operates on the state after the last
  compression. `READY` becomes 0, then returns to 1 together with `VALID=1`.
  The top-level result registers capture the completed core result on the next
  rising edge. A caller shall therefore wait one additional rising edge after
  first observing `READY=1 && VALID=1` before reading WORD0..WORD3.

The ready gating requirement and transaction sequence follow the externally
visible signals implemented at `src/rtl/siphash_core.v:369-424` and
`src/rtl/siphash_core.v:426-488`. The saved result updates only when valid is
asserted (`src/rtl/siphash.v:224-231`).

## Result modes

With `CONFIG[0]=0`, finalization produces a 64-bit SipHash result in
`{WORD1,WORD0}`. `WORD2` and `WORD3` are not part of the short-mode result.
With `CONFIG[0]=1`, finalization produces a 128-bit result in
`{WORD3,WORD2,WORD1,WORD0}`. Mode and round counts are sampled through the
transaction and shall not be changed between `INIT` and completion of
`FINALIZE`. Domain separation and result ordering are defined in the complete
algorithm above.

For the standard key bytes `00 01 ... 0f`, KEY0 through KEY3 are respectively
`0x03020100`, `0x07060504`, `0x0b0a0908`, and `0x0f0e0d0c`. In short mode with
C=2 and D=4, the 15-byte standard message `00 01 ... 0e`, including its padded
block, shall produce `0xa129ca6149be45e5` in `{WORD1,WORD0}`. This is the
SipHash-2-4 Appendix A vector and fixes byte/result ordering independently of
implementation structure.

`VALID` remains asserted after a completed finalization until a later `INIT` or
synchronous reset clears it. Result registers retain their last completed value
until a later finalization completes or reset occurs. Reads and ordinary data
writes do not acknowledge or clear `VALID`. (`src/rtl/siphash_core.v:369-378`,
`src/rtl/siphash_core.v:446-488`, `src/rtl/siphash.v:224-231`)
