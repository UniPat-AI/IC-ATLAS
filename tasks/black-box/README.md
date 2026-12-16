# Black-box reference designs

Each of the 18 circuits appears in two reconstruction tasks, one with anonymous pins and one with annotated pins. The cores range from a 3,691-cell Reed–Solomon decoder to a 619,191-cell Vortex GPU.

| Reference core | Function | Standard cells | Flip-flops | I/O bits | Cell area (µm²) |
| --- | --- | ---: | ---: | ---: | ---: |
| [RS Decoder](rs-decoder-anonymous/) | Reed–Solomon error correction | 3,691 | 707 | 157 | 6,905 |
| [DDR3 AXI](ddr3-axi-anonymous/) | AXI-to-DDR3 memory interface | 6,063 | 2,867 | 284 | 17,537 |
| [VeriGPU](verigpu-anonymous/) | GPU compute core | 6,729 | 279 | 392 | 10,501 |
| [Ethernet](ethernet-anonymous/) | Ethernet, IPv4, ARP and UDP processing | 10,589 | 1,991 | 1,368 | 22,510 |
| [JPEG-LS Encoder](jpegls-encoder-anonymous/) | JPEG-LS image compression | 19,917 | 1,078 | 148 | 40,150 |
| [NVDLA](nvdla-anonymous/) | Neural-network convolution and post-processing | 21,494 | 4,163 | 321 | 51,905 |
| [FPGA-FOC](fpga-foc-anonymous/) | Field-oriented motor control | 21,772 | 1,576 | 13 | 30,969 |
| [FFT](fft-anonymous/) | Complex fast Fourier transform | 25,604 | 1,648 | 333 | 51,330 |
| [Camellia](camellia-anonymous/) | Block cipher | 44,824 | 5,290 | 519 | 78,677 |
| [WB-DMA](wb-dma-anonymous/) | Wishbone DMA controller | 47,218 | 10,938 | 552 | 94,025 |
| [GZIP Compressor](gzip-compressor-anonymous/) | Lossless data compression | 52,695 | 9,484 | 689 | 92,648 |
| [CV32E40P](cv32e40p-anonymous/) | 32-bit RISC-V processor | 61,043 | 6,086 | 379 | 97,093 |
| [JPEG Decoder](jpeg-decoder-anonymous/) | JPEG image decoding | 68,568 | 12,296 | 402 | 115,560 |
| [OpenTPU16](opentpu16-anonymous/) | Matrix multiplication and activation functions | 78,234 | 19,395 | 3,949 | 206,560 |
| [VeeR EH1](veer-eh1-anonymous/) | 32-bit RISC-V processor | 174,472 | 30,296 | 3,865 | 349,571 |
| [ITA](ita-anonymous/) | Neural-network attention accelerator | 303,830 | 12,320 | 2,002 | 406,827 |
| [RedMulE](redmule-anonymous/) | Floating-point matrix accelerator | 341,402 | 31,579 | 1,953 | 504,134 |
| [Vortex](vortex-anonymous/) | Parallel GPU compute core | 619,191 | 116,669 | 4,005 | 1,074,675 |

Cell area is the sum of the core’s Nangate45 standard-cell areas. I/O width includes clocks, resets and SRAM interfaces. Flip-flops include scan flip-flops.

The JPEG-LS encoder has 7,280 transparent latches in addition to its 1,078 flip-flops. Two external SRAMs hold 16,384 eight-bit words and 366 thirteen-bit words.
