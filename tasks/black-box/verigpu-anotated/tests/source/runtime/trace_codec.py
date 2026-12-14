"""Mechanical seven-column boundary encoding; no simulator or scoring policy."""
from pathlib import Path
import hashlib
import json
import re

from chipprobe import OUTPUT_FIELDS, HEX_FIELDS, stimulus_rows

INPUT_ORDER = ('clk', 'rst', 'input0', 'input1', 'input2', 'input3')
FS_PER_NS = 1_000_000


def original_events(raw):
    """Retain every original drive/read, including fall then next-row D at same T."""
    for row_index, row in enumerate(stimulus_rows(raw)):
        rst, input0, input1, input2_l, input3_l, input2_h, input3_h = row
        start = 10 * row_index * FS_PER_NS
        low = [0, rst, input0, input1, input2_l, input3_l]
        raised = [1, rst, input0, input1, input2_l, input3_l]
        high = [1, rst, input0, input1, input2_h, input3_h]
        fallen = [0, rst, input0, input1, input2_h, input3_h]
        yield ('D', start, low)
        yield ('R', start + 4 * FS_PER_NS, None)
        yield ('D', start + 5 * FS_PER_NS, raised)
        yield ('D', start + 6 * FS_PER_NS, high)
        yield ('R', start + 7 * FS_PER_NS, None)
        yield ('D', start + 10 * FS_PER_NS, fallen)


def output_fields():
    """Pass to the common event compiler; one native-format field per output."""
    return [{'pins': [pin], 'format': 'h' if pin in HEX_FIELDS else 'b'} for pin in OUTPUT_FIELDS]


def render_original_samples(observed, cycles):
    """Format exact event observations as the original CPP's ROW L/H records.

    X/Z are kept verbatim; no value is invented or ignored. The original whole-
    file gold comparison remains responsible for the case verdict.
    """
    lines = observed.decode('ascii').splitlines() if isinstance(observed, bytes) else observed.splitlines()
    if len(lines) != cycles * 2:
        raise ValueError('event observation count differs from full case')
    result = []
    for index, line in enumerate(lines):
        fields = line.split()
        if len(fields) != 16 or fields[0] != 'R' or not re.fullmatch(r'[0-9]+', fields[1]):
            raise ValueError('malformed actual event observation')
        row, high = divmod(index, 2)
        expected = (10 * row + (7 if high else 4)) * FS_PER_NS
        if int(fields[1]) != expected:
            raise ValueError('actual event observation timestamp differs from original sample')
        for pin, text in zip(OUTPUT_FIELDS, fields[2:]):
            pattern = r'[0-9a-fxXzZ]{8}' if pin in HEX_FIELDS else r'[01xXzZ]'
            if not re.fullmatch(pattern, text):
                raise ValueError('actual event observation width differs from public port: ' + pin)
        result.append(str(row) + (' H ' if high else ' L ') + ' '.join(fields[2:]) + '\n')
    return ''.join(result).encode('ascii')


def source_identity(raw, interface, protocol_path):
    """Raw/source proof fields only; this is not the shared canonical producer."""
    if tuple(interface['inputs']) != INPUT_ORDER or tuple(interface['outputs']) != OUTPUT_FIELDS:
        raise ValueError('trusted input/output order differs from boundary codec')
    rows = stimulus_rows(raw)
    return {
        'format': 'chip-external-boundary-raw-source-identity-v1',
        'input_raw_sha256': hashlib.sha256(raw).hexdigest(),
        'trace_protocol_sha256': hashlib.sha256(Path(protocol_path).read_bytes()).hexdigest(),
        'cycle_count': len(rows), 'event_count': 6 * len(rows), 'sample_count': 2 * len(rows),
        'first_original_D': [0, list(original_events(raw))[0][2]] if rows else None,
        'original_event_end_fs': len(rows) * 10 * FS_PER_NS,
        'input_port_order': list(INPUT_ORDER), 'output_port_order': list(OUTPUT_FIELDS),
        'shared_canonical_identity': None,
    }
