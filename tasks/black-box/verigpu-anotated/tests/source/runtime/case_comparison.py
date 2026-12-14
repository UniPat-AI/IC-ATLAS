"""Complete native-case comparison on reference-defined output bits."""
from pathlib import Path
import hashlib
import re

from trace_codec import render_original_samples
from chipprobe import OUTPUT_FIELDS, HEX_FIELDS


def _bits(text, wide):
    alphabet = '0123456789abcdefxz' if wide else '01xz'
    if len(text) != (8 if wide else 1) or any(c not in alphabet for c in text):
        raise ValueError('malformed native observation field')
    return ''.join(c * 4 if c in 'xz' else format(int(c, 16), '04b') for c in text) if wide else text


def compare_event_samples(event_output, gold_path, case):
    """Compare all original observations, using only trusted reference knownness.

    Candidate control outputs never choose the comparison mask. Candidate X/Z
    fails on every reference-defined bit. Output rows and phase timing remain exact.
    """
    cycles = case['cycles']
    if type(cycles) is not int or cycles <= 0 or case['samples'] != cycles * 2:
        raise ValueError('trusted case cycle/sample metadata is inconsistent')
    reference = Path(gold_path).read_bytes()
    reference_sha = hashlib.sha256(reference).hexdigest()
    if reference_sha != case['expected_sha256']:
        raise RuntimeError('trusted native reference gold bytes changed')
    rendered = render_original_samples(Path(event_output).read_bytes(), cycles)
    actual_rows = rendered.decode('ascii').splitlines()
    gold_rows = reference.decode('ascii').splitlines()
    if len(gold_rows) != 2 * cycles:
        raise RuntimeError('trusted native gold sample count changed')
    passed, known = True, 0
    for index, (actual_line, gold_line) in enumerate(zip(actual_rows, gold_rows)):
        actual, gold = actual_line.split(), gold_line.split()
        row, high = divmod(index, 2)
        if len(gold) != 16 or gold[:2] != [str(row), 'H' if high else 'L']:
            raise RuntimeError('trusted native gold row/phase structure changed')
        for name, a, r in zip(OUTPUT_FIELDS, actual[2:], gold[2:]):
            wide = name in HEX_FIELDS
            if not re.fullmatch(r'[0-9a-fxz]{8}' if wide else r'[01xz]', r):
                raise RuntimeError('malformed trusted native reference field')
            weight = 4 if wide else 1
            if 'x' not in r and 'z' not in r:
                known += 32 if wide else 1
                if a != r:
                    passed = False
            else:
                for adigit, rdigit in zip(a, r):
                    if rdigit not in 'xz':
                        known += weight
                        if adigit != rdigit:
                            passed = False
    return rendered, {
        'name': case['name'], 'pass': passed,
        'samples': 2 * cycles, 'compared_output_bits': known,
        'actual_samples_sha256': hashlib.sha256(rendered).hexdigest(),
        'expected_samples_sha256': reference_sha,
        'reference_sha256': reference_sha,
    }
