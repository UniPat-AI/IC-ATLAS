"""Private native-grid qualification of sampled output fields, without new samples.

Functional outputs (the v1 rule): output0 becomes x in every row whose output2 sample is a known 0.
SRAM requests: a sampled request field is compared only when its port is enabled in the same sample:
waddr and wdata need we = 1, raddr needs re = 1; otherwise every bit of the field becomes x.
output1, output2, we, re and read data are kept as recorded. Hidden traces have 43 fields (outputs at
9 ns, then raddr waddr wdata we re of SRAM 0..3 at 4 ns, then the same at 9 ns); probe traces append
the read data of SRAM 0..3 at 9 ns (47 fields).
"""
SRAMS = 4
REQUEST = (8, 8, 8, 1, 1)  # raddr, waddr, wdata, we, re
WIDTHS = (8, 1, 1) + REQUEST * (2 * SRAMS)
PROBE_WIDTHS = WIDTHS + (8,) * SRAMS
VALID_GROUPS = ((2, (0,)),)  # qualifier known 0 -> fields x (v1 reference_qualifier_known_zero_only)
ENABLE_GROUPS = tuple(       # qualifier not 1 -> fields x
    group
    for phase in range(2)
    for bank in range(SRAMS)
    for base in (3 + 5 * (SRAMS * phase + bank),)
    for group in ((base + 3, (base + 1, base + 2)), (base + 4, (base,)))
)


def qualify_line(line):
    is_bytes = isinstance(line, bytes)
    words = line.lower().split()
    alphabet = set(b'01xz') if is_bytes else set('01xz')
    widths = WIDTHS if len(words) == len(WIDTHS) else PROBE_WIDTHS
    if len(words) != len(widths) or any(
            len(word) != width or set(word) - alphabet
            for word, width in zip(words, widths)):
        raise ValueError('invalid native sampled trace row')
    zero, one, unknown = (b'0', b'1', b'x') if is_bytes else ('0', '1', 'x')
    for qualifier, fields in VALID_GROUPS:
        if words[qualifier] == zero:
            for field in fields:
                words[field] = unknown * widths[field]
    for qualifier, fields in ENABLE_GROUPS:
        if words[qualifier] != one:
            for field in fields:
                words[field] = unknown * widths[field]
    return (b' ' if is_bytes else ' ').join(words)
