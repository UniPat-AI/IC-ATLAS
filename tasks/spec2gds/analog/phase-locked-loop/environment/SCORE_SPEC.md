# phase-locked-loop: spec-input scoring, version 3.0.0

The shared experiment is TESTING.md. The spec agent chooses topology,
devices and dimensions while implementing the exact external interface. It has
no source-netlist LVS target or fixed device inventory. Native physical and
all 105 common function gates (TESTING.md: the open-loop control points, control-frequency
ratios, trim-code-1111 points and trim period ratios at TT and the gated global FET
corners, the 1 pF output-drive point, the closed-loop lock points, each with its
locked-period ratio, late-window period spread, ua[1] drift, swing and
output-waveform gates, and the rated device-voltage gates) form one eligibility gate: either fails, reward 0.
Only passing both earns `product(axis_ratio ** exponent)` over all four axes.
The exponents are 1 for lock_jitter and 1/2 for area, tuning_range and power.
The qualified live reference scores 1. There is no additive base credit or
minimum reward for qualification alone.

| Axis | Raw measurement | Direction | Domain |
| --- | --- | --- | --- |
| area | recursive GDS bounding-box area, um^2 | lower | positive |
| lock_jitter | pll_lock_response.worst_period_spread, the largest late-window period_spread over every lock point, TT and corner | lower | nonnegative, resolution 1e-3 |
| tuning_range | pll_control_response.worst_frequency_ratio, the smallest f(ua[1]=0.80 V)/f(0.45 V) = per5(0.45 V)/per5(0.80 V) over TT and the gated corners, each gated to [1.005,1.30] | higher | positive |
| power | pll_lock_response.worst_settled_input_power_w, the largest all-terminal positive input power over the settled lock window at the TT lock points, W | lower | positive |

For positive candidate c and live oracle o, lower uses o/c and higher uses
c/o. The nonnegative lock_jitter axis uses (o+1e-3)/(c+1e-3); the fixed
resolution 1e-3 keeps the ratio finite at zero spread. Area has no cutoff or numerical band. Area is the width times
height of the bounding box of the single top cell `layout`. It is taken over
all layers and hierarchy levels, including enclosed empty space and any
marker/boundary layer (KLayout `dbbox()`). Oracle values are measured live in
the same grading job. The open-loop period pll_osc.per5 is a functional gate
only, not an axis. A larger oscillator gain widens the tuning range but makes
the loop more sensitive to ripple and noise (larger lock-point period spread),
so the two performance axes trade off. Each ratio enters the product at its declared exponent; no axis
or total cap, arithmetic mean, score margin, quantization or extra rounding is
applied. Surplus on one axis can compensate on another; reward can exceed 1.
An invalid candidate positive-domain measurement, or a missing or negative
lock_jitter value, gives that axis ratio 0, so an
otherwise qualified candidate earns 0; a
missing/nonpositive period or invalid common functional value still fails
function. Required native data/completion errors are grading exceptions; an unusable oracle is ERROR without a numeric
reward. Finite-ratio/product overflow is a grading exception.

The live oracle must pass the shared function and reference-domain checks.
Strict same-GDS reuse requires one actual complete qualified live-oracle
measurement after physical checks. This specification-to-GDS task uses only the
score contract above; historical fixed-netlist score mappings do not apply.
