# Third-party notices

IC-Atlas includes circuit designs, test fixtures, cell libraries and software from the projects listed below. Follow the copyright notices and terms accompanying each component, including when redistributing a task on its own. For IC-Atlas's original software and publications in this repository, see the [project licensing terms](README.md#license).

## Digital Spec-to-GDS

The table identifies third-party RTL supplied with the 24 digital tasks. Terms apply to the corresponding upstream material and derivatives as specified in each license. A license identified for an RTL component or flow script does not establish a separate grant for an entire routed OpenDB database.

| Tasks | RTL source and applicable terms |
| --- | --- |
| [AES](tasks/spec2gds/digital/aes/solution/reference_src/), [ChaCha](tasks/spec2gds/digital/chacha/solution/reference_src/), [SHA-1](tasks/spec2gds/digital/sha1/solution/reference_src/), [SHA-256](tasks/spec2gds/digital/sha256/solution/reference_src/), [SipHash](tasks/spec2gds/digital/siphash/solution/reference_src/) | Secworks Sweden AB. The source headers carry BSD-2-Clause terms. |
| [PRINCE](tasks/spec2gds/digital/prince/solution/reference_src/), [XTEA](tasks/spec2gds/digital/xtea/solution/reference_src/) | Assured AB. The source headers carry BSD-2-Clause terms. |
| [AXIS Arb Mux](tasks/spec2gds/digital/axis-arb-mux/solution/reference_src/), [CAM](tasks/spec2gds/digital/cam/solution/reference_src/), [CRC](tasks/spec2gds/digital/crc/solution/reference_src/), [DDS](tasks/spec2gds/digital/dds/solution/reference_src/), [I2C](tasks/spec2gds/digital/i2c/solution/reference_src/), [UART](tasks/spec2gds/digital/uart/solution/reference_src/), [Wishbone adapter](tasks/spec2gds/digital/wb-adapter/solution/reference_src/) | Alex Forencich. MIT terms appear in the source headers. |
| [AOOCS](tasks/spec2gds/digital/aoocs/solution/reference_src/ocs_audio_icarus.v) | Aleksander Osman's OCS audio RTL carries BSD-2-Clause terms. |
| [ModExp](tasks/spec2gds/digital/modexp/solution/reference_src/montprod.v) | The modular arithmetic RTL from NORDUnet A/S carries BSD-3-Clause terms. |
| [SERV](tasks/spec2gds/digital/serv/solution/reference_src/) | Olof Kindgren's SERV RTL carries the ISC license. |
| [QSPI XIP](tasks/spec2gds/digital/EF_QSPI_XIP_CTRL/solution/reference_src/EF_QSPI_XIP_CTRL_staged.v), [1.58-bit matrix multiplier](tasks/spec2gds/digital/rejunity-tiny-asic-1-58bit-matrix-mul/solution/reference_src/) | The Efabless QSPI and Rejunity matrix-multiplier RTL identify Apache-2.0. |
| [BLAKE2s](tasks/spec2gds/digital/essenceia-blake2-asic/solution/selected_reference/src/), [Nano CPU](tasks/spec2gds/digital/nano-cpu/solution/reference_src/) | The source projects publish Apache-2.0 licenses. [Essenceia/blake2_asic](https://github.com/Essenceia/blake2_asic/blob/main/LICENSE) and [galaguna/Nano120CPU4TinyTapeout](https://github.com/galaguna/Nano120CPU4TinyTapeout/blob/main/LICENSE). |
| [CV32E40P](tasks/spec2gds/digital/cv32e40p/solution/reference_src/) | The OpenHW Group core uses Solderpad Hardware License 0.51, which also permits use under Apache-2.0 at the licensee's option. [Upstream license](https://github.com/openhwgroup/cv32e40p/blob/master/LICENSE). |
| [JPEG](tasks/spec2gds/digital/jpeg/solution/reference_src/) | Richard Herveille's JPEG source headers permit use and distribution with the original copyright notice and disclaimer. [Terms in the DCT source](tasks/spec2gds/digital/jpeg/solution/reference_src/dct.v). |
| [GCD](tasks/spec2gds/digital/gcd/solution/reference_src/gcd.v) | The ORFS GCD example credits the OpenCelerity project and PyMTL. A separate RTL-specific redistribution license for this design has not been identified. [ORFS design attribution](https://github.com/The-OpenROAD-Project/OpenROAD-flow-scripts/tree/master/flow/designs/src/gcd). |

The digital task packages include BSD-3-Clause terms for OpenROAD Flow Scripts and separate notices for SKY130, Icarus Verilog, Verilator and other dependencies. [ORFS notice](tasks/spec2gds/digital/gcd/solution/third_party/ORFS_NOTICE.md) and [dependency licenses](tasks/spec2gds/digital/gcd/environment/dependencies/LICENSES/).

## Analog Spec-to-GDS

The table identifies the portion of each task attributed to an upstream project. Where a notice covers an interface or test fixture, redistribution of the supplied reference GDS requires a separate basis.

| Task notice | Source and material | Upstream terms |
| --- | --- | --- |
| [Bandgap reference](tasks/spec2gds/analog/bandgap-reference/environment/licenses/NOTICE) | Christoph Weiser's SKY130 bandgap specification and electrical fixtures. [sky130_cw_ip](https://github.com/efabless/sky130_cw_ip) | Apache-2.0 |
| [8-bit current DAC](tasks/spec2gds/analog/current-dac-8bit/environment/licenses/NOTICE) | The reference adapts Anton Maurovic's `array255x` current-source matrix. [Analog VGA CSDAC](https://github.com/algofoogle/ttsky25a-vga-matrix-dac) | Apache-2.0 |
| [GPIO output predriver](tasks/spec2gds/analog/gpio-output-predriver/environment/licenses/NOTICE) | The electrical interface derives from the SkyWater PDK Authors' `sky130_fd_io__gpiov2_octl_dat` block. [sky130_fd_io](https://github.com/fossi-foundation/skywater-pdk-libs-sky130_fd_io) | Apache-2.0 |
| [Low-dropout regulator](tasks/spec2gds/analog/low-dropout-regulator/environment/licenses/NOTICE) | The interface and AC test fixture derive from Mabrains' `ldo_v1` Xschem design. [Editable fixtures](tasks/spec2gds/analog/low-dropout-regulator/tests/perf/tb/) | [LGPL-2.1](tasks/spec2gds/analog/low-dropout-regulator/environment/licenses/LGPL-2.1.txt) for the fixture |
| [High-bandwidth op amp](tasks/spec2gds/analog/opamp-high-gbw/environment/licenses/NOTICE) | Efabless' amplifier interface and Xschem CACE test templates. [sky130_td_ip__opamp_hp](https://github.com/efabless/sky130_td_ip__opamp_hp/tree/da0b2ba50cab37f47bf6d9d2600019691863235a) | Apache-2.0 |
| [Phase-locked loop](tasks/spec2gds/analog/phase-locked-loop/environment/licenses/NOTICE) | The reference adapts Nahwan Faza Assaify's 24 MHz PLL tile floorplan. [MSSF PLL](https://github.com/assaify/ttsky25a-mssf-pll/tree/7d94ed2d8f7d9de6f644a21078c9d9230db53803) | Apache-2.0 |
| [Power-on reset](tasks/spec2gds/analog/power-on-reset/environment/licenses/NOTICE) | Robin Matthew Tsang and Ajacci Ltd. Co.'s POR interface and electrical fixtures. [sky130_ajc_ip__por](https://github.com/efabless/sky130_ajc_ip__por/tree/5f10226e7a46a25ae28aa23b915154b9b32a377e) | [Apache-2.0](tasks/spec2gds/analog/power-on-reset/environment/licenses/Apache-2.0.txt) with [Ajacci's addendum defining “Source” for circuit materials](tasks/spec2gds/analog/power-on-reset/environment/licenses/Ajacci-NOTICE.txt) |
| [12-bit SAR ADC](tasks/spec2gds/analog/sar-adc-12bit/environment/licenses/NOTICE) | ChipFoundry, Efabless and R. Timothy Edwards' SAR ADC interface and electrical test setup. [sky130_ef_ip__adc3v_12bit](https://github.com/chipfoundry/sky130_ef_ip__adc3v_12bit) | Apache-2.0 |
| [2:1 switched-capacitor converter](tasks/spec2gds/analog/switched-cap-2to1-converter/environment/licenses/NOTICE) | The reference adapts JKU Institute for Integrated Circuits and Manuel Moser's `adc_vcm_generator`, including the clock generator, switches and capacitor cell. [SKY130_SAR-ADC1](https://github.com/iic-jku/SKY130_SAR-ADC1) | Apache-2.0 |

## Black-box reconstruction

The anonymous and annotated tasks share the reference design for each circuit. The table identifies the upstream projects cited for the 18 circuits and links to their licensing terms. The licenses cover their respective upstream material. The task directories also contain adaptations, generated netlists, cell models and verification software. [Circuit sources in the companion paper, Table I](https://arxiv.org/html/2611.31082v3#S3.T1)

| Reference design | Upstream source | Upstream terms |
| --- | --- | --- |
| CV32E40P | OpenHW Foundation | [Solderpad Hardware License 0.51](https://github.com/openhwfoundation/cv32e40p/blob/master/LICENSE) |
| VeeR EH1 | CHIPS Alliance | [Apache-2.0](https://github.com/chipsalliance/Cores-VeeR-EH1/blob/main/LICENSE) |
| Vortex | Vortex GPGPU | [Apache-2.0](https://github.com/vortexgpgpu/vortex/blob/master/LICENSE) |
| VeriGPU | Hugh Perkins, VeriGPU | [MIT](https://github.com/hughperkins/VeriGPU/blob/main/LICENSE) |
| NVDLA-derived pipeline | NVIDIA | [NVIDIA Open NVDLA License and Agreement v1.0](https://github.com/nvdla/hw/blob/nvdlav1/LICENSE) |
| RedMulE | PULP Platform | [Solderpad Hardware License 0.51 for hardware](https://github.com/pulp-platform/redmule/blob/devel/LICENSE_HW) |
| OpenTPU16 | UCSB ArchLab, OpenTPU | [BSD-3-Clause](https://github.com/UCSBarchlab/OpenTPU/blob/master/LICENSE.md) |
| ITA | PULP Platform | [Solderpad Hardware License 0.51 for hardware](https://github.com/pulp-platform/ITA/blob/main/LICENSE.hw) and [Apache-2.0 for software](https://github.com/pulp-platform/ITA/blob/main/LICENSE.sw) |
| JPEG decoder | Ultra-Embedded | [Apache-2.0](https://github.com/ultraembedded/core_jpeg/blob/main/LICENSE) |
| JPEG-LS encoder | WangXuan95 | [GPL v3](https://github.com/WangXuan95/FPGA-JPEG-LS-encoder/blob/main/LICENSE) |
| Gzip compressor | WangXuan95 | [GPL v3](https://github.com/WangXuan95/FPGA-Gzip-compressor/blob/main/LICENSE) |
| FFT | Digicro, Pure VHDL FFT | [MIT](https://github.com/digicroo/pure-vhdl-fft/blob/main/LICENSE) |
| Reed-Solomon decoder | OpenCores, reed_solomon_decoder | [GPL v3 or later in the decoder RTL](https://github.com/freecores/reed_solomon_decoder/blob/master/rtl/RS_dec.v) |
| Camellia | Paolo Fulgoni, OpenCores | [GPL v3 or later in the Camellia RTL](https://github.com/freecores/camellia-vhdl/blob/master/looping/camellia.vhd) |
| WB-DMA | Rudolf Usselmann, OpenCores | [Source notice requiring preservation of the copyright statement and disclaimer](https://github.com/freecores/wb_dma/blob/master/rtl/verilog/wb_dma_top.v) |
| DDR3 AXI | Ultra-Embedded | [Apache-2.0 in the controller RTL](https://github.com/ultraembedded/core_ddr3_controller/blob/master/src_v/ddr3_axi.v) |
| Ethernet | Alex Forencich, verilog-ethernet | [MIT](https://github.com/alexforencich/verilog-ethernet/blob/master/COPYING) |
| FPGA-FOC | WangXuan95 | [GPL v3](https://github.com/WangXuan95/FPGA-FOC/blob/main/LICENSE) |

The Apache notice included in the solutions identifies portions from the Ultra-Embedded DDR3 controller. Redistribution of upstream-derived material is governed by its applicable license, including corresponding-source requirements where applicable. [Bundled collection notice](tasks/black-box/ddr3-axi-anonymous/solution/NOTICE)

The Nangate45 cell models have their own license. Its terms include preservation of notices and prohibit benchmarking the library against other libraries or standard-cell sets. [Bundled Nangate Open Cell Library license](tasks/black-box/jpeg-decoder-anonymous/environment/agent-common/nangate/LICENSE)

For the GPL-sourced designs listed above, redistribution of a modified design in netlist form may require its corresponding source, including applicable build scripts. The table identifies the upstream projects. The correspondence between the released netlists, the modified RTL and the build scripts for these designs has not been established here.
