#!/usr/bin/env python3
"""Keep one canonical label/port list in a flattened Magic cell.

Usage: normalize_labels.py layout_f.mag ports.txt [more_names.txt ...]
Canonical labels preserve the external interface during resistor extraction.
Removing duplicate internal labels prevents extresist from splitting a physical
net into separate label nodes. Geometry and device placement remain unchanged."""
import sys

NONELECTRICAL = {"comment", "error_s", "error_p", "error_ps"}


def label_text(line):
    """Last whitespace token of an rlabel/flabel line is the label text.

    Taken from the end rather than by field position because rlabel and flabel
    have different arity and both carry optional fields (sticky flag, font
    metrics); the text is the only field whose position is stable.
    """
    return line.rsplit(None, 1)[-1]


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    magfile, namefiles = sys.argv[1], sys.argv[2:]

    # More than one name file because a port list is not the only naming
    # contract: PEX_ALIAS's right-hand sides are label TEXT too, and dropping
    # them here would break the rename downstream. Pass every file that names a
    # node the testbench relies on. `want=have` pairs contribute `have`.
    keep = []
    for namefile in namefiles:
        for raw in open(namefile):
            for tok in raw.split("#", 1)[0].split():
                name = tok.split("=", 1)[-1]
                if name not in keep:
                    keep.append(name)
    if not keep:
        sys.exit(f"normalize_labels: {' '.join(namefiles)} name no nodes")
    index = {name: n + 1 for n, name in enumerate(keep)}

    lines = open(magfile).read().splitlines()
    out, kept, dropped, spaced = [], {}, 0, []
    in_labels = False
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("<<"):
            in_labels = line.strip() == "<< labels >>"
            out.append(line)
            i += 1
            continue
        if not in_labels or not line.startswith(("rlabel", "flabel")):
            out.append(line)
            i += 1
            continue
        # one label record: the rlabel/flabel line plus an optional `port` line
        text = label_text(line)
        n_extra = 1 if i + 1 < len(lines) and lines[i + 1].startswith("port ") else 0
        if text in index:
            layer = line.split()[1]
            kept.setdefault(text, layer)
            if layer in NONELECTRICAL:
                spaced.append(f"{text}@{layer}")
            out.append(line)
            # rewrite the port line rather than trust whatever index the source
            # cell used -- indices must be dense and consistent across BOTH
            # layouts, or the two .subckt headers list ports in different orders
            out.append(f"port {index[text]} nsew")
        else:
            dropped += 1
        i += 1 + n_extra

    open(magfile, "w").write("\n".join(out) + "\n")

    print(f"  labels: kept {len(kept)}/{len(keep)} ports, dropped {dropped} others")
    for name in keep:
        if name in kept:
            print(f"    {name}: on {kept[name]}")
        else:
            # not an error here -- extract_pex.sh's own check on the .subckt
            # header is the gate. Reported so the cause is visible upstream of it.
            print(f"    {name}: NO LABEL IN LAYOUT")
    if spaced:
        print(f"    WARNING non-electrical layer, port will float: {' '.join(spaced)}")


main()
