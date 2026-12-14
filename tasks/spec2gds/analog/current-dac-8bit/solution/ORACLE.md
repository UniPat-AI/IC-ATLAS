# Reference layout

The current-steering DAC uses a matrix of current sources with per-unit decoding and a common bias. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `5d225a7bf17572f415fd459a8878ba46913f0715255d21d2061ed76e2786c5a6` (119,528 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 3,259.4 |
| linearity | `tb_code_sweep.inl_worst_lsb` | 0.006958231 |
| dnl | `tb_code_sweep.dnl_worst_lsb` | 0.0006160185302609422 |
| power | `tb_code_sweep.maximum_positive_input_power_w` | 0.0008042487684807834 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
