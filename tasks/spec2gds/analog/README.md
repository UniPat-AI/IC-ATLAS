# Analog Spec-to-GDS task sizes

The 9 analog tasks contain 833 tracked files totaling 15.85 MiB uncompressed. Counting identical file contents once gives 10.00 MiB.

The largest file is the low-dropout regulator layout (1.08 MiB). The solution and the verifier each include an identical copy. [Solution GDS](low-dropout-regulator/solution/layout.gds) and [verifier GDS](low-dropout-regulator/tests/reference_layout.gds)

Sizes are in MiB. Each task total includes the files at its root as well as the three directories shown.

| Task | Total | Environment | Solution | Tests |
| --- | ---: | ---: | ---: | ---: |
| [bandgap-reference](bandgap-reference/) | 1.02 | 0.19 | 0.28 | 0.54 |
| [current-dac-8bit](current-dac-8bit/) | 1.62 | 0.05 | 1.01 | 0.55 |
| [gpio-output-predriver](gpio-output-predriver/) | 2.32 | 0.07 | 0.82 | 1.43 |
| [low-dropout-regulator](low-dropout-regulator/) | 2.89 | 0.08 | 1.31 | 1.49 |
| [opamp-high-gbw](opamp-high-gbw/) | 1.37 | 0.06 | 0.56 | 0.75 |
| [phase-locked-loop](phase-locked-loop/) | 2.42 | 0.06 | 1.31 | 1.04 |
| [power-on-reset](power-on-reset/) | 1.54 | 0.07 | 0.63 | 0.83 |
| [sar-adc-12bit](sar-adc-12bit/) | 1.04 | 0.05 | 0.43 | 0.54 |
| [switched-cap-2to1-converter](switched-cap-2to1-converter/) | 1.62 | 0.05 | 0.67 | 0.89 |
