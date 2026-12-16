# Analog Spec-to-GDS reference designs

The nine SKY130 designs span voltage references, data converters, amplifiers and power-management circuits. The 8-bit current DAC has the most MOSFETs (2,592), and the phase-locked loop has the largest footprint (8,005.42 µm²).

| Reference layout | Width × height (µm) | Area (µm²) | MOSFETs | PNPs | Resistors | Capacitors |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Bandgap reference](bandgap-reference/) | 25.52 × 19.73 | 503.51 | 14 | 9 | 5 | 0 |
| [8-bit current DAC](current-dac-8bit/) | 75.66 × 43.08 | 3,259.43 | 2,592 | 0 | 0 | 0 |
| [GPIO output predriver](gpio-output-predriver/) | 75 × 30.84 | 2,313.00 | 239 | 0 | 0 | 0 |
| [Low-dropout regulator](low-dropout-regulator/) | 110.855 × 43.215 | 4,790.60 | 251 | 9 | 38 | 0 |
| [High-bandwidth op amp](opamp-high-gbw/) | 50.06 × 20.96 | 1,049.26 | 116 | 0 | 2 | 1 |
| [Phase-locked loop](phase-locked-loop/) | 96.3 × 83.13 | 8,005.42 | 1,245 | 0 | 16 | 51 |
| [Power-on reset](power-on-reset/) | 24.815 × 68.235 | 1,693.25 | 91 | 0 | 43 | 3 |
| [12-bit SAR ADC](sar-adc-12bit/) | 36.35 × 26.8 | 974.18 | 113 | 0 | 0 | 159 |
| [2:1 switched-capacitor converter](switched-cap-2to1-converter/) | 117.96 × 27.25 | 3,214.41 | 55 | 0 | 0 | 23 |

Width and height describe the top-level layout bounding box. Device counts include repeated devices and individual transistor fingers identified in the layout. The capacitor column counts explicit devices, including the switched-capacitor converter’s 15 MIM capacitors and eight varactors.
