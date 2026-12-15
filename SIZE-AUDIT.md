# Black-box task sizes

The 36 black-box tasks contain 18,672 files totaling 8.31 GiB in a checkout. Counting identical contents once gives 3.95 GiB before Git compression.

The largest file is the 91.16 MiB OpenSTA source archive used by VeriGPU. [Archive](tasks/black-box/verigpu-anonymous/tests/source/private/generic-ad-deps/c5635af68eabff46ea532c117c6cea7f736af99b1d57ad3c0860e411bce6aef0)

Sizes are in MiB. Reference and verifier columns count the contents of `environment/reference/` and `tests/` in the anonymous task.

| Circuit | Anonymous task | Annotated task | Reference | Verifier |
| --- | ---: | ---: | ---: | ---: |
| camellia | 30.39 | 30.39 | 3.63 | 19.46 |
| cv32e40p | 29.41 | 29.41 | 5.30 | 14.85 |
| ddr3-axi | 19.52 | 19.53 | 0.86 | 14.53 |
| ethernet | 103.75 | 103.75 | 1.53 | 97.77 |
| fft | 303.13 | 303.14 | 2.23 | 294.98 |
| fpga-foc | 913.43 | 913.43 | 5.03 | 902.72 |
| gzip-compressor | 427.20 | 427.20 | 5.99 | 412.86 |
| ita | 193.83 | 193.83 | 33.55 | 152.10 |
| jpeg-decoder | 310.39 | 310.39 | 5.50 | 294.60 |
| jpegls-encoder | 142.22 | 142.22 | 3.91 | 132.99 |
| nvdla | 106.82 | 106.82 | 5.95 | 95.21 |
| opentpu16 | 325.45 | 325.46 | 9.18 | 308.40 |
| redmule | 78.92 | 78.92 | 3.20 | 38.22 |
| rs-decoder | 278.05 | 278.05 | 0.54 | 273.73 |
| veer-eh1 | 431.10 | 431.12 | 20.03 | 389.66 |
| verigpu | 382.76 | 382.76 | 1.08 | 377.59 |
| vortex | 130.63 | 130.64 | 50.50 | 16.51 |
| wb-dma | 47.86 | 47.86 | 4.70 | 34.56 |

For NVDLA, 109 distinct input files contain 264,156 stimulus rows and occupy 72.55 MiB. The two probe drivers compile separate models for batch replay and interactive experiments.
