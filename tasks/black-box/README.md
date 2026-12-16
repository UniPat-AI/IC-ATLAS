# Black-box circuit scale

The 36 reconstruction tasks cover 18 reference circuits. Each has an anonymous-pin setting and an annotated-pin setting that use the same hardware. The Reed–Solomon decoder uses 3,691 standard cells, the CV32E40P processor uses 61,043, and the Vortex GPU core uses 619,191.

| Reference core | Function | Standard cells | Flip-flops | I/O bits | Cell area (µm²) |
| --- | --- | ---: | ---: | ---: | ---: |
| [RS Decoder](rs-decoder-anonymous/environment/reference/source/hardware/oracle.v) | Reed–Solomon error correction | 3,691 | 707 | 157 | [6,905](rs-decoder-anonymous/tests/source/baseline/reference-anonymous-native.json) |
| [DDR3 AXI](ddr3-axi-anonymous/environment/reference/source/hardware/submit.v) | AXI-to-DDR3 memory interface | 6,063 | 2,867 | 284 | [17,537](ddr3-axi-anonymous/tests/source/private_power/reference-metrics.json) |
| [VeriGPU](verigpu-anonymous/environment/reference/source/hardware/oracle.v) | GPU compute core | 6,729 | 279 | 392 | [10,501](verigpu-anonymous/tests/source/private/baseline/metrics.json) |
| [Ethernet](ethernet-anonymous/environment/reference/source/model/functional.v) | Ethernet, IPv4, ARP and UDP processing | 10,589 | 1,991 | 1,368 | [22,510](ethernet-anonymous/tests/source/private_power/reference-metrics.json) |
| [JPEG-LS Encoder](jpegls-encoder-anonymous/environment/reference/source/payload/model/functional.v) | JPEG-LS image compression | 19,917 | 1,078 | 148 | [40,150](jpegls-encoder-anonymous/tests/source/private_inputs/reference-metrics.json) |
| [NVDLA](nvdla-anonymous/environment/reference/source/hardware/oracle.v) | Neural-network convolution and post-processing | 21,494 | 4,163 | 321 | [51,905](nvdla-anonymous/tests/source/compute/reference-metrics.json) |
| [FPGA-FOC](fpga-foc-anonymous/environment/reference/source/runtime/oracle.v) | Field-oriented motor control | 21,772 | 1,576 | 13 | [30,969](fpga-foc-anonymous/tests/source/compute/reference-metrics.json) |
| [FFT](fft-anonymous/environment/reference/source/model/dut.v) | Complex fast Fourier transform | 25,604 | 1,648 | 333 | [51,330](fft-anonymous/tests/source/production-baseline/pad-metrics.json) |
| [Camellia](camellia-anonymous/environment/reference/source/hardware/oracle.v) | Block cipher | 44,824 | 5,290 | 519 | [78,677](camellia-anonymous/tests/source/private_power/reference-metrics.json) |
| [WB-DMA](wb-dma-anonymous/environment/reference/source/oracle/model.v) | Wishbone DMA controller | 47,218 | 10,938 | 552 | [94,025](wb-dma-anonymous/tests/source/private_power/reference-netlist-metrics.json) |
| [GZIP Compressor](gzip-compressor-anonymous/environment/reference/source/hardware/reference.v) | Lossless data compression | 52,695 | 9,484 | 689 | [92,648](gzip-compressor-anonymous/tests/source/private_power/reference-metrics.json) |
| [CV32E40P](cv32e40p-anonymous/environment/reference/source/model-source/core.v) | 32-bit RISC-V processor | 61,043 | 6,086 | 379 | [97,093](cv32e40p-anonymous/tests/source/private_power/baseline/metrics.json) |
| [JPEG Decoder](jpeg-decoder-anonymous/environment/reference/source/reference/mapped.v) | JPEG image decoding | 68,568 | 12,296 | 402 | [115,560](jpeg-decoder-anonymous/tests/source/private_power/reference-metrics.json) |
| [OpenTPU16](opentpu16-anonymous/environment/reference/source/hardware/chip_model.v) | Matrix multiplication and activation functions | 78,234 | 19,395 | 3,949 | [206,560](opentpu16-anonymous/tests/source/private_power/reference-metrics.json) |
| [VeeR EH1](veer-eh1-anonymous/environment/reference/source/hardware/oracle.v) | 32-bit RISC-V processor | 174,472 | 30,296 | 3,865 | [349,571](veer-eh1-anonymous/tests/source/private_power/reference-metrics.json) |
| [ITA](ita-anonymous/environment/reference/source/hardware/oracle.v) | Neural-network attention accelerator | 303,830 | 12,320 | 2,002 | [406,827](ita-anonymous/tests/source/compute/reference-metrics.json) |
| [RedMulE](redmule-anonymous/environment/reference/source/rebuild/core.v.xz) | Floating-point matrix accelerator | 341,402 | 31,579 | 1,953 | [504,134](redmule-anonymous/tests/source/netlist_runtime/reference-ppa.current.json) |
| [Vortex](vortex-anonymous/environment/reference/source/hardware/chip_model.v) | Parallel GPU compute core | 619,191 | 116,669 | 4,005 | [1,074,675](vortex-anonymous/tests/source/private_power/reference-metrics.json) |

Circuit names link to the hardware compiled for the reference probe. Standard cells include every reachable leaf instance in the mapped core. Flip-flops are the DFF and scan-DFF instances within that total. I/O bits count the core's inputs, outputs and bidirectional bits once each, including clocks, resets and any signals that connect to external SRAM models. Those memory models sit outside the mapped core.

Cell area sums the Nangate45 Liberty area of those instances before placement and routing. Each area links to its reference measurement and is rounded to the nearest µm². [Nangate45 cell library](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/blob/202c7fccbce32e86db899c54b0a0f0484f869cc3/flow/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib)

The JPEG-LS core illustrates the distinction between flip-flops, latches and external memory. Its 19,917 standard cells include 1,078 flip-flops and 7,280 transparent latches. Its probe wrapper also models two SRAMs, one with 16,384 eight-bit words and one with 366 thirteen-bit words. [JPEG-LS reference model](jpegls-encoder-anonymous/environment/reference/source/payload/model/functional.v)
