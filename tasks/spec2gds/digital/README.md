# Digital Spec-to-GDS reference designs

The 24 routed SKY130 HD reference designs range from a 110-cell AXI Stream arbiter and multiplexer to a 14,720-cell JPEG encoder. Each row describes the implementation in that task's `solution/selected_reference/out/6_final.odb`. [JPEG reference database](jpeg/solution/selected_reference/out/6_final.odb)

| Task | Routed top module | Standard cells | Flip-flops and latches | Die area (µm²) |
| --- | --- | ---: | ---: | ---: |
| [jpeg](jpeg/) | `jpeg_encoder` | 14,720 | 2,192 | 425,919.39 |
| [chacha](chacha/) | `chacha` | 13,338 | 2,255 | 261,023.92 |
| [cv32e40p](cv32e40p/) | `cv32e40p_top` | 12,659 | 1,539 | 177,628.53 |
| [aes](aes/) | `aes` | 10,376 | 1,121 | 166,921.27 |
| [modexp](modexp/) | `montprod` | 7,725 | 833 | 107,115.47 |
| [essenceia-blake2-asic](essenceia-blake2-asic/) | `tt_um_essen` | 7,669 | 1,657 | 144,005.07 |
| [sha256](sha256/) | `sha256` | 6,147 | 1,582 | 105,449.57 |
| [cam](cam/) | `cam` | 5,136 | 2,113 | 94,590.72 |
| [prince](prince/) | `prince` | 4,577 | 262 | 51,751.70 |
| [sha1](sha1/) | `sha1` | 4,395 | 1,469 | 98,109.90 |
| [siphash](siphash/) | `siphash` | 3,977 | 604 | 77,771.27 |
| [nano-cpu](nano-cpu/) | `Nano_cpu` | 3,904 | 323 | 51,984.00 |
| [i2c](i2c/) | `i2c_master_axil` | 2,988 | 1,091 | 43,754.18 |
| [rejunity-tiny-asic-1-58bit-matrix-mul](rejunity-tiny-asic-1-58bit-matrix-mul/) | `tt_um_rejunity_1_58bit` | 2,706 | 832 | 46,246.50 |
| [xtea](xtea/) | `xtea` | 2,342 | 335 | 19,524.35 |
| [aoocs](aoocs/) | `ocs_audio` | 2,004 | 725 | 46,027.41 |
| [serv](serv/) | `serv_synth_wrapper` | 1,707 | 148 | 24,711.84 |
| [dds](dds/) | `sine_dds` | 1,533 | 265 | 17,491.39 |
| [gcd](gcd/) | `gcd` | 376 | 37 | 3,683.53 |
| [EF_QSPI_XIP_CTRL](EF_QSPI_XIP_CTRL/) | `EF_QSPI_XIP_CTRL` | 305 | 153 | 6,020.21 |
| [wb-adapter](wb-adapter/) | `wb_adapter` | 242 | 108 | 6,062.18 |
| [uart](uart/) | `uart` | 231 | 58 | 2,499.90 |
| [crc](crc/) | `lfsr_crc` | 135 | 32 | 1,488.93 |
| [axis-arb-mux](axis-arb-mux/) | `axis_arb_mux` | 110 | 16 | 1,681.00 |

Standard cells count placed instances with OpenDB master type `CORE`, including buffers, clock gates and tie cells. This excludes filler cells, well taps and antenna diodes. The flip-flop and latch count is the subset whose SKY130 HD Liberty definition contains an `ff` or `latch` group. Die area is the width times the height of the OpenDB block's `getDieArea` rectangle after conversion to micrometres.
