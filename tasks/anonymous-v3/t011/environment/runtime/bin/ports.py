#!/usr/bin/env python3
"""Encode and decode complete packed port rows."""
import argparse
import json
from pathlib import Path
import re
import sys

INTERFACE = {'format': 'chip-pin-interface-v1',
 'top': 'dut',
 'ports': [{'name': 'clk', 'direction': 'input', 'width': 1, 'row_offset': 0},
           {'name': 'rst', 'direction': 'input', 'width': 1, 'row_offset': 1},
           {'name': 'input1', 'direction': 'input', 'width': 1, 'row_offset': 2},
           {'name': 'input0', 'direction': 'input', 'width': 8, 'row_offset': 3},
           {'name': 'input3', 'direction': 'input', 'width': 1, 'row_offset': 11},
           {'name': 'input2', 'direction': 'input', 'width': 1, 'row_offset': 12},
           {'name': 'output1', 'direction': 'output', 'width': 1, 'row_offset': 0},
           {'name': 'output4', 'direction': 'output', 'width': 1, 'row_offset': 1},
           {'name': 'output2', 'direction': 'output', 'width': 32, 'row_offset': 2},
           {'name': 'output3', 'direction': 'output', 'width': 1, 'row_offset': 34},
           {'name': 'output0', 'direction': 'output', 'width': 4, 'row_offset': 35},
           {'name': 'sram0_we', 'direction': 'output', 'width': 1, 'row_offset': 39},
           {'name': 'sram0_re', 'direction': 'output', 'width': 1, 'row_offset': 40},
           {'name': 'sram0_addr', 'direction': 'output', 'width': 12, 'row_offset': 41},
           {'name': 'sram0_wdata', 'direction': 'output', 'width': 14, 'row_offset': 53},
           {'name': 'sram0_rdata', 'direction': 'output', 'width': 14, 'row_offset': 67},
           {'name': 'sram1_we', 'direction': 'output', 'width': 1, 'row_offset': 81},
           {'name': 'sram1_waddr', 'direction': 'output', 'width': 12, 'row_offset': 82},
           {'name': 'sram1_raddr', 'direction': 'output', 'width': 12, 'row_offset': 94},
           {'name': 'sram1_wdata', 'direction': 'output', 'width': 8, 'row_offset': 106},
           {'name': 'sram1_rdata', 'direction': 'output', 'width': 8, 'row_offset': 114},
           {'name': 'sram2_we', 'direction': 'output', 'width': 1, 'row_offset': 122},
           {'name': 'sram2_waddr', 'direction': 'output', 'width': 12, 'row_offset': 123},
           {'name': 'sram2_raddr', 'direction': 'output', 'width': 12, 'row_offset': 135},
           {'name': 'sram2_wdata', 'direction': 'output', 'width': 8, 'row_offset': 147},
           {'name': 'sram2_rdata', 'direction': 'output', 'width': 8, 'row_offset': 155},
           {'name': 'sram3_we', 'direction': 'output', 'width': 1, 'row_offset': 163},
           {'name': 'sram3_waddr', 'direction': 'output', 'width': 12, 'row_offset': 164},
           {'name': 'sram3_raddr', 'direction': 'output', 'width': 12, 'row_offset': 176},
           {'name': 'sram3_wdata', 'direction': 'output', 'width': 8, 'row_offset': 188},
           {'name': 'sram3_rdata', 'direction': 'output', 'width': 8, 'row_offset': 196},
           {'name': 'sram4_we', 'direction': 'output', 'width': 1, 'row_offset': 204},
           {'name': 'sram4_waddr', 'direction': 'output', 'width': 12, 'row_offset': 205},
           {'name': 'sram4_raddr', 'direction': 'output', 'width': 12, 'row_offset': 217},
           {'name': 'sram4_wdata', 'direction': 'output', 'width': 8, 'row_offset': 229},
           {'name': 'sram4_rdata', 'direction': 'output', 'width': 8, 'row_offset': 237},
           {'name': 'sram5_we', 'direction': 'output', 'width': 1, 'row_offset': 245},
           {'name': 'sram5_waddr', 'direction': 'output', 'width': 14, 'row_offset': 246},
           {'name': 'sram5_raddr', 'direction': 'output', 'width': 14, 'row_offset': 260},
           {'name': 'sram5_wdata', 'direction': 'output', 'width': 26, 'row_offset': 274},
           {'name': 'sram5_rdata', 'direction': 'output', 'width': 26, 'row_offset': 300},
           {'name': 'sram6_we', 'direction': 'output', 'width': 1, 'row_offset': 326},
           {'name': 'sram6_waddr', 'direction': 'output', 'width': 10, 'row_offset': 327},
           {'name': 'sram6_raddr', 'direction': 'output', 'width': 10, 'row_offset': 337},
           {'name': 'sram6_wdata', 'direction': 'output', 'width': 66, 'row_offset': 347},
           {'name': 'sram6_rdata', 'direction': 'output', 'width': 66, 'row_offset': 413},
           {'name': 'sram7_we', 'direction': 'output', 'width': 1, 'row_offset': 479},
           {'name': 'sram7_waddr', 'direction': 'output', 'width': 12, 'row_offset': 480},
           {'name': 'sram7_raddr', 'direction': 'output', 'width': 12, 'row_offset': 492},
           {'name': 'sram7_wdata', 'direction': 'output', 'width': 18, 'row_offset': 504},
           {'name': 'sram7_rdata', 'direction': 'output', 'width': 18, 'row_offset': 522},
           {'name': 'sram8_we', 'direction': 'output', 'width': 1, 'row_offset': 540},
           {'name': 'sram8_addr', 'direction': 'output', 'width': 8, 'row_offset': 541},
           {'name': 'sram8_wdata', 'direction': 'output', 'width': 18, 'row_offset': 549},
           {'name': 'sram8_rdata', 'direction': 'output', 'width': 18, 'row_offset': 567},
           {'name': 'sram9_we', 'direction': 'output', 'width': 1, 'row_offset': 585},
           {'name': 'sram9_waddr', 'direction': 'output', 'width': 10, 'row_offset': 586},
           {'name': 'sram9_raddr', 'direction': 'output', 'width': 10, 'row_offset': 596},
           {'name': 'sram9_wdata', 'direction': 'output', 'width': 35, 'row_offset': 606},
           {'name': 'sram9_rdata', 'direction': 'output', 'width': 35, 'row_offset': 641}],
 'input_bits': 13,
 'output_bits': 676,
 'submission': {'top': 'dut',
                'ports': [{'name': 'clk', 'direction': 'input', 'width': 1},
                          {'name': 'rst', 'direction': 'input', 'width': 1},
                          {'name': 'input1', 'direction': 'input', 'width': 1},
                          {'name': 'input0', 'direction': 'input', 'width': 8},
                          {'name': 'input3', 'direction': 'input', 'width': 1},
                          {'name': 'input2', 'direction': 'input', 'width': 1},
                          {'name': 'output1', 'direction': 'output', 'width': 1},
                          {'name': 'output4', 'direction': 'output', 'width': 1},
                          {'name': 'output2', 'direction': 'output', 'width': 32},
                          {'name': 'output3', 'direction': 'output', 'width': 1},
                          {'name': 'output0', 'direction': 'output', 'width': 4},
                          {'name': 'sram0_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram0_re', 'direction': 'output', 'width': 1},
                          {'name': 'sram0_addr', 'direction': 'output', 'width': 12},
                          {'name': 'sram0_wdata', 'direction': 'output', 'width': 14},
                          {'name': 'sram0_rdata', 'direction': 'input', 'width': 14},
                          {'name': 'sram1_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram1_waddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram1_raddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram1_wdata', 'direction': 'output', 'width': 8},
                          {'name': 'sram1_rdata', 'direction': 'input', 'width': 8},
                          {'name': 'sram2_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram2_waddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram2_raddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram2_wdata', 'direction': 'output', 'width': 8},
                          {'name': 'sram2_rdata', 'direction': 'input', 'width': 8},
                          {'name': 'sram3_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram3_waddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram3_raddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram3_wdata', 'direction': 'output', 'width': 8},
                          {'name': 'sram3_rdata', 'direction': 'input', 'width': 8},
                          {'name': 'sram4_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram4_waddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram4_raddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram4_wdata', 'direction': 'output', 'width': 8},
                          {'name': 'sram4_rdata', 'direction': 'input', 'width': 8},
                          {'name': 'sram5_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram5_waddr', 'direction': 'output', 'width': 14},
                          {'name': 'sram5_raddr', 'direction': 'output', 'width': 14},
                          {'name': 'sram5_wdata', 'direction': 'output', 'width': 26},
                          {'name': 'sram5_rdata', 'direction': 'input', 'width': 26},
                          {'name': 'sram6_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram6_waddr', 'direction': 'output', 'width': 10},
                          {'name': 'sram6_raddr', 'direction': 'output', 'width': 10},
                          {'name': 'sram6_wdata', 'direction': 'output', 'width': 66},
                          {'name': 'sram6_rdata', 'direction': 'input', 'width': 66},
                          {'name': 'sram7_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram7_waddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram7_raddr', 'direction': 'output', 'width': 12},
                          {'name': 'sram7_wdata', 'direction': 'output', 'width': 18},
                          {'name': 'sram7_rdata', 'direction': 'input', 'width': 18},
                          {'name': 'sram8_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram8_addr', 'direction': 'output', 'width': 8},
                          {'name': 'sram8_wdata', 'direction': 'output', 'width': 18},
                          {'name': 'sram8_rdata', 'direction': 'input', 'width': 18},
                          {'name': 'sram9_we', 'direction': 'output', 'width': 1},
                          {'name': 'sram9_waddr', 'direction': 'output', 'width': 10},
                          {'name': 'sram9_raddr', 'direction': 'output', 'width': 10},
                          {'name': 'sram9_wdata', 'direction': 'output', 'width': 35},
                          {'name': 'sram9_rdata', 'direction': 'input', 'width': 35}],
                'note': 'The submitted core: these ports, top module dut. The probe rows carry the transport ports '
                        'above (the chip: functional inputs in; functional outputs and every SRAM pin out). See '
                        '/app/OBSERVE.md.'}}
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
