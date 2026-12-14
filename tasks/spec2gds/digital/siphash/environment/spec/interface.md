# SipHash top-level interface

The implementation top module shall be named `siphash` and shall expose exactly
the following ports. All signals are active high unless stated otherwise.

| Port | Direction | Width | Semantics |
|---|---|---:|---|
| `clk` | input | 1 | Rising-edge clock. |
| `reset_n` | input | 1 | Active-low, synchronous reset. |
| `cs` | input | 1 | Selects one register-interface access. |
| `we` | input | 1 | With `cs=1`, `1` selects a write and `0` selects a read. |
| `addr` | input | 8 | Byte-sized register selector; addresses are the values in the register map, with no byte-address scaling. |
| `write_data` | input | 32 | Write payload sampled on a rising edge for a selected write. |
| `read_data` | output | 32 | Combinational read result for a selected read; zero when there is no selected read or the address is not readable. |

The port declaration is fixed by `src/rtl/siphash.v:41-49`. The implementation
has one clock domain and no asynchronous reset behavior is required.

## Bus timing

A write is accepted on a rising edge for which `cs=1` and `we=1`; `addr` and
`write_data` must be stable for that edge. A read is combinational: while
`cs=1` and `we=0`, `read_data` reflects the selected address. The reader must
sample it while those controls and `addr` are stable. There are no wait,
acknowledge, or error ports. (`src/rtl/siphash.v:186-223`,
`src/rtl/siphash.v:239-288`)

## Register map

| Address | Name | Access | Observable value or write effect |
|---:|---|---|---|
| `0x00` | NAME0 | R | `0x73697068` (`"siph"`). |
| `0x01` | NAME1 | R | `0x61736820` (`"ash "`). |
| `0x02` | VERSION | R | `0x322e3030` (`"2.00"`). |
| `0x08` | CTRL | W | Bits `[2:0]` are `FINALIZE`, `COMPRESS`, `INIT`; see command protocol. Other bits ignored. Reads return zero. |
| `0x09` | STATUS | R | Bits `[31:2]=0`, bit 1 `VALID`, bit 0 `READY`. Writes have no effect. |
| `0x0a` | CONFIG | W | Bit 0 selects 128-bit long output when `1`, 64-bit short output when `0`; other bits ignored. Reads return zero. |
| `0x0b` | PARAM | R/W | Bits `[3:0]` are compression-round count C; bits `[7:4]` are final-round count D. Read bits `[31:8]` are zero. |
| `0x10` | KEY0 | W | Key bits `[31:0]`. Reads return zero. |
| `0x11` | KEY1 | W | Key bits `[63:32]`. Reads return zero. |
| `0x12` | KEY2 | W | Key bits `[95:64]`. Reads return zero. |
| `0x13` | KEY3 | W | Key bits `[127:96]`. Reads return zero. |
| `0x18` | MI0 | W | Message-block bits `[31:0]`. Reads return zero. |
| `0x19` | MI1 | W | Message-block bits `[63:32]`. Reads return zero. |
| `0x20` | WORD0 | R | Result bits `[31:0]`. Writes have no effect. |
| `0x21` | WORD1 | R | Result bits `[63:32]`. Writes have no effect. |
| `0x22` | WORD2 | R | Result bits `[95:64]`. Writes have no effect. |
| `0x23` | WORD3 | R | Result bits `[127:96]`. Writes have no effect. |

All unlisted addresses read as zero and writes to them have no effect. The map,
constant values, concatenation order, and decode behavior are defined by
`src/rtl/siphash.v:55-94`, `src/rtl/siphash.v:149-154`, and
`src/rtl/siphash.v:249-285`.

The PARAM encoding is C in `[3:0]` and D in `[7:4]`. A selected write stores
`write_data[7:0]`, the D input is extracted from stored bits `[7:4]`, and a read
returns the stored byte (`src/rtl/siphash.v:205-214`,
`src/rtl/siphash.v:249-277`, `src/rtl/siphash.v:149-152`).
