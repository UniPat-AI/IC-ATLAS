# Nano CPU frozen interface

## Top level

The required top-level module is `Nano_cpu`. It has no parameters. All ports below are mandatory; there are no implicit power, enable, ready, or byte-enable ports.

| Port | Direction | Width | Observable meaning |
|---|---:|---:|---|
| `clk` | input | 1 | Rising-edge state clock. |
| `reset` | input | 1 | Active-high asynchronous reset. |
| `run` | input | 1 | Starts execution when sampled high while stopped. |
| `state` | output | 8 | Execution status: `00` stopped, `01` start, `02` fetch/decode. Other values need not be used as handshakes. |
| `flags` | output | 8 | Arithmetic flags `{CO32,O32,N32,Z32,CO16,O16,N16,Z16}`. |
| `code_add` | output | 12 | Byte address for program input. |
| `code` | input | 8 | Program byte at `code_add`. |
| `data_add` | output | 11 | Word address for data memory. |
| `din` | input | 16 | Data-memory read value. |
| `dout` | output | 16 | Data-memory write value when `data_we=1`. |
| `data_we` | output | 1 | Active-high data-memory write strobe. |
| `stk_add` | output | 8 | Word address for stack memory. |
| `sin` | input | 16 | Stack-memory read value. |
| `sout` | output | 16 | Stack-memory write value when `stk_we=1`. |
| `stk_we` | output | 1 | Active-high stack-memory write strobe. |
| `io_add` | output | 8 | Peripheral byte address. |
| `io_i` | input | 8 | Peripheral read value. |
| `io_o` | output | 8 | Peripheral write value when `io_we=1`. |
| `io_we` | output | 1 | Active-high peripheral write strobe. |
| `int0` | input | 1 | Interrupt request 0, highest priority. |
| `int1` | input | 1 | Interrupt request 1, middle priority. |
| `int2` | input | 1 | Interrupt request 2, lowest priority. |
| `r_out` | output | 32 | Current architectural result register `R`. |

## Electrical and sampling contract

- **R001.** While `reset=0`, state changes occur on rising `clk` edges. Asserting `reset` is the asynchronous exception and may change state without a `clk` edge. External code, data, stack, and I/O reads have no request/ready handshake: the environment continuously returns the value selected by the corresponding address.
- **R002 (environment assumption).** A write is committed on a rising edge for which the matching write-enable is high, using the address and data visible for that edge.
- **R003.** Inputs must be binary and stable for the setup/hold interval of the sampling edge. Behavior for `X`/`Z` inputs is unspecified.
