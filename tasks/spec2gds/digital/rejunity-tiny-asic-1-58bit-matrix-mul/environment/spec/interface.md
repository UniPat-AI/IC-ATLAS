# Frozen interface

The implementation top module shall be `tt_um_rejunity_1_58bit` and shall expose exactly the following ports (`src/1_58bit_mul.v:26-35`).

| Port | Direction | Width | Observable meaning |
|---|---|---:|---|
| `ui_in` | input | 8 | Packed ternary weights, one group of five weights per cycle |
| `uo_out` | output | 8 | Serialized result byte |
| `uio_in` | input | 8 | Signed two's-complement activation byte |
| `uio_out` | output | 8 | Constant zero |
| `uio_oe` | output | 8 | Constant zero; all bidirectional pads remain inputs |
| `ena` | input | 1 | High for input/compute/read-shift cycles; low on the result-capture/restart edge |
| `clk` | input | 1 | Rising-edge clock |
| `rst_n` | input | 1 | Active-low synchronous reset |

All inputs and outputs are sampled or observed relative to rising edges of `clk`. There are no ready, valid, error, or interrupt ports.
