# Reference layout

This type-II charge-pump PLL uses a phase-frequency detector, a loop filter and a programmable feedback divider. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `a252634b69bc91d27d7fb60402c1c826300a6bb9288d919899f3b3daba02d305` (600,718 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| lock_jitter | `pll_lock_response.worst_period_spread` | 0.00138 |
| tuning_range | `pll_control_response.worst_frequency_ratio` | 1.16519 |
| power | `pll_lock_response.worst_settled_input_power_w` | 0.00240303 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
