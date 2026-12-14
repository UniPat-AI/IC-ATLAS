# Reference layout

This SKY130 layout implements the bandgap voltage reference. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `df79ac51b9760dd0ddc692d6716f0fd84a7182148955588328be016cd98ce2fe` (81,526 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 503.5096 |
| line_regulation | `line_supply_19.line_regulation` | 5.117107000129906e-06 |
| power | `dc_bandgap_simple.dut_total_input_power_w` | 1.4037117587571493e-06 |
| temperature_span | `dc_bandgap_simple.delta_worst` | 0.007400000000000073 |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
