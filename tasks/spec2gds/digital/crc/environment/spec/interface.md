# `lfsr_crc` — interface specification (normative, frozen)

This file freezes the module boundary. Names, directions and widths below are
exact and must be reproduced character-for-character in the implementation; the
module is instantiated **by port name** with **no parameter overrides**, so a
renamed, missing or extra port is a build failure, not a warning.

Behaviour is specified in `functional.md`. Where this file states a width or a
direction and `functional.md` describes what the signal does, the two are
describing the same contract.

## 1. Module

```verilog
module lfsr_crc
(
    input  wire        clk,
    input  wire        rst,
    input  wire [7:0]  data_in,
    input  wire        data_in_valid,
    output wire [31:0] crc_out
);
```

Top module name: **`lfsr_crc`**. Clock port: **`clk`**. There are **five ports**
(`clk` plus four others) — the same five rows as the port table in §3. Do not add
ports, do not rename ports, do not change widths.

## 2. Parameters

**No parameter is required, and none is overridden at instantiation.** Declaring
parameters is permitted, provided that

* every parameter has a default value, and
* with all parameters left at their defaults the module presents exactly the
  boundary in §1 and exactly the behaviour in `functional.md`.

Concretely: `data_in` is **8 bits wide** and `crc_out` is **32 bits wide** in the
module as delivered. An implementation that is only correct at those two widths is
fully acceptable; making the widths parametric is permitted but never required and
never rewarded. A parameter whose default changes the port widths or the computed
value away from §1 and `functional.md` is a violation of this file.

## 3. Port table

| # | port | direction | width | semantics |
|---|---|---|---|---|
| 1 | `clk` | input | 1 | The single clock. Every sequential state update happens on its **rising** edge. There is no second clock domain and no derived or gated clock at the boundary. |
| 2 | `rst` | input | 1 | **Active-high, synchronous** reset. Sampled on the rising edge of `clk`; a pulse that does not cover a rising edge need not be observed. Discards the message accumulated so far. See `functional.md` §4. |
| 3 | `data_in` | input | 8 | One message octet. Sampled **only** on a rising `clk` edge at which `rst` is 0 and `data_in_valid` is 1; its value at every other time is irrelevant. Bit 0 is the first bit of the octet for the purposes of the CRC — see `functional.md` §5.2. |
| 4 | `data_in_valid` | input | 1 | Octet-present qualifier. When 1 at a rising `clk` edge (with `rst` 0), the octet then on `data_in` is appended to the message. There is no back-pressure output: **every** such edge appends an octet, so the port is a plain enable, not a handshake. |
| 5 | `crc_out` | output | 32 | The CRC of the octets appended so far, as a **registered** value: it changes only on a rising `clk` edge, never combinationally from `data_in` or `data_in_valid`. Continuously valid — after reset it reads the CRC of the empty message, and after each appended octet it reads the CRC of the message including that octet. See `functional.md` §3 and §6. |

No port is tri-state; the output is always driven. There is no ready, done, busy
or error output: `crc_out` is meaningful in every cycle, so the module needs no
completion signalling.

## 4. Signal grouping

One group crosses this boundary:

* **Message input** — `data_in`, `data_in_valid`. One octet per accepting clock
  edge, in message order.
* **Result** — `crc_out`. A pure function of the octet sequence appended since the
  last reset (`functional.md` §5).
* **Shared** — `clk`, `rst`.

There is no second data path, no configuration port and no side channel: given
`clk`, `rst` and the sequence of (`data_in`, `data_in_valid`) values sampled at
rising edges, `crc_out` is fully determined.
