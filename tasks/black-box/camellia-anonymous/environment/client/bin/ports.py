#!/usr/bin/env python3
"""Encode and decode complete packed port rows."""
import argparse
import json
from pathlib import Path
import re
import sys

INTERFACE = {'format': 'chip-pin-interface-v1',
 'input_bits': 390,
 'output_bits': 129,
 'ports': [{'direction': 'input', 'name': 'clk', 'row_offset': 0, 'width': 1},
           {'direction': 'input', 'name': 'rst', 'row_offset': 1, 'width': 1},
           {'direction': 'input', 'name': 'input1', 'row_offset': 2, 'width': 128},
           {'direction': 'input', 'name': 'input2', 'row_offset': 130, 'width': 1},
           {'direction': 'input', 'name': 'input3', 'row_offset': 131, 'width': 256},
           {'direction': 'input', 'name': 'input0', 'row_offset': 387, 'width': 2},
           {'direction': 'input', 'name': 'input4', 'row_offset': 389, 'width': 1},
           {'direction': 'output', 'name': 'output1', 'row_offset': 0, 'width': 128},
           {'direction': 'output', 'name': 'output0', 'row_offset': 128, 'width': 1}],
 'top': 'dut'}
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
