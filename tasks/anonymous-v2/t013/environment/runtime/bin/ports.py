#!/usr/bin/env python3
"""Encode and decode complete packed port rows."""
import argparse
import json
import re
import sys

INTERFACE = json.loads('{"top":"dut","ports":[{"name":"clk","direction":"input","width":1,"row_offset":0},{"name":"rst","direction":"input","width":1,"row_offset":1},{"name":"input0","direction":"input","width":384,"row_offset":2},{"name":"input1","direction":"input","width":1,"row_offset":386},{"name":"input2","direction":"input","width":381,"row_offset":387},{"name":"input3","direction":"input","width":128,"row_offset":768},{"name":"input4","direction":"input","width":1,"row_offset":896},{"name":"input5","direction":"input","width":1,"row_offset":897},{"name":"input6","direction":"input","width":1,"row_offset":898},{"name":"input7","direction":"input","width":128,"row_offset":899},{"name":"output0","direction":"output","width":128,"row_offset":0},{"name":"output1","direction":"output","width":1,"row_offset":128},{"name":"output2","direction":"output","width":1,"row_offset":129},{"name":"output3","direction":"output","width":1,"row_offset":130},{"name":"output4","direction":"output","width":1,"row_offset":131},{"name":"output5","direction":"output","width":1,"row_offset":132},{"name":"sram0_we","direction":"output","width":1,"row_offset":133},{"name":"sram0_re","direction":"output","width":1,"row_offset":134},{"name":"sram0_waddr","direction":"output","width":4,"row_offset":135},{"name":"sram0_raddr","direction":"output","width":4,"row_offset":139},{"name":"sram0_wdata","direction":"output","width":416,"row_offset":143},{"name":"sram0_rdata","direction":"output","width":416,"row_offset":559}],"input_bits":1027,"output_bits":975,"submission_ports":[{"name":"clk","direction":"input","width":1},{"name":"rst","direction":"input","width":1},{"name":"input0","direction":"input","width":384},{"name":"input1","direction":"input","width":1},{"name":"input2","direction":"input","width":381},{"name":"input3","direction":"input","width":128},{"name":"input4","direction":"input","width":1},{"name":"input5","direction":"input","width":1},{"name":"input6","direction":"input","width":1},{"name":"input7","direction":"input","width":128},{"name":"output0","direction":"output","width":128},{"name":"output1","direction":"output","width":1},{"name":"output2","direction":"output","width":1},{"name":"output3","direction":"output","width":1},{"name":"output4","direction":"output","width":1},{"name":"output5","direction":"output","width":1},{"name":"sram0_we","direction":"output","width":1},{"name":"sram0_re","direction":"output","width":1},{"name":"sram0_waddr","direction":"output","width":4},{"name":"sram0_raddr","direction":"output","width":4},{"name":"sram0_wdata","direction":"output","width":416},{"name":"sram0_rdata","direction":"input","width":416}],"srams":[{"index":0,"model":"sram_1r1w","file":"/app/sram/sram_1r1w.v","instance":"sram0","parameters":{"WORDS":16,"ABITS":4,"WIDTH":416,"BYTE":8,"MBITS":52,"INIT_ZERO":0,"RDATA_RST":0},"pins":{"clk":"clk","rst_n":"rst","we":"sram0_we","re":"sram0_re","waddr":"sram0_waddr","raddr":"sram0_raddr","wdata":"sram0_wdata","wmask":"all ones (52\'hFFFFFFFFFFFFF), not a core port","rdata":"sram0_rdata"}}]}')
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
