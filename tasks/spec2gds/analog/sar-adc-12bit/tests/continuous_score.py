"""Exact oracle ratios and their uncapped weighted product; no numerical score band."""
import hashlib
import math
from fractions import Fraction
from pathlib import Path


# Per-axis reward exponents: reward = prod(ratio ** exponent).
# The axis that defines this circuit has exponent 1; area and power have 1/2.
AXIS_EXPONENTS = {
    'area': 0.5,
    'power': 0.5,
    'boundary_error': 1.0,
    'process_corner_shift': 1.0,
}


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def transform(value, kind):
    if not finite(value):
        return None
    if kind == 'identity':
        return value
    if kind == 'magnitude':
        return abs(value)
    if kind == 'db20':
        try:
            result = 10.0 ** (value / 20.0)
        except OverflowError:
            return None
        return result if finite(result) and result > 0 else None
    raise ValueError('Unknown measurement transform: ' + str(kind))


def normalized_axis(candidate, oracle, direction, relative=0.0, absolute=0.0, *, domain='positive', resolution=None):
    """Return c/o, o/c, or min(c/o,o/c); legacy band arguments add no credit.

    Invalid candidate measurements earn zero. A nonnegative lower error axis
    requires an independently declared positive resolution delta and returns
    (oracle+delta)/(candidate+delta). Positive-domain axes use no delta. A ratio
    beyond the finite numeric range is an error, never a cap.
    """
    if (direction not in ('higher', 'lower', 'target') or domain not in ('positive', 'nonnegative') or not finite(relative)
            or relative < 0 or not finite(absolute) or absolute < 0):
        raise ValueError('Invalid ratio direction or legacy band arguments')
    if domain == 'nonnegative':
        if direction != 'lower' or not finite(resolution) or resolution <= 0:
            raise ValueError('A nonnegative lower error axis requires a finite positive declared resolution')
        if not finite(oracle) or oracle < 0:
            raise ValueError('A finite nonnegative measured oracle reference is required')
        if not finite(candidate) or candidate < 0:
            return 0.0
        try:
            # Exact sums avoid intermediate overflow and preserve self-ratio 1.
            result = float((Fraction(oracle) + Fraction(resolution)) /
                           (Fraction(candidate) + Fraction(resolution)))
        except OverflowError as error:
            raise ValueError('The resolution-adjusted axis ratio is outside the finite numeric range') from error
        if not finite(result) or result < 0:
            raise ValueError('The resolution-adjusted axis ratio is outside the finite numeric range')
        return result
    if resolution is not None:
        raise ValueError('Positive-domain axes do not use an error resolution offset')
    if not finite(oracle) or oracle <= 0:
        raise ValueError('A finite positive measured oracle reference is required')
    if not finite(candidate) or candidate <= 0:
        return 0.0
    if direction == 'higher':
        result = candidate / oracle
    elif direction == 'lower':
        result = oracle / candidate
    else:
        # The selected quotient is <=1; do not evaluate an overflowing inverse.
        result = candidate / oracle if candidate <= oracle else oracle / candidate
    if not finite(result) or result < 0:
        raise ValueError('The exact axis ratio is outside the finite numeric range')
    return result


def combine(legal, qualified, axes):
    """Return 0 on an explicit qualification failure, otherwise the weighted product score.

    Each ratio is raised to its AXIS_EXPONENTS entry and the product is taken as
    exp(sum(w * log r)). The final reward must remain finite. No axis or total
    reward is clipped at one.
    """
    if legal is False:
        return 0.0
    if legal is not True:
        raise ValueError('Physical qualification did not provide an explicit verdict')
    if qualified is False:
        return 0.0
    if qualified is not True:
        raise ValueError('Functional qualification did not provide an explicit verdict')
    if not isinstance(axes, dict) or not axes:
        raise ValueError('A nonempty, fixed axis set is required')
    if set(axes) != set(AXIS_EXPONENTS):
        raise ValueError('Scored axes differ from the declared axis exponents')
    if any(not finite(value) or value < 0 for value in axes.values()):
        raise ValueError('Axis ratios must be finite and nonnegative')
    if any(value == 0 for value in axes.values()):
        return 0.0
    try:
        reward = weighted_product(axes)
    except OverflowError as error:
        raise ValueError('The uncapped product reward is outside the finite numeric range') from error
    if not finite(reward):
        raise ValueError('The uncapped product reward is outside the finite numeric range')
    return reward


def weighted_product(axes):
    """prod(ratio ** AXIS_EXPONENTS[axis]) over exactly the declared axes, all ratios > 0."""
    if set(axes) != set(AXIS_EXPONENTS):
        raise ValueError('Scored axes differ from the declared axis exponents')
    return math.exp(math.fsum(AXIS_EXPONENTS[axis] * math.log(value) for axis, value in axes.items()))


def _gds_identity(path):
    """Keep every GDS byte except the two standard date-record payloads.

    This checks record framing and library/structure boundaries. It does not
    replace native physical qualification or prove that different geometry is
    equivalent. Paths, library names, element order, labels and all coordinates
    remain significant.
    """
    raw = Path(path).read_bytes()
    normalized = bytearray(raw)
    position, dates, in_structure, saw_library, ended = 0, [], False, False, False
    if len(raw) < 6 or raw[:4] != b'\x00\x06\x00\x02':
        raise ValueError('GDS identity requires a framed HEADER record')
    while position < len(raw):
        if position + 4 > len(raw):
            raise ValueError('Truncated GDS record header')
        length = int.from_bytes(raw[position:position + 2], 'big')
        kind, datatype = raw[position + 2:position + 4]
        if length < 4 or length % 2 or position + length > len(raw) or ended:
            raise ValueError('Invalid GDS record framing')
        if kind in (0x01, 0x05):
            if length != 28 or datatype != 2:
                raise ValueError('Malformed GDS date record')
            if kind == 0x01:
                if saw_library or position != 6:
                    raise ValueError('Invalid GDS BGNLIB boundary')
                saw_library = True
            else:
                if not saw_library or in_structure:
                    raise ValueError('Invalid GDS BGNSTR boundary')
                in_structure = True
            normalized[position + 4:position + length] = b'\x00' * 24
            dates.append({'offset': position, 'record_type': kind})
        elif kind == 0x07:
            if not in_structure or length != 4 or datatype != 0:
                raise ValueError('Invalid GDS ENDSTR boundary')
            in_structure = False
        elif kind == 0x04:
            if not saw_library or in_structure or length != 4 or datatype != 0:
                raise ValueError('Invalid GDS ENDLIB boundary')
            ended = True
        position += length
    if not ended or not saw_library or in_structure:
        raise ValueError('Incomplete GDS library boundaries')
    return {'raw_sha256': hashlib.sha256(raw).hexdigest(),
            'timestamp_normalized_sha256': hashlib.sha256(normalized).hexdigest(),
            'byte_count': len(raw), 'ignored_date_records': dates}, bytes(normalized)


def gds_content_identity(candidate, oracle):
    """Return a strict timestamp-only identity proof, or None for different bytes.

    A caller may reuse one *qualified actual oracle measurement* only after the
    candidate passes native physical checks. Oracle measurement completion,
    function and every reference axis must still be validated independently.
    """
    try:
        candidate_record, candidate_bytes = _gds_identity(candidate)
        oracle_record, oracle_bytes = _gds_identity(oracle)
    except ValueError:
        # This is an optional measurement-reuse proof, not another physical
        # acceptance gate. Native-accepted encodings outside this strict parser
        # (for example padding) fall back to two independently qualified runs.
        return None
    if candidate_bytes != oracle_bytes:
        return None
    return {'schema': 'ams.spec-gds.timestamp-only-content-identity.v1',
            'identity': True, 'candidate': candidate_record, 'oracle': oracle_record,
            'ignored_fields': 'BGNLIB and BGNSTR standard creation/modification timestamps only',
            'all_other_bytes_identical': True,
            'does_not_replace_physical_or_oracle_measurement_qualification': True}
