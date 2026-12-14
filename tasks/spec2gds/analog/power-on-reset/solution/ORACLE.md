# Reference layout

The reset circuit charges a timing capacitor from a reference current and compares the ramp to a threshold. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `6a441d3433f8a81e00c77cd851b60a018ee6b8da12b1215adfad3fa503fed4e1` (377,480 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 1,693.25153 |
| assertion_margin | `supply_ramp_power.assert_delay_margin` | 1.706628040732993e-04 |
| reset_margin | `supply_ramp_power.reset_window_margin` | 1.0172537928998315e-04 |
| power | `supply_ramp_power.p_all_ports_positive_mean` | 1.134024749211223e-06 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
