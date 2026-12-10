#!/usr/bin/env python3
"""Encode and decode complete packed port rows."""
import argparse
import json
from pathlib import Path
import re
import sys

INTERFACE = {
 "format": "chip-whole-pin-interface-v1",
 "top": "dut",
 "parameters": {},
 "input_bits": 431,
 "output_bits": 3434,
 "ports": [
  {
   "name": "clk0",
   "direction": "input",
   "width": 1,
   "row_offset": 0
  },
  {
   "name": "clk1",
   "direction": "input",
   "width": 1,
   "row_offset": 1
  },
  {
   "name": "rst0",
   "direction": "input",
   "width": 1,
   "row_offset": 2
  },
  {
   "name": "rst1",
   "direction": "input",
   "width": 1,
   "row_offset": 3
  },
  {
   "name": "rst2",
   "direction": "input",
   "width": 1,
   "row_offset": 4
  },
  {
   "name": "input0",
   "direction": "input",
   "width": 1,
   "row_offset": 5
  },
  {
   "name": "input1",
   "direction": "input",
   "width": 64,
   "row_offset": 6
  },
  {
   "name": "input2",
   "direction": "input",
   "width": 4,
   "row_offset": 70
  },
  {
   "name": "input3",
   "direction": "input",
   "width": 1,
   "row_offset": 74
  },
  {
   "name": "input4",
   "direction": "input",
   "width": 1,
   "row_offset": 75
  },
  {
   "name": "input5",
   "direction": "input",
   "width": 32,
   "row_offset": 76
  },
  {
   "name": "input6",
   "direction": "input",
   "width": 1,
   "row_offset": 108
  },
  {
   "name": "input7",
   "direction": "input",
   "width": 1,
   "row_offset": 109
  },
  {
   "name": "input8",
   "direction": "input",
   "width": 1,
   "row_offset": 110
  },
  {
   "name": "input9",
   "direction": "input",
   "width": 1,
   "row_offset": 111
  },
  {
   "name": "input10",
   "direction": "input",
   "width": 64,
   "row_offset": 112
  },
  {
   "name": "input11",
   "direction": "input",
   "width": 1,
   "row_offset": 176
  },
  {
   "name": "input12",
   "direction": "input",
   "width": 1,
   "row_offset": 177
  },
  {
   "name": "input13",
   "direction": "input",
   "width": 64,
   "row_offset": 178
  },
  {
   "name": "input14",
   "direction": "input",
   "width": 1,
   "row_offset": 242
  },
  {
   "name": "input15",
   "direction": "input",
   "width": 1,
   "row_offset": 243
  },
  {
   "name": "input16",
   "direction": "input",
   "width": 1,
   "row_offset": 244
  },
  {
   "name": "input17",
   "direction": "input",
   "width": 1,
   "row_offset": 245
  },
  {
   "name": "input18",
   "direction": "input",
   "width": 1,
   "row_offset": 246
  },
  {
   "name": "input19",
   "direction": "input",
   "width": 1,
   "row_offset": 247
  },
  {
   "name": "input20",
   "direction": "input",
   "width": 1,
   "row_offset": 248
  },
  {
   "name": "input21",
   "direction": "input",
   "width": 31,
   "row_offset": 249
  },
  {
   "name": "input22",
   "direction": "input",
   "width": 3,
   "row_offset": 280
  },
  {
   "name": "input23",
   "direction": "input",
   "width": 8,
   "row_offset": 283
  },
  {
   "name": "input24",
   "direction": "input",
   "width": 1,
   "row_offset": 291
  },
  {
   "name": "input25",
   "direction": "input",
   "width": 1,
   "row_offset": 292
  },
  {
   "name": "input26",
   "direction": "input",
   "width": 1,
   "row_offset": 293
  },
  {
   "name": "input27",
   "direction": "input",
   "width": 1,
   "row_offset": 294
  },
  {
   "name": "input28",
   "direction": "input",
   "width": 31,
   "row_offset": 295
  },
  {
   "name": "input29",
   "direction": "input",
   "width": 31,
   "row_offset": 326
  },
  {
   "name": "input30",
   "direction": "input",
   "width": 64,
   "row_offset": 357
  },
  {
   "name": "input31",
   "direction": "input",
   "width": 1,
   "row_offset": 421
  },
  {
   "name": "input32",
   "direction": "input",
   "width": 1,
   "row_offset": 422
  },
  {
   "name": "input33",
   "direction": "input",
   "width": 2,
   "row_offset": 423
  },
  {
   "name": "input34",
   "direction": "input",
   "width": 1,
   "row_offset": 425
  },
  {
   "name": "input35",
   "direction": "input",
   "width": 3,
   "row_offset": 426
  },
  {
   "name": "input36",
   "direction": "input",
   "width": 1,
   "row_offset": 429
  },
  {
   "name": "input37",
   "direction": "input",
   "width": 1,
   "row_offset": 430
  },
  {
   "name": "output0",
   "direction": "output",
   "width": 1,
   "row_offset": 0
  },
  {
   "name": "output1",
   "direction": "output",
   "width": 1,
   "row_offset": 1
  },
  {
   "name": "output2",
   "direction": "output",
   "width": 1,
   "row_offset": 2
  },
  {
   "name": "output3",
   "direction": "output",
   "width": 5,
   "row_offset": 3
  },
  {
   "name": "output4",
   "direction": "output",
   "width": 1,
   "row_offset": 8
  },
  {
   "name": "output5",
   "direction": "output",
   "width": 2,
   "row_offset": 9
  },
  {
   "name": "output6",
   "direction": "output",
   "width": 32,
   "row_offset": 11
  },
  {
   "name": "output7",
   "direction": "output",
   "width": 64,
   "row_offset": 43
  },
  {
   "name": "output8",
   "direction": "output",
   "width": 1,
   "row_offset": 107
  },
  {
   "name": "output9",
   "direction": "output",
   "width": 3,
   "row_offset": 108
  },
  {
   "name": "output10",
   "direction": "output",
   "width": 1,
   "row_offset": 111
  },
  {
   "name": "output11",
   "direction": "output",
   "width": 2,
   "row_offset": 112
  },
  {
   "name": "output12",
   "direction": "output",
   "width": 4,
   "row_offset": 114
  },
  {
   "name": "output13",
   "direction": "output",
   "width": 1,
   "row_offset": 118
  },
  {
   "name": "output14",
   "direction": "output",
   "width": 32,
   "row_offset": 119
  },
  {
   "name": "output15",
   "direction": "output",
   "width": 2,
   "row_offset": 151
  },
  {
   "name": "output16",
   "direction": "output",
   "width": 3,
   "row_offset": 153
  },
  {
   "name": "output17",
   "direction": "output",
   "width": 4,
   "row_offset": 156
  },
  {
   "name": "output18",
   "direction": "output",
   "width": 2,
   "row_offset": 160
  },
  {
   "name": "output19",
   "direction": "output",
   "width": 3,
   "row_offset": 162
  },
  {
   "name": "output20",
   "direction": "output",
   "width": 64,
   "row_offset": 165
  },
  {
   "name": "output21",
   "direction": "output",
   "width": 1,
   "row_offset": 229
  },
  {
   "name": "output22",
   "direction": "output",
   "width": 64,
   "row_offset": 230
  },
  {
   "name": "output23",
   "direction": "output",
   "width": 1,
   "row_offset": 294
  },
  {
   "name": "output24",
   "direction": "output",
   "width": 64,
   "row_offset": 295
  },
  {
   "name": "output25",
   "direction": "output",
   "width": 1,
   "row_offset": 359
  },
  {
   "name": "output26",
   "direction": "output",
   "width": 1,
   "row_offset": 360
  },
  {
   "name": "output27",
   "direction": "output",
   "width": 64,
   "row_offset": 361
  },
  {
   "name": "output28",
   "direction": "output",
   "width": 4,
   "row_offset": 425
  },
  {
   "name": "output29",
   "direction": "output",
   "width": 3,
   "row_offset": 429
  },
  {
   "name": "output30",
   "direction": "output",
   "width": 2,
   "row_offset": 432
  },
  {
   "name": "output31",
   "direction": "output",
   "width": 2,
   "row_offset": 434
  },
  {
   "name": "output32",
   "direction": "output",
   "width": 3,
   "row_offset": 436
  },
  {
   "name": "output33",
   "direction": "output",
   "width": 3,
   "row_offset": 439
  },
  {
   "name": "output34",
   "direction": "output",
   "width": 3,
   "row_offset": 442
  },
  {
   "name": "output35",
   "direction": "output",
   "width": 1,
   "row_offset": 445
  },
  {
   "name": "output36",
   "direction": "output",
   "width": 1,
   "row_offset": 446
  },
  {
   "name": "output37",
   "direction": "output",
   "width": 2,
   "row_offset": 447
  },
  {
   "name": "output38",
   "direction": "output",
   "width": 3,
   "row_offset": 449
  },
  {
   "name": "output39",
   "direction": "output",
   "width": 1,
   "row_offset": 452
  },
  {
   "name": "output40",
   "direction": "output",
   "width": 1,
   "row_offset": 453
  },
  {
   "name": "output41",
   "direction": "output",
   "width": 32,
   "row_offset": 454
  },
  {
   "name": "output42",
   "direction": "output",
   "width": 3,
   "row_offset": 486
  },
  {
   "name": "output43",
   "direction": "output",
   "width": 32,
   "row_offset": 489
  },
  {
   "name": "output44",
   "direction": "output",
   "width": 1,
   "row_offset": 521
  },
  {
   "name": "sram0_we",
   "direction": "output",
   "width": 1,
   "row_offset": 522
  },
  {
   "name": "sram0_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 523
  },
  {
   "name": "sram0_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 537
  },
  {
   "name": "sram1_we",
   "direction": "output",
   "width": 1,
   "row_offset": 576
  },
  {
   "name": "sram1_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 577
  },
  {
   "name": "sram1_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 591
  },
  {
   "name": "sram2_we",
   "direction": "output",
   "width": 1,
   "row_offset": 630
  },
  {
   "name": "sram2_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 631
  },
  {
   "name": "sram2_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 645
  },
  {
   "name": "sram3_we",
   "direction": "output",
   "width": 1,
   "row_offset": 684
  },
  {
   "name": "sram3_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 685
  },
  {
   "name": "sram3_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 699
  },
  {
   "name": "sram4_we",
   "direction": "output",
   "width": 1,
   "row_offset": 738
  },
  {
   "name": "sram4_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 739
  },
  {
   "name": "sram4_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 753
  },
  {
   "name": "sram5_we",
   "direction": "output",
   "width": 1,
   "row_offset": 792
  },
  {
   "name": "sram5_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 793
  },
  {
   "name": "sram5_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 807
  },
  {
   "name": "sram6_we",
   "direction": "output",
   "width": 1,
   "row_offset": 846
  },
  {
   "name": "sram6_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 847
  },
  {
   "name": "sram6_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 861
  },
  {
   "name": "sram7_we",
   "direction": "output",
   "width": 1,
   "row_offset": 900
  },
  {
   "name": "sram7_addr",
   "direction": "output",
   "width": 14,
   "row_offset": 901
  },
  {
   "name": "sram7_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 915
  },
  {
   "name": "sram8_we",
   "direction": "output",
   "width": 1,
   "row_offset": 954
  },
  {
   "name": "sram8_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 955
  },
  {
   "name": "sram8_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 966
  },
  {
   "name": "sram9_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1005
  },
  {
   "name": "sram9_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1006
  },
  {
   "name": "sram9_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1017
  },
  {
   "name": "sram10_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1056
  },
  {
   "name": "sram10_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1057
  },
  {
   "name": "sram10_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1068
  },
  {
   "name": "sram11_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1107
  },
  {
   "name": "sram11_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1108
  },
  {
   "name": "sram11_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1119
  },
  {
   "name": "sram12_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1158
  },
  {
   "name": "sram12_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1159
  },
  {
   "name": "sram12_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1170
  },
  {
   "name": "sram13_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1209
  },
  {
   "name": "sram13_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1210
  },
  {
   "name": "sram13_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1221
  },
  {
   "name": "sram14_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1260
  },
  {
   "name": "sram14_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1261
  },
  {
   "name": "sram14_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1272
  },
  {
   "name": "sram15_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1311
  },
  {
   "name": "sram15_addr",
   "direction": "output",
   "width": 11,
   "row_offset": 1312
  },
  {
   "name": "sram15_wdata",
   "direction": "output",
   "width": 39,
   "row_offset": 1323
  },
  {
   "name": "sram16_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1362
  },
  {
   "name": "sram16_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1363
  },
  {
   "name": "sram16_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1372
  },
  {
   "name": "sram17_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1406
  },
  {
   "name": "sram17_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1407
  },
  {
   "name": "sram17_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1416
  },
  {
   "name": "sram18_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1450
  },
  {
   "name": "sram18_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1451
  },
  {
   "name": "sram18_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1460
  },
  {
   "name": "sram19_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1494
  },
  {
   "name": "sram19_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1495
  },
  {
   "name": "sram19_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1504
  },
  {
   "name": "sram20_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1538
  },
  {
   "name": "sram20_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1539
  },
  {
   "name": "sram20_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1548
  },
  {
   "name": "sram21_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1582
  },
  {
   "name": "sram21_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1583
  },
  {
   "name": "sram21_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1592
  },
  {
   "name": "sram22_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1626
  },
  {
   "name": "sram22_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1627
  },
  {
   "name": "sram22_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1636
  },
  {
   "name": "sram23_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1670
  },
  {
   "name": "sram23_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1671
  },
  {
   "name": "sram23_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1680
  },
  {
   "name": "sram24_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1714
  },
  {
   "name": "sram24_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1715
  },
  {
   "name": "sram24_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1724
  },
  {
   "name": "sram25_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1758
  },
  {
   "name": "sram25_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1759
  },
  {
   "name": "sram25_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1768
  },
  {
   "name": "sram26_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1802
  },
  {
   "name": "sram26_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1803
  },
  {
   "name": "sram26_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1812
  },
  {
   "name": "sram27_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1846
  },
  {
   "name": "sram27_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1847
  },
  {
   "name": "sram27_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1856
  },
  {
   "name": "sram28_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1890
  },
  {
   "name": "sram28_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1891
  },
  {
   "name": "sram28_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1900
  },
  {
   "name": "sram29_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1934
  },
  {
   "name": "sram29_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1935
  },
  {
   "name": "sram29_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1944
  },
  {
   "name": "sram30_we",
   "direction": "output",
   "width": 1,
   "row_offset": 1978
  },
  {
   "name": "sram30_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 1979
  },
  {
   "name": "sram30_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 1988
  },
  {
   "name": "sram31_we",
   "direction": "output",
   "width": 1,
   "row_offset": 2022
  },
  {
   "name": "sram31_addr",
   "direction": "output",
   "width": 9,
   "row_offset": 2023
  },
  {
   "name": "sram31_wdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2032
  },
  {
   "name": "sram32_we",
   "direction": "output",
   "width": 1,
   "row_offset": 2066
  },
  {
   "name": "sram32_addr",
   "direction": "output",
   "width": 7,
   "row_offset": 2067
  },
  {
   "name": "sram32_wdata",
   "direction": "output",
   "width": 21,
   "row_offset": 2074
  },
  {
   "name": "sram33_we",
   "direction": "output",
   "width": 1,
   "row_offset": 2095
  },
  {
   "name": "sram33_addr",
   "direction": "output",
   "width": 7,
   "row_offset": 2096
  },
  {
   "name": "sram33_wdata",
   "direction": "output",
   "width": 21,
   "row_offset": 2103
  },
  {
   "name": "sram34_we",
   "direction": "output",
   "width": 1,
   "row_offset": 2124
  },
  {
   "name": "sram34_addr",
   "direction": "output",
   "width": 7,
   "row_offset": 2125
  },
  {
   "name": "sram34_wdata",
   "direction": "output",
   "width": 21,
   "row_offset": 2132
  },
  {
   "name": "sram35_we",
   "direction": "output",
   "width": 1,
   "row_offset": 2153
  },
  {
   "name": "sram35_addr",
   "direction": "output",
   "width": 7,
   "row_offset": 2154
  },
  {
   "name": "sram35_wdata",
   "direction": "output",
   "width": 21,
   "row_offset": 2161
  },
  {
   "name": "sram0_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2182
  },
  {
   "name": "sram1_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2221
  },
  {
   "name": "sram2_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2260
  },
  {
   "name": "sram3_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2299
  },
  {
   "name": "sram4_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2338
  },
  {
   "name": "sram5_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2377
  },
  {
   "name": "sram6_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2416
  },
  {
   "name": "sram7_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2455
  },
  {
   "name": "sram8_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2494
  },
  {
   "name": "sram9_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2533
  },
  {
   "name": "sram10_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2572
  },
  {
   "name": "sram11_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2611
  },
  {
   "name": "sram12_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2650
  },
  {
   "name": "sram13_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2689
  },
  {
   "name": "sram14_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2728
  },
  {
   "name": "sram15_rdata",
   "direction": "output",
   "width": 39,
   "row_offset": 2767
  },
  {
   "name": "sram16_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2806
  },
  {
   "name": "sram17_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2840
  },
  {
   "name": "sram18_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2874
  },
  {
   "name": "sram19_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2908
  },
  {
   "name": "sram20_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2942
  },
  {
   "name": "sram21_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 2976
  },
  {
   "name": "sram22_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3010
  },
  {
   "name": "sram23_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3044
  },
  {
   "name": "sram24_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3078
  },
  {
   "name": "sram25_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3112
  },
  {
   "name": "sram26_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3146
  },
  {
   "name": "sram27_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3180
  },
  {
   "name": "sram28_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3214
  },
  {
   "name": "sram29_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3248
  },
  {
   "name": "sram30_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3282
  },
  {
   "name": "sram31_rdata",
   "direction": "output",
   "width": 34,
   "row_offset": 3316
  },
  {
   "name": "sram32_rdata",
   "direction": "output",
   "width": 21,
   "row_offset": 3350
  },
  {
   "name": "sram33_rdata",
   "direction": "output",
   "width": 21,
   "row_offset": 3371
  },
  {
   "name": "sram34_rdata",
   "direction": "output",
   "width": 21,
   "row_offset": 3392
  },
  {
   "name": "sram35_rdata",
   "direction": "output",
   "width": 21,
   "row_offset": 3413
  }
 ],
 "submission": {
  "top": "dut",
  "input_bits": 1683,
  "output_bits": 2182,
  "ports": [
   {
    "name": "clk0",
    "direction": "input",
    "width": 1
   },
   {
    "name": "clk1",
    "direction": "input",
    "width": 1
   },
   {
    "name": "rst0",
    "direction": "input",
    "width": 1
   },
   {
    "name": "rst1",
    "direction": "input",
    "width": 1
   },
   {
    "name": "rst2",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input0",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input1",
    "direction": "input",
    "width": 64
   },
   {
    "name": "input2",
    "direction": "input",
    "width": 4
   },
   {
    "name": "input3",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input4",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input5",
    "direction": "input",
    "width": 32
   },
   {
    "name": "input6",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input7",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input8",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input9",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input10",
    "direction": "input",
    "width": 64
   },
   {
    "name": "input11",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input12",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input13",
    "direction": "input",
    "width": 64
   },
   {
    "name": "input14",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input15",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input16",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input17",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input18",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input19",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input20",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input21",
    "direction": "input",
    "width": 31
   },
   {
    "name": "input22",
    "direction": "input",
    "width": 3
   },
   {
    "name": "input23",
    "direction": "input",
    "width": 8
   },
   {
    "name": "input24",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input25",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input26",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input27",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input28",
    "direction": "input",
    "width": 31
   },
   {
    "name": "input29",
    "direction": "input",
    "width": 31
   },
   {
    "name": "input30",
    "direction": "input",
    "width": 64
   },
   {
    "name": "input31",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input32",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input33",
    "direction": "input",
    "width": 2
   },
   {
    "name": "input34",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input35",
    "direction": "input",
    "width": 3
   },
   {
    "name": "input36",
    "direction": "input",
    "width": 1
   },
   {
    "name": "input37",
    "direction": "input",
    "width": 1
   },
   {
    "name": "output0",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output1",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output2",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output3",
    "direction": "output",
    "width": 5
   },
   {
    "name": "output4",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output5",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output6",
    "direction": "output",
    "width": 32
   },
   {
    "name": "output7",
    "direction": "output",
    "width": 64
   },
   {
    "name": "output8",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output9",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output10",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output11",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output12",
    "direction": "output",
    "width": 4
   },
   {
    "name": "output13",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output14",
    "direction": "output",
    "width": 32
   },
   {
    "name": "output15",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output16",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output17",
    "direction": "output",
    "width": 4
   },
   {
    "name": "output18",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output19",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output20",
    "direction": "output",
    "width": 64
   },
   {
    "name": "output21",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output22",
    "direction": "output",
    "width": 64
   },
   {
    "name": "output23",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output24",
    "direction": "output",
    "width": 64
   },
   {
    "name": "output25",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output26",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output27",
    "direction": "output",
    "width": 64
   },
   {
    "name": "output28",
    "direction": "output",
    "width": 4
   },
   {
    "name": "output29",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output30",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output31",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output32",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output33",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output34",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output35",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output36",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output37",
    "direction": "output",
    "width": 2
   },
   {
    "name": "output38",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output39",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output40",
    "direction": "output",
    "width": 1
   },
   {
    "name": "output41",
    "direction": "output",
    "width": 32
   },
   {
    "name": "output42",
    "direction": "output",
    "width": 3
   },
   {
    "name": "output43",
    "direction": "output",
    "width": 32
   },
   {
    "name": "output44",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram0_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram0_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram0_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram0_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram1_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram1_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram1_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram1_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram2_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram2_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram2_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram2_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram3_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram3_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram3_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram3_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram4_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram4_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram4_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram4_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram5_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram5_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram5_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram5_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram6_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram6_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram6_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram6_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram7_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram7_addr",
    "direction": "output",
    "width": 14
   },
   {
    "name": "sram7_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram7_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram8_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram8_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram8_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram8_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram9_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram9_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram9_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram9_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram10_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram10_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram10_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram10_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram11_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram11_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram11_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram11_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram12_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram12_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram12_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram12_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram13_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram13_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram13_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram13_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram14_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram14_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram14_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram14_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram15_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram15_addr",
    "direction": "output",
    "width": 11
   },
   {
    "name": "sram15_wdata",
    "direction": "output",
    "width": 39
   },
   {
    "name": "sram15_rdata",
    "direction": "input",
    "width": 39
   },
   {
    "name": "sram16_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram16_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram16_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram16_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram17_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram17_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram17_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram17_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram18_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram18_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram18_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram18_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram19_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram19_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram19_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram19_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram20_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram20_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram20_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram20_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram21_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram21_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram21_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram21_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram22_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram22_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram22_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram22_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram23_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram23_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram23_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram23_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram24_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram24_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram24_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram24_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram25_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram25_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram25_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram25_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram26_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram26_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram26_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram26_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram27_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram27_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram27_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram27_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram28_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram28_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram28_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram28_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram29_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram29_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram29_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram29_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram30_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram30_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram30_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram30_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram31_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram31_addr",
    "direction": "output",
    "width": 9
   },
   {
    "name": "sram31_wdata",
    "direction": "output",
    "width": 34
   },
   {
    "name": "sram31_rdata",
    "direction": "input",
    "width": 34
   },
   {
    "name": "sram32_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram32_addr",
    "direction": "output",
    "width": 7
   },
   {
    "name": "sram32_wdata",
    "direction": "output",
    "width": 21
   },
   {
    "name": "sram32_rdata",
    "direction": "input",
    "width": 21
   },
   {
    "name": "sram33_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram33_addr",
    "direction": "output",
    "width": 7
   },
   {
    "name": "sram33_wdata",
    "direction": "output",
    "width": 21
   },
   {
    "name": "sram33_rdata",
    "direction": "input",
    "width": 21
   },
   {
    "name": "sram34_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram34_addr",
    "direction": "output",
    "width": 7
   },
   {
    "name": "sram34_wdata",
    "direction": "output",
    "width": 21
   },
   {
    "name": "sram34_rdata",
    "direction": "input",
    "width": 21
   },
   {
    "name": "sram35_we",
    "direction": "output",
    "width": 1
   },
   {
    "name": "sram35_addr",
    "direction": "output",
    "width": 7
   },
   {
    "name": "sram35_wdata",
    "direction": "output",
    "width": 21
   },
   {
    "name": "sram35_rdata",
    "direction": "input",
    "width": 21
   }
  ]
 },
 "srams": [
  {
   "k": 0,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram0_we",
    "addr": "sram0_addr",
    "wdata": "sram0_wdata",
    "rdata": "sram0_rdata"
   }
  },
  {
   "k": 1,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram1_we",
    "addr": "sram1_addr",
    "wdata": "sram1_wdata",
    "rdata": "sram1_rdata"
   }
  },
  {
   "k": 2,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram2_we",
    "addr": "sram2_addr",
    "wdata": "sram2_wdata",
    "rdata": "sram2_rdata"
   }
  },
  {
   "k": 3,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram3_we",
    "addr": "sram3_addr",
    "wdata": "sram3_wdata",
    "rdata": "sram3_rdata"
   }
  },
  {
   "k": 4,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram4_we",
    "addr": "sram4_addr",
    "wdata": "sram4_wdata",
    "rdata": "sram4_rdata"
   }
  },
  {
   "k": 5,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram5_we",
    "addr": "sram5_addr",
    "wdata": "sram5_wdata",
    "rdata": "sram5_rdata"
   }
  },
  {
   "k": 6,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram6_we",
    "addr": "sram6_addr",
    "wdata": "sram6_wdata",
    "rdata": "sram6_rdata"
   }
  },
  {
   "k": 7,
   "words": 16384,
   "address_bits": 14,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram7_we",
    "addr": "sram7_addr",
    "wdata": "sram7_wdata",
    "rdata": "sram7_rdata"
   }
  },
  {
   "k": 8,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram8_we",
    "addr": "sram8_addr",
    "wdata": "sram8_wdata",
    "rdata": "sram8_rdata"
   }
  },
  {
   "k": 9,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram9_we",
    "addr": "sram9_addr",
    "wdata": "sram9_wdata",
    "rdata": "sram9_rdata"
   }
  },
  {
   "k": 10,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram10_we",
    "addr": "sram10_addr",
    "wdata": "sram10_wdata",
    "rdata": "sram10_rdata"
   }
  },
  {
   "k": 11,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram11_we",
    "addr": "sram11_addr",
    "wdata": "sram11_wdata",
    "rdata": "sram11_rdata"
   }
  },
  {
   "k": 12,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram12_we",
    "addr": "sram12_addr",
    "wdata": "sram12_wdata",
    "rdata": "sram12_rdata"
   }
  },
  {
   "k": 13,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram13_we",
    "addr": "sram13_addr",
    "wdata": "sram13_wdata",
    "rdata": "sram13_rdata"
   }
  },
  {
   "k": 14,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram14_we",
    "addr": "sram14_addr",
    "wdata": "sram14_wdata",
    "rdata": "sram14_rdata"
   }
  },
  {
   "k": 15,
   "words": 2048,
   "address_bits": 11,
   "width": 39,
   "initial_contents": "all 0",
   "pins": {
    "we": "sram15_we",
    "addr": "sram15_addr",
    "wdata": "sram15_wdata",
    "rdata": "sram15_rdata"
   }
  },
  {
   "k": 16,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram16_we",
    "addr": "sram16_addr",
    "wdata": "sram16_wdata",
    "rdata": "sram16_rdata"
   }
  },
  {
   "k": 17,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram17_we",
    "addr": "sram17_addr",
    "wdata": "sram17_wdata",
    "rdata": "sram17_rdata"
   }
  },
  {
   "k": 18,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram18_we",
    "addr": "sram18_addr",
    "wdata": "sram18_wdata",
    "rdata": "sram18_rdata"
   }
  },
  {
   "k": 19,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram19_we",
    "addr": "sram19_addr",
    "wdata": "sram19_wdata",
    "rdata": "sram19_rdata"
   }
  },
  {
   "k": 20,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram20_we",
    "addr": "sram20_addr",
    "wdata": "sram20_wdata",
    "rdata": "sram20_rdata"
   }
  },
  {
   "k": 21,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram21_we",
    "addr": "sram21_addr",
    "wdata": "sram21_wdata",
    "rdata": "sram21_rdata"
   }
  },
  {
   "k": 22,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram22_we",
    "addr": "sram22_addr",
    "wdata": "sram22_wdata",
    "rdata": "sram22_rdata"
   }
  },
  {
   "k": 23,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram23_we",
    "addr": "sram23_addr",
    "wdata": "sram23_wdata",
    "rdata": "sram23_rdata"
   }
  },
  {
   "k": 24,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram24_we",
    "addr": "sram24_addr",
    "wdata": "sram24_wdata",
    "rdata": "sram24_rdata"
   }
  },
  {
   "k": 25,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram25_we",
    "addr": "sram25_addr",
    "wdata": "sram25_wdata",
    "rdata": "sram25_rdata"
   }
  },
  {
   "k": 26,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram26_we",
    "addr": "sram26_addr",
    "wdata": "sram26_wdata",
    "rdata": "sram26_rdata"
   }
  },
  {
   "k": 27,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram27_we",
    "addr": "sram27_addr",
    "wdata": "sram27_wdata",
    "rdata": "sram27_rdata"
   }
  },
  {
   "k": 28,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram28_we",
    "addr": "sram28_addr",
    "wdata": "sram28_wdata",
    "rdata": "sram28_rdata"
   }
  },
  {
   "k": 29,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram29_we",
    "addr": "sram29_addr",
    "wdata": "sram29_wdata",
    "rdata": "sram29_rdata"
   }
  },
  {
   "k": 30,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram30_we",
    "addr": "sram30_addr",
    "wdata": "sram30_wdata",
    "rdata": "sram30_rdata"
   }
  },
  {
   "k": 31,
   "words": 512,
   "address_bits": 9,
   "width": 34,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram31_we",
    "addr": "sram31_addr",
    "wdata": "sram31_wdata",
    "rdata": "sram31_rdata"
   }
  },
  {
   "k": 32,
   "words": 128,
   "address_bits": 7,
   "width": 21,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram32_we",
    "addr": "sram32_addr",
    "wdata": "sram32_wdata",
    "rdata": "sram32_rdata"
   }
  },
  {
   "k": 33,
   "words": 128,
   "address_bits": 7,
   "width": 21,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram33_we",
    "addr": "sram33_addr",
    "wdata": "sram33_wdata",
    "rdata": "sram33_rdata"
   }
  },
  {
   "k": 34,
   "words": 128,
   "address_bits": 7,
   "width": 21,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram34_we",
    "addr": "sram34_addr",
    "wdata": "sram34_wdata",
    "rdata": "sram34_rdata"
   }
  },
  {
   "k": 35,
   "words": 128,
   "address_bits": 7,
   "width": 21,
   "initial_contents": "unknown (x)",
   "pins": {
    "we": "sram35_we",
    "addr": "sram35_addr",
    "wdata": "sram35_wdata",
    "rdata": "sram35_rdata"
   }
  }
 ]
}
DIGITS = re.compile(r"[01xz]+\Z")


def port_list(direction="input"):
    if direction not in ("input", "output"):
        raise ValueError("direction must be input or output")
    return [port for port in INTERFACE["ports"] if port["direction"] == direction]


def _bits(value, width, name):
    if type(value) is int:
        if not 0 <= value < (1 << width):
            raise ValueError(name + " does not fit its width")
        return format(value, "0%db" % width)
    if isinstance(value, str) and value.startswith("0b"):
        bits = value[2:]
        if len(bits) == width and DIGITS.fullmatch(bits):
            return bits
    raise ValueError(name + " requires an unsigned integer or a full-width 0b string")


def pack(values, direction="input"):
    ports = port_list(direction)
    if not isinstance(values, dict) or set(values) != {p["name"] for p in ports}:
        raise ValueError("one value is required for every port in the selected direction")
    return "".join(_bits(values[p["name"]], p["width"], p["name"]) for p in ports)


def validate_row(row, direction="input"):
    width = INTERFACE[direction + "_bits"]
    if not isinstance(row, str) or len(row) != width or not DIGITS.fullmatch(row):
        raise ValueError("%s row must contain exactly %d characters from 01xz" % (direction, width))
    return row


def unpack(row, direction="output"):
    validate_row(row, direction)
    result = {}
    for port in port_list(direction):
        offset = port["row_offset"]
        bits = row[offset:offset + port["width"]]
        result[port["name"]] = "0b" + bits if "x" in bits or "z" in bits else int(bits, 2)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("info", help="show the port interface")
    for command in ("encode", "decode"):
        item = sub.add_parser(command)
        item.add_argument("source", help="input file, or - for standard input")
        item.add_argument("--direction", choices=("input", "output"),
                          default="input" if command == "encode" else "output")
    args = parser.parse_args(argv)
    if args.command == "info":
        print(json.dumps(INTERFACE, indent=2))
        return 0
    source = sys.stdin if args.source == "-" else open(args.source, encoding="ascii")
    try:
        for index, line in enumerate(source, 1):
            if not line.endswith("\n"):
                raise ValueError("line %d requires a final LF" % index)
            row = line[:-1]
            if args.command == "encode":
                print(pack(json.loads(row), args.direction))
            else:
                print(json.dumps(unpack(row, args.direction), separators=(",", ":")))
    finally:
        if source is not sys.stdin:
            source.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as error:
        print("ports: " + str(error), file=sys.stderr)
        raise SystemExit(2)
