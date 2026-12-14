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
    if header is None:
        fail('candidate extraction has no top .subckt')
    actual = re.sub(r"\n\+\s*", ' ', header.group()).split()[2:]
    if len({p.lower() for p in actual}) != len(actual):
        fail('candidate top has duplicate ports')
    missing = [pin for pin in wanted if pin.lower() not in {p.lower() for p in actual}]
    if missing:
        fail('missing real extracted interface ports: ' + ' '.join(missing) + '; no internal-node promotion permitted')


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
