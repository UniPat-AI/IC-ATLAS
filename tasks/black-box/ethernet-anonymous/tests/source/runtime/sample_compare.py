"""Pure complete-case pin comparison; no stimulus generation or hardware access."""
from pathlib import Path
from cycletrace import known_bits

# The v2 SRAM row protocol (typed_cycle/cycle_replay.py): these outputs are sampled again at 9 ns and their second
# samples follow the 4 ns samples of all outputs on every row, in this order.
POST_SAMPLE_OUTPUTS = ('sram0_we', 'sram0_re', 'sram0_waddr', 'sram0_raddr', 'sram0_wdata')


def row_fields(outputs):
    return list(outputs.items()) + [(name + '@post', outputs[name]) for name in POST_SAMPLE_OUTPUTS if name in outputs]

def _words(line, fields):
    if not line:
        raise ValueError('incomplete native output trace')
    words = line.lower().split()
    if len(words) != len(fields):
        raise ValueError('native output column count differs from public ports')
    for word, (_, width) in zip(words, fields):
        if len(word) != width or set(word) - set('01xz'):
            raise ValueError('invalid native four-state output word')
    return words

def _known(word, width):
    # Exact binary fast path; the original comparator defines four-state masks.
    if not (set(word) & set('xz')):
        return int(word, 2), (1 << width) - 1
    return known_bits(word, width)

def compare_samples(expected_path, observed_path, interface, expected_cycles):
    """Check every reference-defined bit and consume the full trusted case.

    Candidate X/Z at a defined reference bit fails. There is no valid/ready,
    reset or memory-write-enable mask, and no tolerance or early-stop verdict.
    Schema/cardinality errors are trusted evidence failures, not score-zero.
    """
    outputs = interface['outputs']
    if (type(expected_cycles) is not int or expected_cycles <= 0 or not outputs
            or any(type(w) is not int or w <= 0 for w in outputs.values())):
        raise ValueError('complete trusted case and ordered output interface required')
    fields = row_fields(outputs)
    first = None
    defined_bits = 0
    with Path(expected_path).open('r', encoding='ascii') as expected, Path(observed_path).open('r', encoding='ascii') as observed:
        for cycle in range(expected_cycles):
            reference = _words(expected.readline(), fields)
            actual = _words(observed.readline(), fields)
            for (name, width), ref_word, actual_word in zip(fields, reference, actual):
                value, mask = _known(ref_word, width)
                result, result_mask = _known(actual_word, width)
                defined_bits += mask.bit_count()
                if first is None and ((result_mask & mask) != mask or ((result ^ value) & mask)):
                    first = {'cycle': cycle, 'port': name, 'expected': ref_word,
                             'known_mask': mask, 'actual': actual_word}
        if expected.read(1) or observed.read(1):
            raise ValueError('unexpected data after the complete native case')
    report = {'passed': first is None, 'cycles': expected_cycles,
              'full_case_completed': True, 'defined_bits_compared': defined_bits}
    if first is not None:
        report['mismatch'] = first
    return report
