# `gcd` — interface specification (normative, frozen)

This file freezes the module boundary. Names, directions and widths below are exact
and must be reproduced character-for-character in the implementation: the module is
instantiated by port name, so a renamed, resized, added or removed port will not
connect.

## 1. Module

```verilog
module gcd
(
  input  wire clk,
  input  wire [  31:0] req_msg,
  output wire req_rdy,
  input  wire req_val,
  input  wire reset,
  output wire [  15:0] resp_msg,
  input  wire resp_rdy,
  output wire resp_val
);
```

Top module name: **`gcd`**. Clock port: **`clk`**. There are no parameters, no
`include` files, and no other ports. Whether a port is declared `wire`/`reg` or
`output wire`/`output reg` is your choice; the name, direction and width are not.

## 2. Port table

| # | port | direction | width | semantics |
|---|---|---|---|---|
| 1 | `clk` | input | 1 | Single clock. Every sequential state update happens on the **rising** edge. There is no second clock domain and no gated or divided internal clock. |
| 2 | `req_msg` | input | 32 | Request payload. `req_msg[31:16]` is the first operand `a`; `req_msg[15:0]` is the second operand `b`. Both are **unsigned** 16-bit integers. Sampled at the rising edge that accepts the request; unconstrained at every other time. |
| 3 | `req_rdy` | output | 1 | Request-channel ready. High exactly when the module can accept a request at the next rising `clk` edge, and therefore low at every edge from an accepting edge through the retirement of that request's response — no grace cycle (`functional.md` R011). Must not depend on `req_val`. |
| 4 | `req_val` | input | 1 | Request-channel valid. High when the driver is offering the operands currently on `req_msg`. |
| 5 | `reset` | input | 1 | **Active-high, synchronous** reset. Sampled on the rising edge of `clk`. See §3 of `functional.md`. |
| 6 | `resp_msg` | output | 16 | Response payload: the greatest common divisor of the accepted operand pair, as an unsigned 16-bit integer. **Meaningful only while `resp_val` is high**; its value at any other time is unspecified and is not observed. |
| 7 | `resp_rdy` | input | 1 | Response-channel ready. High when the receiver will accept the response at the next rising `clk` edge. |
| 8 | `resp_val` | output | 1 | Response-channel valid. High when `resp_msg` carries the result of an accepted request that has not yet been retired — and low from the edge at which `reset` is sampled high, which discards such a result (`functional.md` R014, R021a). Must not depend on `resp_rdy`. |

No port is tri-state or bidirectional. `req_rdy`, `resp_msg` and `resp_val` are
always driven; there is no high-impedance or open-drain state anywhere on the
boundary.

## 3. Handshake convention

Both channels use the same val/rdy convention, and it is the only transfer
mechanism on this boundary:

> A transfer occurs on a rising edge of `clk` if and only if that channel's valid
> and ready signals are **both** high immediately before that edge.

* Request channel: valid is `req_val` (driven by the caller), ready is `req_rdy`
  (driven by this module). The transferred value is `req_msg`.
* Response channel: valid is `resp_val` (driven by this module), ready is
  `resp_rdy` (driven by the caller). The transferred value is `resp_msg`.

The two ready signals are **not** permitted to be functions of their own channel's
valid signal, in either direction: `req_rdy` may not depend combinationally on
`req_val`, and `resp_val` may not depend combinationally on `resp_rdy`. A caller is
entitled to decide whether to raise `req_val` after looking at `req_rdy` in the same
cycle, and to decide whether to raise `resp_rdy` after looking at `resp_val` in the
same cycle, without creating a combinational loop.

## 4. Reset

`reset` is **active high** and **synchronous**: it takes effect at rising edges of
`clk` and has no effect between edges. One rising edge with `reset` high is
sufficient to place the module in the observable reset state; holding it high for
more edges is also legal and changes nothing. `reset` takes precedence over every
other clause of the contract at the edge it is sampled high, including over a
computed response that is waiting to be retired: that response is discarded, not
delivered. The full reset contract — what is observable after deassertion, what
happens to an operation that was in flight, and when the first request may be
accepted — is in `functional.md` §3.

## 5. Timing contract

* All sequential elements are clocked by the rising edge of `clk`.
* There are no asynchronous inputs: `reset`, `req_val`, `req_msg` and `resp_rdy` are
  all synchronous to `clk` and are sampled at rising edges.
* There is no combinational path from `req_msg` to `resp_msg` that must settle
  within the accepting cycle; `resp_msg` is only read while `resp_val` is high, which
  is at least one rising edge after the request is accepted (`functional.md` §6).
* The design is single-clock and fully synchronous. Latches, multi-cycle paths,
  clock gating cells written as behavioural clock expressions, and `always @(negedge
  clk)` blocks are outside this contract.
