# Functional contract

## Values

`uio_in` is an 8-bit two's-complement value in -128 through 127. A legal packed weight is `ui_in` in 0 through 242. Express `ui_in` as five base-3 digits, most-significant digit first; digit 0 means weight 0, digit 1 means +1, and digit 2 means -1. Thus 0 encodes five zeros, 1 encodes `[0,0,0,0,+1]`, and 242 encodes five -1 weights (`src/1_58bit_mul.v:215-218`, `src/1_58bit_mul.v:220-222`, `src/1_58bit_mul.v:460-464`). Values 243 through 255 are reserved and shall not be used in a legal transaction.

## Reset and idle

Reset is synchronous and active low: state changes caused by reset occur only on a rising `clk` edge with `rst_n=0` (`src/1_58bit_mul.v:39`, `src/1_58bit_mul.v:119-125`). A legal reset sequence holds `rst_n=0` and `ena=1` for at least four consecutive rising edges. During reset the values on `ui_in` and `uio_in` are ignored and `uo_out` is unspecified. After `rst_n` is deasserted, `uo_out` remains unspecified until the first result byte is sampled according to the schedule below. Deassert `rst_n` before a rising edge; the first input group may begin on that edge.

At all times, `uio_out=0` and `uio_oe=0` (`src/1_58bit_mul.v:36-37`).

## Operation

One operation consumes `N` complete input groups, where `N>=1`. Each group occupies exactly three consecutive rising edges with `rst_n=1` and `ena=1`. Number those cycles `s=0,1,2`. Their packed bytes decode to fifteen weights by concatenating the five decoded weights from cycle 0, then cycle 1, then cycle 2. Their activation bytes form three signed values in the same cycle order.

For every group, form a 15 by 3 outer product. The operation result is the element-wise sum of these outer products over all `N` groups. Legal stimulus must keep every exact signed integer sum in -65536 through 65535 (`src/1_58bit_mul.v:96-115`, `src/1_58bit_mul.v:189-202`).

After the final group's third edge, drive `ui_in=0`, `uio_in=0`, and `ena=1` for three further rising edges. Then drive `ena=0` for exactly one rising edge, still with zero data. That rising edge is the capture edge: once clocked state updates from that edge have taken effect, `uo_out` is result byte 0 (`src/1_58bit_mul.v:57-71`, `src/1_58bit_mul.v:163-182`). Consecutive operations shall not overlap.

Sample result byte 0 after the capture edge itself, without waiting for another rising edge. Before the next rising edge, return `ena=1` and keep zero data; that next edge advances the output to byte 1. Sample bytes 1 through 44 after their corresponding next 44 rising edges. Keep zero data for one further rising edge before starting another operation. The 45 bytes are row-major: rows 0 through 14, and within each row columns 0 through 2. For exact signed integer result `x`, the emitted byte is `(x >> 8) mod 256`, i.e. bits `[15:8]` of its two's-complement representation (`src/1_58bit_mul.v:168-182`, `src/1_58bit_mul.v:211-212`). No saturation, rounding, overflow indication, or backpressure is provided.

Inputs outside the legal protocol, reserved packed weights, reset shorter than specified, a multi-cycle low pulse on `ena`, or overlap between readout and a new operation have unspecified results.
