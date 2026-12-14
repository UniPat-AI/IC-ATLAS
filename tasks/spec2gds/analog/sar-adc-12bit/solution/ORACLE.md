# Reference layout

This layout implements a 12-bit successive-approximation analog-to-digital converter. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `e89068a540d2563399e20891d979a5d997541a331154a9553055f3754d6d8e13` (126,294 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 974.18 |
| power | `adc_multi_boundary.maximum_positive_input_power_w` | 6.754352267118739e-06 |
| boundary_error | `adc_multi_boundary.boundary_error_max_lsb` | 1.5 |
| process_corner_shift | `adc_multi_boundary.process_corner_shift_max_lsb` | 2.0 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
