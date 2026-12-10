#!/usr/bin/env python3
"""Encode and decode complete packed port rows."""
import argparse
import json
import re
import sys

INTERFACE = json.loads('{"top":"dut","ports":[{"name":"clk","direction":"input","width":1,"row_offset":0},{"name":"rst","direction":"input","width":1,"row_offset":1},{"name":"input0","direction":"input","width":3,"row_offset":2},{"name":"input1","direction":"input","width":1,"row_offset":5},{"name":"input2","direction":"input","width":1,"row_offset":6},{"name":"input3","direction":"input","width":64,"row_offset":7},{"name":"input4","direction":"input","width":1,"row_offset":71},{"name":"input5","direction":"input","width":1,"row_offset":72},{"name":"input6","direction":"input","width":16,"row_offset":73},{"name":"input7","direction":"input","width":1,"row_offset":89},{"name":"input8","direction":"input","width":3,"row_offset":90},{"name":"input9","direction":"input","width":1,"row_offset":93},{"name":"input10","direction":"input","width":2,"row_offset":94},{"name":"input11","direction":"input","width":1,"row_offset":96},{"name":"input12","direction":"input","width":64,"row_offset":97},{"name":"input13","direction":"input","width":8,"row_offset":161},{"name":"input14","direction":"input","width":1,"row_offset":169},{"name":"input15","direction":"input","width":2,"row_offset":170},{"name":"input16","direction":"input","width":2,"row_offset":172},{"name":"input17","direction":"input","width":1,"row_offset":174},{"name":"input18","direction":"input","width":6,"row_offset":175},{"name":"input19","direction":"input","width":5,"row_offset":181},{"name":"input20","direction":"input","width":1,"row_offset":186},{"name":"input21","direction":"input","width":16,"row_offset":187},{"name":"input22","direction":"input","width":1,"row_offset":203},{"name":"input23","direction":"input","width":16,"row_offset":204},{"name":"input24","direction":"input","width":1,"row_offset":220},{"name":"input25","direction":"input","width":2,"row_offset":221},{"name":"input26","direction":"input","width":16,"row_offset":223},{"name":"input27","direction":"input","width":8,"row_offset":239},{"name":"input28","direction":"input","width":1,"row_offset":247},{"name":"input29","direction":"input","width":16,"row_offset":248},{"name":"input30","direction":"input","width":6,"row_offset":264},{"name":"input31","direction":"input","width":1,"row_offset":270},{"name":"input32","direction":"input","width":1,"row_offset":271},{"name":"input33","direction":"input","width":1,"row_offset":272},{"name":"input34","direction":"input","width":1,"row_offset":273},{"name":"input35","direction":"input","width":6,"row_offset":274},{"name":"input36","direction":"input","width":1,"row_offset":280},{"name":"input37","direction":"input","width":6,"row_offset":281},{"name":"output0","direction":"output","width":1,"row_offset":0},{"name":"output1","direction":"output","width":1,"row_offset":1},{"name":"output2","direction":"output","width":32,"row_offset":2}],"input_bits":287,"output_bits":34}')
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
