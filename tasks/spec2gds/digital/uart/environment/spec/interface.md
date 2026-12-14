# `uart` — interface specification (normative, frozen)

This file freezes the module boundary. Names, directions and widths below are
exact and must be reproduced character-for-character in the implementation; the
module is instantiated **by port name**, so a renamed, missing or extra port is a
build failure, not a warning.

Behaviour is specified in `functional.md`. Where this file states a width or a
direction and `functional.md` describes what the signal does, the two are
describing the same contract.

## 1. Module

```verilog
module uart #
(
    parameter DATA_WIDTH = 8
)
(
    input  wire                   clk,
    input  wire                   rst,

    /*
     * AXI input
     */
    input  wire [DATA_WIDTH-1:0]  s_axis_tdata,
    input  wire                   s_axis_tvalid,
    output wire                   s_axis_tready,

    /*
     * AXI output
     */
    output wire [DATA_WIDTH-1:0]  m_axis_tdata,
    output wire                   m_axis_tvalid,
    input  wire                   m_axis_tready,

    /*
     * UART interface
     */
    input  wire                   rxd,
    output wire                   txd,

    /*
     * Status
     */
    output wire                   tx_busy,
    output wire                   rx_busy,
    output wire                   rx_overrun_error,
    output wire                   rx_frame_error,

    /*
     * Configuration
     */
    input  wire [15:0]            prescale

);
```

Top module name: **`uart`**. Clock port: **`clk`**. There are **fifteen ports**
(`clk` plus fourteen others) and one parameter — the same fifteen rows as the port
table in §3. Do not add ports, do not rename ports, do not change widths.

## 2. Parameter

| parameter | default | range | meaning |
|---|---|---|---|
| `DATA_WIDTH` | `8` | ≥ 1 | Width of `s_axis_tdata`/`m_axis_tdata` **and** the number of data bits in one serial character. |

`DATA_WIDTH` must be declared with default value `8`. **Every check in this task
instantiates the module with the default value**, so an implementation that is
correct only at `DATA_WIDTH = 8` is fully acceptable; supporting other widths is
permitted but never required and never rewarded.

## 3. Port table

| # | port | direction | width | semantics |
|---|---|---|---|---|
| 1 | `clk` | input | 1 | The single clock. Every sequential state update happens on its **rising** edge. There is no second clock domain and no derived or gated clock at the boundary. |
| 2 | `rst` | input | 1 | **Active-high, synchronous** reset. Sampled on the rising edge of `clk`; a pulse that does not cover a rising edge need not be observed. See `functional.md` §3. |
| 3 | `s_axis_tdata` | input | `DATA_WIDTH` | Transmit byte. Sampled on the edge that completes the input handshake; bit 0 is the first bit put on the wire. |
| 4 | `s_axis_tvalid` | input | 1 | Transmit byte valid. AXI4-Stream source qualifier. |
| 5 | `s_axis_tready` | output | 1 | Transmit byte accepted. AXI4-Stream sink qualifier; 1 means the transmitter will take a byte on the next rising edge on which `s_axis_tvalid` is also 1. |
| 6 | `m_axis_tdata` | output | `DATA_WIDTH` | Last received character. Meaningful while `m_axis_tvalid` is 1. Bit 0 is the first bit received off the wire. |
| 7 | `m_axis_tvalid` | output | 1 | A received character is available in the output register. |
| 8 | `m_axis_tready` | input | 1 | Sink accepts the received character. |
| 9 | `rxd` | input | 1 | Serial receive line, idle high. Asynchronous with respect to `clk`: it may change at any time and is not guaranteed to be glitch-free at the pad, so it must be registered before use. |
| 10 | `txd` | output | 1 | Serial transmit line, idle high. Always driven, never tri-state. |
| 11 | `tx_busy` | output | 1 | Transmitter is sending a character. |
| 12 | `rx_busy` | output | 1 | Receiver is assembling a character. |
| 13 | `rx_overrun_error` | output | 1 | **Single-cycle strobe**: a character completed while the previous one was still unread. |
| 14 | `rx_frame_error` | output | 1 | **Single-cycle strobe**: a character's stop bit was not at the idle level. |
| 15 | `prescale` | input | 16 | Bit-rate divisor. One bit time on the wire is `8 * prescale` clock cycles, i.e. `prescale = f_clk / (baud * 8)`. See `functional.md` §4. |

No port is tri-state; every output is always driven. `m_axis_tdata` is a
registered value, not a combinational function of `rxd`.

## 4. Signal grouping

Three independent groups cross this boundary:

* **Transmit path** — `s_axis_tdata`, `s_axis_tvalid`, `s_axis_tready`, `txd`,
  `tx_busy`. Bytes in, serial characters out.
* **Receive path** — `rxd`, `m_axis_tdata`, `m_axis_tvalid`, `m_axis_tready`,
  `rx_busy`, `rx_overrun_error`, `rx_frame_error`. Serial characters in, bytes
  out.
* **Shared** — `clk`, `rst`, `prescale`.

The two paths are **full duplex and functionally independent**: activity on one
never stalls, corrupts or delays the other. Their only coupling is that both use
the same `clk`, the same `rst` and the same `prescale` value.
