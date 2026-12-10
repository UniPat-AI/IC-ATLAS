"""Full fixed SRAM-interface trace comparison; no validity filtering (x in the reference gold is not compared)."""
OUTPUT_WIDTHS=(1,1,1,16,16,1,9,9,34,1,1,8,8,36,1,1,7,7,34,1,1,9,9,34,1,1,8,8,36,1,1,7,7,34,1,1)
OUTPUT_BITS_PER_ROW=352

def compare_rows(got, exp):
    """Per-cycle, per-bit comparison.  Every row (one per clock period) and every
    character position is compared; only positions where the reference row holds
    'x' (a bit the reference itself leaves undefined) are skipped.  An 'x' from the
    candidate where the reference is 0/1 is a mismatch.  Returns None or a detail."""
    g = got.split(b"\n")
    e = exp.split(b"\n")
    for i, (a, b) in enumerate(zip(g, e)):
        if a == b:
            continue
        if len(a) != len(b):
            return f"first differing output row {i}"
        for j in range(len(b)):
            if b[j] != 0x78 and a[j] != b[j]:
                return f"first differing output row {i}"
    if len(g) != len(e):
        return f"output has {len(g) - 1} rows, expected {len(e) - 1}"
    return None
