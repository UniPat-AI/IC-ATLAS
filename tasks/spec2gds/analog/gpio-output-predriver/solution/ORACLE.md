# Reference layout

The GPIO output predriver controls the pull-up and pull-down paths of the I/O pad. The top cell in [layout.gds](layout.gds) is `layout`.

GDS SHA-256: `9df6f908f9353576d227d123b273e6fec3bff8a02094c689138a3f73b06b839e` (608,632 bytes).

Recorded reference measurements from the task verifier:

| Metric | Measurement | Value |
| --- | --- | ---: |
| area | bbox µm² | 2,313 |
| drive_droop | `drive_droop.droop_pd_worst` | 2.513e-04 V |
| turn_on_delay | `predrive_dynamics.turn_on_delay_worst` | 2.3934769164934803e-09 s |
| power | `predrive_dynamics.positive_input_power_w` | 1.9592338703251343e-04 W |

See the [measurement specification](../environment/TESTING.md) and [source notices](../environment/licenses/NOTICE).
