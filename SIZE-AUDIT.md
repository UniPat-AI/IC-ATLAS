# Black-box task sizes

The 36 black-box tasks contain 18,300 files totaling 8.14 GiB in a checkout. Counting identical contents once gives 3.87 GiB before Git compression.

The largest file is the 91.16 MiB OpenSTA source archive used by VeriGPU. [Archive](tasks/black-box/verigpu-anonymous/tests/source/private/generic-ad-deps/c5635af68eabff46ea532c117c6cea7f736af99b1d57ad3c0860e411bce6aef0)

Sizes are in MiB. Reference and verifier columns count the contents of `environment/reference/` and `tests/` in the anonymous task.

| Circuit | Anonymous task | Annotated task | Reference | Verifier |
| --- | ---: | ---: | ---: | ---: |
| camellia | 28.61 | 28.61 | 3.62 | 17.69 |
| cv32e40p | 29.12 | 29.12 | 5.30 | 14.56 |
| ddr3-axi | 19.48 | 19.48 | 0.85 | 14.49 |
| ethernet | 103.51 | 103.52 | 1.52 | 97.54 |
| fft | 297.23 | 297.23 | 2.22 | 289.07 |
| fpga-foc | 904.69 | 904.70 | 5.02 | 894.00 |
| gzip-compressor | 426.93 | 426.93 | 5.98 | 412.59 |
| ita | 193.80 | 193.80 | 33.53 | 152.09 |
| jpeg-decoder | 268.87 | 268.87 | 5.49 | 253.08 |
| jpegls-encoder | 142.01 | 142.01 | 3.90 | 132.79 |
| nvdla | 97.15 | 97.15 | 5.93 | 85.56 |
| opentpu16 | 325.15 | 325.16 | 9.16 | 308.12 |
| redmule | 78.49 | 78.49 | 3.19 | 37.80 |
| rs-decoder | 274.11 | 274.11 | 0.53 | 269.80 |
| veer-eh1 | 430.80 | 430.82 | 20.02 | 389.36 |
| verigpu | 380.95 | 380.95 | 1.08 | 375.79 |
| vortex | 130.32 | 130.32 | 50.48 | 16.21 |
| wb-dma | 37.25 | 37.25 | 4.69 | 23.96 |

For NVDLA, 109 distinct input files contain 264,156 stimulus rows and occupy 72.55 MiB. The two probe drivers compile separate models for batch replay and interactive experiments.
