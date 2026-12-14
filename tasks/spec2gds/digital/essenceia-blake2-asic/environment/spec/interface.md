# Frozen interface

The implementation top module shall be `tt_um_essen` with exactly these ports.

| Port | Direction | Width | Observable meaning |
|---|---:|---:|---|
| `ui_in` | input | 8 | Byte presented with a valid command. |
| `uo_out` | output | 8 | Digest byte, or loopback byte in a diagnostic output mode. |
| `uio_in` | input | 8 | Control input: bit 0 valid, bits 2:1 command, bits 5:4 output mode; bits 3, 6, and 7 are ignored. |
| `uio_out` | output | 8 | Bit 3 is ready; bit 7 marks the advance notice and digest stream described in the functional contract; all other bits are zero. |
| `uio_oe` | output | 8 | Constant `8'h88`: only `uio_out[7]` and `uio_out[3]` are driven outputs. |
| `ena` | input | 1 | Clock-enable request. Keep high for normal operation. |
| `clk` | input | 1 | Rising-edge clock. |
| `rst_n` | input | 1 | Active-low synchronous reset. |

Inputs and outputs are sampled on rising `clk` edges. Values stable immediately
before an edge are the values captured on that edge; values changed by the
implementation because of that edge belong to the following cycle. A command
transfer occurs when `uio_in[0]` is one at a rising edge and `ena` has remained
high. Commands are `00` CONFIG, `01` START, `10` DATA, and `11` LAST. The byte
captured on that transfer edge is `ui_in`.

In normal output mode (`uio_in[5:4]=00`), `uio_out[3]` reports whether the
engine can accept block data and `uio_out[7]` announces the result stream. The sender
shall only transfer block bytes while ready is high. Configuration is sent
before block data as defined in [functional.md](functional.md).
