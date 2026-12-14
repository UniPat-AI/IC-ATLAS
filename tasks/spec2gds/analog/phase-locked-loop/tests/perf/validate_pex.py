#!/usr/bin/env python3
"""Reject invalid PEX and declare only existing, exactly named interface nodes."""
import argparse
from pathlib import Path
import re
import sys


def fail(message):
    print(f"PEX_ERROR: {message}", file=sys.stderr)
    raise SystemExit(65)


def check_log(path):
    for line in Path(path).read_text(errors="replace").splitlines():
        if re.search(r"\borphaned\s+node\b|Missing substrate connection of device"
                     r"|Incomplete terminal description for (?:device|fet)", line, re.I):
            fail("invalid extraction; " + line.strip())


def declare_ports(path, wanted):
    text = Path(path).read_text()
    header = re.search(r"^\.subckt\s+\S+[^\n]*(?:\n\+[^\n]*)*", text, re.M | re.I)
    if not header:
        fail("extracted netlist has no top-level .subckt")
    ports = re.sub(r"\n\+\s*", " ", header.group()).split()[2:]
    pin_counts = {"R": 2, "C": 2, "L": 2, "V": 2, "I": 2,
                  "D": 2, "Q": 3, "M": 4, "J": 3}
    nodes = set()
    logical = re.sub(r"\n\s*\+\s*", " ", text)
    for line in logical.splitlines():
        tokens = line.split()
        if not tokens:
            continue
        kind = tokens[0][:1].upper()
        if kind == "X":
            # Subcircuit name precedes the optional instance parameters.
            end = next((i for i, token in enumerate(tokens[1:], 1)
                        if "=" in token or token.lower() == "params:"), len(tokens))
            nodes.update(tokens[1:end - 1])
        elif kind in pin_counts:
            nodes.update(tokens[1:1 + pin_counts[kind]])
    missing = [p for p in wanted if p not in nodes]
    if missing:
        fail("no existing physical node for interface port(s): " + " ".join(missing)
             + "; refusing to attach ports to arbitrary RC subnodes")
    added = [p for p in dict.fromkeys(wanted) if p not in ports]
    if added:
        text = text[:header.end()] + "\n+ " + " ".join(added) + text[header.end():]
        Path(path).write_text(text)
        print("  declared existing extracted ports: " + " ".join(added))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log")
    parser.add_argument("--netlist")
    parser.add_argument("--ports", default="")
    args = parser.parse_args()
    if args.log:
        check_log(args.log)
    if args.netlist:
        declare_ports(args.netlist, args.ports.split())


if __name__ == "__main__":
    main()
