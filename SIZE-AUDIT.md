# Black-box task sizes

The 36 black-box tasks contain 18,292 files totaling 8.13 GiB in a checkout. Counting identical contents once gives 3.87 GiB before Git compression.

The largest file is the 91.16 MiB OpenSTA source archive used by VeriGPU. [Archive](tasks/black-box/verigpu-anonymous/tests/source/private/generic-ad-deps/c5635af68eabff46ea532c117c6cea7f736af99b1d57ad3c0860e411bce6aef0)

Sizes are in MiB. Reference and verifier columns count the contents of `environment/reference/` and `tests/` in the anonymous task.

| Circuit | Anonymous task | Annotated task | Reference | Verifier |
| --- | ---: | ---: | ---: | ---: |
| camellia | 28.56 | 28.56 | 3.62 | 17.64 |
| cv32e40p | 29.11 | 29.11 | 5.30 | 14.56 |
| ddr3-axi | 19.47 | 19.48 | 0.85 | 14.49 |
| ethernet | 103.42 | 103.43 | 1.52 | 97.45 |
| fft | 297.22 | 297.22 | 2.22 | 289.07 |
| fpga-foc | 902.92 | 902.92 | 5.02 | 892.22 |
| gzip-compressor | 426.89 | 426.89 | 5.98 | 412.55 |
| ita | 193.79 | 193.79 | 33.53 | 152.08 |
| jpeg-decoder | 268.86 | 268.86 | 5.49 | 253.08 |
| jpegls-encoder | 142.00 | 142.00 | 3.90 | 132.79 |
| nvdla | 96.43 | 96.43 | 5.93 | 84.85 |
| opentpu16 | 325.09 | 325.10 | 9.16 | 308.05 |
| redmule | 78.49 | 78.49 | 3.19 | 37.80 |
| rs-decoder | 274.06 | 274.06 | 0.53 | 269.75 |
| veer-eh1 | 430.79 | 430.81 | 20.02 | 389.35 |
| verigpu | 380.40 | 380.40 | 1.08 | 375.24 |
| vortex | 130.31 | 130.32 | 50.48 | 16.20 |
| wb-dma | 37.25 | 37.25 | 4.69 | 23.95 |

For NVDLA, 109 distinct input files contain 264,156 stimulus rows and occupy 72.55 MiB. The two probe drivers compile separate models for batch replay and interactive experiments.
