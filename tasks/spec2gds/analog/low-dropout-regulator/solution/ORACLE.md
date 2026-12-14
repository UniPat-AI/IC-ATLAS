# Reference layout

The low-dropout regulator uses parallel pass devices to supply the output load. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `1f5ecfed95de0e7b99cd51ba01dca19c37d26594680da1d4a45b7adb4efb9968` (1,135,760 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 4,790.59883 |
| load_regulation | `regulator_measurements.load_regulation` | 0.0007299999999998974 |
| power | `regulator_measurements.p_bias_en18_net` | 3.571409682425608e-05 |
| supply_feedthrough | `regulator_measurements.psrr_band_max_lin` | 0.028448816687060886 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
