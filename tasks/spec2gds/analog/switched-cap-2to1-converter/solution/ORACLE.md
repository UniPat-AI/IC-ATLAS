# Reference layout

This series-parallel switched-capacitor converter uses non-overlapping clocks to generate half the supply voltage. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `44e16e1bfafd0c92a6203f347ac896d5fa46aecdb8484bada3d3b05d41e0c826` (516,812 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 3,214.4 |
| power | `converter_measurements.dut_total_input_power_nw` | 35.25402417581987 |
| efficiency | `converter_measurements.load_efficiency_worst` | 0.8640017235601759 |
| output_impedance | `converter_measurements.output_impedance_ohm` | 92529.34571619255 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
