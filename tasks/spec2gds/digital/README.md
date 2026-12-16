# Digital Spec-to-GDS reference designs

The 24 SKY130 HD reference designs range from a 110-cell AXI Stream arbiter and multiplexer to a 14,720-cell JPEG encoder.

| Task | Top module | Standard cells | Die area (µm²) |
| --- | --- | ---: | ---: |
| [jpeg](jpeg/) | `jpeg_encoder` | 14,720 | 425,919.39 |
| [chacha](chacha/) | `chacha` | 13,338 | 261,023.92 |
| [cv32e40p](cv32e40p/) | `cv32e40p_top` | 12,659 | 177,628.53 |
| [aes](aes/) | `aes` | 10,376 | 166,921.27 |
| [modexp](modexp/) | `montprod` | 7,725 | 107,115.47 |
| [essenceia-blake2-asic](essenceia-blake2-asic/) | `tt_um_essen` | 7,669 | 144,005.07 |
| [sha256](sha256/) | `sha256` | 6,147 | 105,449.57 |
| [cam](cam/) | `cam` | 5,136 | 94,590.72 |
| [prince](prince/) | `prince` | 4,577 | 51,751.70 |
| [sha1](sha1/) | `sha1` | 4,395 | 98,109.90 |
| [siphash](siphash/) | `siphash` | 3,977 | 77,771.27 |
| [nano-cpu](nano-cpu/) | `Nano_cpu` | 3,904 | 51,984.00 |
| [i2c](i2c/) | `i2c_master_axil` | 2,988 | 43,754.18 |
| [rejunity-tiny-asic-1-58bit-matrix-mul](rejunity-tiny-asic-1-58bit-matrix-mul/) | `tt_um_rejunity_1_58bit` | 2,706 | 46,246.50 |
| [xtea](xtea/) | `xtea` | 2,342 | 19,524.35 |
| [aoocs](aoocs/) | `ocs_audio` | 2,004 | 46,027.41 |
| [serv](serv/) | `serv_synth_wrapper` | 1,707 | 24,711.84 |
| [dds](dds/) | `sine_dds` | 1,533 | 17,491.39 |
| [gcd](gcd/) | `gcd` | 376 | 3,683.53 |
| [EF_QSPI_XIP_CTRL](EF_QSPI_XIP_CTRL/) | `EF_QSPI_XIP_CTRL` | 305 | 6,020.21 |
| [wb-adapter](wb-adapter/) | `wb_adapter` | 242 | 6,062.18 |
| [uart](uart/) | `uart` | 231 | 2,499.90 |
| [crc](crc/) | `lfsr_crc` | 135 | 1,488.93 |
| [axis-arb-mux](axis-arb-mux/) | `axis_arb_mux` | 110 | 1,681.00 |

The standard-cell count includes placed logic, buffers, clock gates and tie cells.
