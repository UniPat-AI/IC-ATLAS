# Black-box task sizes

The 36 black-box tasks contain 18,204 files totaling 8.13 GiB in a checkout. Counting identical contents once gives 3.87 GiB before Git compression.

The largest file is the 91.16 MiB OpenSTA source archive used by VeriGPU. [Archive](tasks/black-box/verigpu-anonymous/tests/source/private/generic-ad-deps/c5635af68eabff46ea532c117c6cea7f736af99b1d57ad3c0860e411bce6aef0)

Sizes are in MiB. Reference and verifier columns count the contents of `environment/reference/` and `tests/` in the anonymous task.

| Circuit | Anonymous task | Annotated task | Reference | Verifier |
| --- | ---: | ---: | ---: | ---: |
| camellia | 28.43 | 28.43 | 3.62 | 17.51 |
| cv32e40p | 28.85 | 28.85 | 5.30 | 14.29 |
| ddr3-axi | 19.35 | 19.35 | 0.85 | 14.36 |
| ethernet | 103.29 | 103.30 | 1.52 | 97.32 |
| fft | 297.09 | 297.09 | 2.22 | 288.94 |
| fpga-foc | 903.85 | 903.85 | 5.02 | 893.15 |
| gzip-compressor | 426.76 | 426.76 | 5.98 | 412.42 |
| ita | 193.53 | 193.53 | 33.40 | 151.95 |
| jpeg-decoder | 268.73 | 268.73 | 5.49 | 252.95 |
| jpegls-encoder | 141.87 | 141.87 | 3.90 | 132.66 |
| nvdla | 96.18 | 96.18 | 5.80 | 84.72 |
| opentpu16 | 324.80 | 324.81 | 9.03 | 307.89 |
| redmule | 78.36 | 78.36 | 3.19 | 37.67 |
| rs-decoder | 273.93 | 273.93 | 0.53 | 269.62 |
| veer-eh1 | 430.66 | 430.68 | 20.02 | 389.23 |
| verigpu | 379.29 | 379.29 | 1.08 | 374.13 |
| vortex | 130.05 | 130.06 | 50.35 | 16.08 |
| wb-dma | 37.12 | 37.12 | 4.69 | 23.83 |

For NVDLA, 109 distinct input files contain 264,156 stimulus rows and occupy 72.55 MiB. The two probe drivers compile separate models for batch replay and interactive experiments.
