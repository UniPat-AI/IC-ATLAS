# XTEA Register Interface

## Top-level module

**R021:** The implementation shall provide a parameterless Verilog module named `xtea` with exactly the following ports.

| Port | Direction | Width | Semantics |
|---|---:|---:|---|
| `clk` | input | 1 | Rising-edge clock for all state updates. |
| `reset_n` | input | 1 | Active-low asynchronous reset. |
| `cs` | input | 1 | Register-interface select. |
| `we` | input | 1 | Transfer direction: `1` writes, `0` reads. |
| `address` | input | 8 | Word-register address. |
| `write_data` | input | 32 | Data sampled for an accepted write. |
| `read_data` | output | 32 | Combinational read response; zero when no defined read is selected. |

## Transfer rules

- **R001:** A write is requested on a rising edge with `cs=1` and `we=1`. It is accepted only when the status `ready` bit is `1`; writes presented while `ready=0` have no effect.
- **R002:** A read is combinational while `cs=1` and `we=0`. `read_data` shall be zero when `cs=0`, when `we=1`, or when the selected address has no defined read value.
- **R003:** After requesting an operation, software shall issue no further writes until that operation completes. Reads, especially status reads, remain legal during this interval.

## Address map

- **R020:** The complete implemented address map is exactly the table below.

| Address | Access | Value or write effect |
|---:|:---:|---|
| `8'h00` | R | `32'h78746561` (ASCII `xtea`). |
| `8'h01` | R | `32'h2d313238` (ASCII `-128`). |
| `8'h02` | R | `32'h302e3630` (ASCII `0.60`). |
| `8'h08` | W | If bit 1 is `1`, request one operation; all other bits are ignored. |
| `8'h09` | R | `{31'b0, ready}`. |
| `8'h0a` | W | Set operation mode from bit 0: `1` encrypts and `0` decrypts. |
| `8'h0c` | W | Same observable effect as `8'h0a`: set operation mode from bit 0. It does not alter the fixed round count. |
| `8'h10` | W | Key bits `[127:96]`. |
| `8'h11` | W | Key bits `[95:64]`. |
| `8'h12` | W | Key bits `[63:32]`. |
| `8'h13` | W | Key bits `[31:0]`. |
| `8'h20` | W | Input block bits `[63:32]`. |
| `8'h21` | W | Input block bits `[31:0]`. |
| `8'h30` | R | Result bits `[63:32]`. The final result is valid when `ready=1`. |
| `8'h31` | R | Result bits `[31:0]`. The final result is valid when `ready=1`. |

- **R004:** Writes to unlisted addresses are ignored. Writes to read-only addresses are ignored. Reads from write-only or unlisted addresses return zero.
- **R005:** There is no error response signal; software distinguishes accepted operation completion through the `ready` bit.
