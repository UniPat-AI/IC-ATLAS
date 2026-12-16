# Analog Spec-to-GDS reference designs

The nine SKY130 reference layouts range from a bandgap voltage reference with 14 MOSFETs and nine PNP transistors to an 8-bit current DAC with 2,592 MOSFETs. The PLL has the largest footprint at 8,005.42 µm².

| Reference layout | Width × height (µm) | Area (µm²) | MOSFETs | PNPs | Resistors | Capacitors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Bandgap reference](bandgap-reference/solution/layout.gds) | 25.52 × 19.73 | 503.51 | 14 | 9 | 5 | 0 |
| [8-bit current DAC](current-dac-8bit/solution/layout.gds) | 75.66 × 43.08 | 3,259.43 | 2,592 | 0 | 0 | 0 |
| [GPIO output predriver](gpio-output-predriver/solution/layout.gds) | 75 × 30.84 | 2,313.00 | 239 | 0 | 0 | 0 |
| [Low-dropout regulator](low-dropout-regulator/solution/layout.gds) | 110.855 × 43.215 | 4,790.60 | 251 | 9 | 38 | 0 |
| [High-bandwidth op amp](opamp-high-gbw/solution/layout.gds) | 50.06 × 20.96 | 1,049.26 | 116 | 0 | 2 | 1 |
| [Phase-locked loop](phase-locked-loop/solution/layout.gds) | 96.3 × 83.13 | 8,005.42 | 1,245 | 0 | 16 | 51 |
| [Power-on reset](power-on-reset/solution/layout.gds) | 24.815 × 68.235 | 1,693.25 | 91 | 0 | 43 | 3 |
| [12-bit SAR ADC](sar-adc-12bit/solution/layout.gds) | 36.35 × 26.8 | 974.18 | 113 | 0 | 0 | 159 |
| [2:1 switched-capacitor converter](switched-cap-2to1-converter/solution/layout.gds) | 117.96 × 27.25 | 3,214.41 | 55 | 0 | 0 | 23 |

Width and height are the dimensions of the GDS top cell's bounding box in KLayout. Area is their product. Each link points to the same layout used by the task verifier.

Device counts come from Magic 8.3.483 extraction of the flattened top cell (`layout`) with the SKY130A technology. Each extracted device counts once before parallel-device merging, so repeated unit devices and separately extracted fingers contribute individually. Resistors and capacitors count explicit device models. The converter's 23 capacitors include 15 MIM capacitors and eight varactors.
