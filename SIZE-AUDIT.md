# Harbor task sizes

The 36 standalone tasks contain 18,852 files totaling 8.28 GiB in a checkout. Identical contents counted once occupy 3.93 GiB before Git compression. The two settings for each circuit share byte-identical reference sources, verifier files and oracle solutions. Image layers are built on the execution host.

The largest individual file uses 91.16 MiB at `black-box-verigpu-anonymous/tests/source/private/generic-ad-deps/c5635af68eabff46ea532c117c6cea7f736af99b1d57ad3c0860e411bce6aef0`. It contains the OpenSTA source archive used by the VeriGPU grading build.

The table gives regular-file sizes in MiB. Reference and verifier columns give their build inputs for one setting. A single task directory includes both.

| Circuit | Anonymous task | Anotated task | Reference | Verifier |
| --- | ---: | ---: | ---: | ---: |
| camellia | 30.80 | 30.80 | 3.63 | 19.87 |
| cv32e40p | 29.93 | 29.93 | 5.31 | 15.36 |
| ddr3-axi | 19.93 | 19.93 | 0.86 | 14.93 |
| ethernet | 104.09 | 104.09 | 1.53 | 98.10 |
| fft | 303.51 | 303.52 | 2.23 | 295.35 |
| fpga-foc | 903.42 | 903.42 | 5.04 | 892.70 |
| gzip-compressor | 427.61 | 427.61 | 5.99 | 413.25 |
| ita | 194.34 | 194.34 | 33.66 | 152.50 |
| jpeg-decoder | 310.79 | 310.79 | 5.50 | 294.99 |
| jpegls-encoder | 142.64 | 142.64 | 3.91 | 133.41 |
| nvdla | 96.94 | 96.94 | 6.06 | 85.22 |
| opentpu16 | 326.01 | 326.02 | 9.29 | 308.85 |
| redmule | 79.27 | 79.27 | 3.20 | 38.56 |
| rs-decoder | 278.46 | 278.46 | 0.54 | 274.13 |
| veer-eh1 | 431.51 | 431.53 | 20.03 | 390.06 |
| verigpu | 383.27 | 383.27 | 1.09 | 378.10 |
| vortex | 131.15 | 131.16 | 50.61 | 16.91 |
| wb-dma | 48.20 | 48.21 | 4.70 | 34.89 |

For NVDLA, 109 distinct input files contain 264,156 stimulus rows and occupy 72.55 MiB. The two probe drivers compile separate models for batch replay and interactive experiments.
