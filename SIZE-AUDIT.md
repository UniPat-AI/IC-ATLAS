# Distribution size audit

The 36 task directories contain 644 regular files and 321.21 MiB. The 36 oracle netlists account for 319.10 MiB (99.3%). Instructions and observation guides use 0.69 MiB. Verifier entry points and configuration use 4.5 KiB. Other build inputs, licenses and configuration use 1.41 MiB.

Identical file contents occupy 160.74 MiB when counted once by SHA-256. Git shares identical blobs across both settings. The largest file is the vortex solution netlist at 60.18 MiB. Each of the 18 pairs has an identical netlist in both settings.

The encrypted operator build inputs take 345,005,806 bytes (329.02 MiB). They include the build recipes, hardware sources, hidden traces and scoring inputs for the trusted services. Docker image archives and exported image layers contribute zero bytes to the downloads. The upstream toolchain downloads and locally generated layers occupy additional space on the build host.

## Per circuit

All columns use MiB. The task columns count regular-file content in the corresponding checkout directory. The oracle column gives one copy. The last two columns count private application files and tools after installation, using the December 9 material verified against the locally built images. Each pair shares these components. OS layers, filesystem allocation, shared agent tooling and runtime logs are outside these columns.

| Circuit | Anonymous task | Anotated task | Oracle netlist | Reference data, installed | Verifier data, installed |
| --- | ---: | ---: | ---: | ---: | ---: |
| jpegls-encoder | 1.93 | 1.93 | 1.87 | 123.5 | 511.8 |
| ddr3-axi | 0.75 | 0.76 | 0.71 | 75.6 | 453.7 |
| redmule | 34.12 | 34.12 | 34.06 | 326.2 | 402.1 |
| rs-decoder | 0.40 | 0.40 | 0.36 | 3.7 | 2871.4 |
| nvdla | 2.28 | 2.28 | 2.24 | 490.2 | 668.1 |
| cv32e40p | 5.88 | 5.88 | 5.82 | 74.4 | 418.6 |
| ethernet | 1.07 | 1.08 | 1.01 | 44.3 | 476.7 |
| fft | 2.55 | 2.55 | 2.50 | 49.1 | 884.8 |
| opentpu16 | 4.49 | 4.50 | 4.43 | 606.7 | 747.6 |
| jpeg-decoder | 6.91 | 6.91 | 6.84 | 131.1 | 673.8 |
| gzip-compressor | 4.98 | 4.98 | 4.92 | 351.4 | 791.6 |
| camellia | 3.92 | 3.92 | 3.85 | 334.8 | 414.9 |
| ita | 4.80 | 4.80 | 4.76 | 927.8 | 591.4 |
| wb-dma | 5.22 | 5.22 | 5.17 | 119.0 | 2703.6 |
| verigpu | 0.70 | 0.70 | 0.65 | 94.2 | 790.9 |
| fpga-foc | 2.30 | 2.30 | 2.24 | 1767.6 | 1476.6 |
| veer-eh1 | 18.03 | 18.05 | 17.94 | 455.5 | 768.4 |
| vortex | 60.25 | 60.26 | 60.18 | 1573.1 | 961.4 |

## Trace storage

For nvdla, 109 distinct input files hold 264,156 stimulus rows. They occupy 76,076,928 bytes as text. A zstd level 3 measurement on their concatenated contents produced 2,859,104 bytes. The replay and interactive drivers compile to distinct models of 23,234,682 and 23,231,956 bytes. These sizes describe the installed runtime. The two client settings use the same reference and grading inputs.

## Verification

All 36 client images matched the corresponding observation guide and exposed the probe executable and a writable submission directory under UID 1000. All 70 private component trees matched their original content, paths, ownership, modes and symbolic links after the final builds. The NVDLA anonymous oracle scored 1 and the NVDLA anotated empty submission scored 0 in Harbor. The packaged host build uses the source recipes. This verification reused recorded source-built base stages, including the restricted cryptography build, and exercised the new task layers. A fresh shared-base build encountered an HTTP 503 from the Ubuntu snapshot service during package index retrieval.
