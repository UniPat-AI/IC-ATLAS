# Frozen interface

The implementation top module shall be named `sha1` and shall expose exactly the following ports. [R001]

| Port | Direction | Width | Semantics |
|---|---|---:|---|
| `clk` | input | 1 | Rising-edge transaction clock. |
| `reset_n` | input | 1 | Asynchronous active-low reset. |
| `cs` | input | 1 | Qualifies the current bus access. |
| `we` | input | 1 | With `cs=1`, selects write (`1`) or read (`0`). |
| `address` | input | 8 | Word-register address for the qualified access. |
| `write_data` | input | 32 | Data sampled on a qualified write. |
| `read_data` | output | 32 | Combinational result of a qualified read; zero when no read value is selected. |
| `error` | output | 1 | Combinational read-decode indication: asserted on block, digest, and unimplemented-address reads; clear otherwise. |

There are no parameters. All multi-bit ports use the declared Verilog bit order shown by their widths. [R002]
