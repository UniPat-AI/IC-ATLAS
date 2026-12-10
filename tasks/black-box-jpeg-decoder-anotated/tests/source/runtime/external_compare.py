"""Private full-width comparison at each external-response sampling phase.

Only bits undefined by the reference are excluded. No valid, enable, reset,
transaction, or memory-operation condition can exclude a defined output bit.
"""

def _bits(value, width, label):
    if type(value) is int and 0 <= value < (1 << width):
        return format(value, f'0{width}b')
    if isinstance(value, str):
        value = value.lower()
        if len(value) == width and not (set(value) - set('01xz')):
            return value
    raise ValueError(f'{label} must be a full-width four-state word or fitting integer')


def compare_sample(observed, reference, output_widths):
    """Return the first defined-bit difference, or None; require all outputs."""
    if set(observed) != set(output_widths) or set(reference) != set(output_widths):
        raise ValueError('sample must contain every output exactly once')
    for port, width in output_widths.items():
        if type(width) is not int or width < 1:
            raise ValueError('output width must be a positive integer')
        actual = _bits(observed[port], width, port)
        expected = _bits(reference[port], width, port)
        for position, (a, e) in enumerate(zip(actual, expected)):
            if e in '01' and a != e:
                return {'port': port, 'bit': width-position-1,
                        'expected': e, 'observed': a}
    return None


def defined_bits(reference, output_widths):
    """Count defined reference bits without masking by any DUT output."""
    if set(reference) != set(output_widths):
        raise ValueError('reference sample must contain every output exactly once')
    return sum(bit in '01' for port, width in output_widths.items()
               for bit in _bits(reference[port], width, port))
