# BLAKE2s byte-stream contract

## Result

For each legal transaction the design returns the unkeyed, sequential-mode
BLAKE2s digest of the supplied message. BLAKE2s uses 32-bit words, 64-byte
blocks, 10 compression rounds, fanout 1, depth 1, and no salt or
personalization. Digest bytes appear in standard digest order (the byte order
printed by RFC 7693 and common BLAKE2s tools).

A legal transaction has message length 2 through `2^64-1` bytes, digest length
1 through 32 bytes, and key length zero. Behavior for other configurations,
protocol violations, or a new configuration before the prior digest completes
is unspecified.

## Reset and enable

`rst_n` is active-low and sampled synchronously on rising `clk`. Hold `rst_n=0`
for at least two rising edges while holding `ena=1`, then deassert it before a
rising edge. After that edge, wait one further rising edge before presenting
the first CONFIG byte. The first legal transaction is then the configuration
sequence below. No output value or valid/ready indication is required while
reset is asserted; after the stated one-edge recovery, output-valid is low and
the interface accepts the configuration sequence.

Keep `ena=1` throughout every legal transaction. If it is low, acceptance of
new transfers and the values of transaction-related outputs are unspecified.

## Configuration

Present exactly ten CONFIG transfers (`cmd=00`) consecutively:

1. Byte 0 is zero (key length).
2. Byte 1 is the digest length `nn`, in the range 1 through 32.
3. Bytes 2 through 9 are the 64-bit message length `ll`, least-significant byte
   first.

Deassert valid or begin block data after byte 9. A non-CONFIG transfer ends and
resets configuration-byte indexing.

## Block transfer

Every block presented to the interface is exactly 64 transfers. The legal-input
protocol assumes that the sender partitions the message into 64-byte blocks and
zero-pads only the final block to 64 bytes:

- Mark the first byte of the first block START (`cmd=01`).
- Mark ordinary bytes DATA (`cmd=10`).
- Mark the last real message byte of the final block LAST (`cmd=11`).
- As part of that protocol assumption, if the final block needs padding,
  present each zero padding byte as DATA.

Under this protocol assumption, the START and LAST markers remain associated
with the whole 64-byte block, so padding after LAST is legal and required. For a
message longer than one block,
wait until ready is high before starting each subsequent block. Transfers may
be separated by cycles with valid low, but the sender shall not transfer a byte
when ready is low.

## Digest stream

Use normal output mode (`uio_in[5:4]=00`) for functional hashing. After the
final 64-byte block, sample the output values stable immediately before each
rising edge. The first such edge with `uio_out[7]=1` is an advance notice;
discard `uo_out` captured on that edge. On each of the next `nn` rising edges,
`uio_out[7]` remains high and `uo_out` carries one digest byte. Concatenate
those `nn` bytes in observation order. There is no output backpressure; the
receiver must sample every digest byte.

Ready (`uio_out[3]`) may deassert during compression. It is permission to send
block bytes, not a qualifier for digest output. A new transaction may start
only after all `nn` digest bytes have been observed and output-valid is low.

## Functional simulation watchdog

Both functional suites use a transaction budget of
`1024 + 65536 * ceil(message_bytes / 64) + 256 * digest_bytes` rising edges,
from the first configuration byte through the final digest byte, with `ena=1`
and the receiver continuously sampling output. The sender offers the next byte
at the next falling edge for which ready is high and does not insert optional
idle cycles. Every block byte, including padding, obeys ready. Configuration
bytes do not require ready. This finite watchdog includes device backpressure
and compression time; optional sender delays are not an implementation latency.
It gives 1024 clocks per padded input byte plus startup/output allowance, leaving
room for serialized implementations. Useful-work performance is measured
separately; the bound does not prescribe an implementation's latency.

## Diagnostic output modes

Output mode is sampled from `uio_in[5:4]`. Mode `01` loops the registered input
byte to `uo_out`; mode `10` loops a reconstructed control byte to `uo_out`; and
mode `11` selects a slower result stream. These modes are diagnostic and are
not legal during a functional hashing transaction, so their detailed timing is
outside the functional hashing contract.
