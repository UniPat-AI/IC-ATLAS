"""Bounded, sampled AC qualification; no principal-phase margin shortcut.

The production fixture supplies 901 complex H=vout/vid samples (1 Hz..1 GHz).
This is a finite-band phase-margin test, not a proof of arbitrary closed-loop
pole locations. Keep this file identical in the public netlist helper.
"""
import hashlib
import math
from pathlib import Path


GRID_REL_TOL = 2e-6
BRANCH_TIE_DEGREES = 1e-7
MAX_RESPONSE_BYTES = 1024 * 1024


def analyze_response(rows, *, points_per_decade=100):
    """Return functional verdict and every interpolated unity crossing.

    Bad/missing exported data raises ValueError. A complete but unqualified
    response instead returns stability_valid=0, preserving functional-failure
    scoring. The explicit grid argument is for isolated precision controls;
    the production runner always uses the fixed default.
    """
    if not isinstance(points_per_decade, int) or not 1 <= points_per_decade <= 1000:
        raise ValueError('invalid AC grid specification')
    expected_rows = 9 * points_per_decade + 1
    if len(rows) != expected_rows:
        raise ValueError(f'AC response has {len(rows)} rows; expected {expected_rows}')
    frequencies, gains_db, principal = [], [], []
    zero_rows = []
    for i, row in enumerate(rows):
        if len(row) != 3 or not all(math.isfinite(v) for v in row):
            raise ValueError(f'AC response row {i} needs finite frequency/re/im')
        frequency, real, imag = row
        expected = 10.0 ** (i / points_per_decade)
        if frequency <= 0 or abs(frequency / expected - 1) > GRID_REL_TOL:
            raise ValueError(f'AC response row {i} differs from the prescribed grid')
        if frequencies and frequency <= frequencies[-1]:
            raise ValueError('AC response frequency must increase strictly')
        magnitude = math.hypot(real, imag)
        if not math.isfinite(magnitude):
            raise ValueError(f'AC response magnitude is not finite at row {i}')
        frequencies.append(frequency)
        if magnitude == 0:
            zero_rows.append(i)
        gains_db.append(20 * math.log10(magnitude) if magnitude else None)
        principal.append(math.degrees(math.atan2(imag, real)))

    result = {
        'schema': 'ams.opamp-ac-stability.v1',
        'rows': len(rows), 'points_per_decade': points_per_decade,
        'start_hz': frequencies[0], 'stop_hz': frequencies[-1],
        'interpolation': 'linear frequency and continuous phase versus gain dB',
        'phase_branch_tie_degrees': BRANCH_TIE_DEGREES,
        'crossings': [], 'issues': [],
        'metrics': {'ugf': 0.0, 'phase_margin': 0.0, 'stability_valid': 0.0},
    }
    issues = result['issues']
    if zero_rows:
        issues.append('zero complex response has undefined phase')
        result['zero_response_rows'] = zero_rows
        return result

    # Establish the noninverting low-frequency branch, then unwrap in sweep
    # order. Do not reduce the accumulated phase modulo 360 at a crossing.
    if rows[0][1] <= 0:
        issues.append('1 Hz response must have positive real part')
    if gains_db[0] <= 0:
        issues.append('1 Hz gain must be strictly above unity')
    if gains_db[-1] >= 0:
        issues.append('1 GHz gain must be strictly below unity')
    unwrapped = [principal[0]]
    ambiguous_edges = []
    for i in range(1, len(rows)):
        raw_delta = principal[i] - principal[i - 1]
        if abs(abs(raw_delta) - 180) <= BRANCH_TIE_DEGREES:
            ambiguous_edges.append([i - 1, i])
        delta = (raw_delta + 180) % 360 - 180
        unwrapped.append(unwrapped[-1] + delta)
    if ambiguous_edges:
        issues.append('adjacent phase samples have an ambiguous 180 degree branch')
        result['ambiguous_phase_edges'] = ambiguous_edges
    result['continuous_phase_start_degrees'] = unwrapped[0]
    result['continuous_phase_stop_degrees'] = unwrapped[-1]

    crossings = result['crossings']

    def add_crossing(left, right, weight, direction):
        frequency = frequencies[left] + weight * (frequencies[right] - frequencies[left])
        phase = unwrapped[left] + weight * (unwrapped[right] - unwrapped[left])
        crossings.append({
            'left_index': left, 'right_index': right, 'direction': direction,
            'frequency_hz': frequency, 'phase_degrees': phase,
            'phase_margin_degrees': 180 + phase,
        })

    # Every strict crossing, in both directions. Exact sampled unity is handled
    # separately so that it is counted once, never silently omitted or doubled.
    for i in range(len(rows) - 1):
        left, right = gains_db[i], gains_db[i + 1]
        if (left > 0 > right) or (left < 0 < right):
            add_crossing(i, i + 1, -left / (right - left),
                         'down' if left > right else 'up')
    zero_gain_indices = [i for i, gain in enumerate(gains_db) if gain == 0]
    for i in zero_gain_indices:
        if i == 0 or i == len(rows) - 1:
            issues.append(f'unity at sweep endpoint {i} is not bracketed')
        elif gains_db[i - 1] == 0 or gains_db[i + 1] == 0:
            issues.append(f'unity plateau at row {i} is ambiguous')
        elif gains_db[i - 1] * gains_db[i + 1] >= 0:
            issues.append(f'tangential unity contact at row {i} is ambiguous')
        else:
            add_crossing(i, i, 0.0, 'down' if gains_db[i - 1] > 0 else 'up')
    crossings.sort(key=lambda value: value['frequency_hz'])
    downward = [crossing for crossing in crossings if crossing['direction'] == 'down']
    if not downward:
        issues.append('no bracketed downward unity crossing')
    else:
        result['metrics']['ugf'] = downward[0]['frequency_hz']
    if crossings:
        margins = [crossing['phase_margin_degrees'] for crossing in crossings]
        result['metrics']['phase_margin'] = min(margins)
        for number, margin in enumerate(margins):
            if not 0 < margin <= 180:
                issues.append(f'unity crossing {number} margin is outside (0,180] degrees')
    result['metrics']['stability_valid'] = float(not issues)
    return result


def qualify_file(path, *, points_per_decade=100):
    """Parse the fixed three-column wrdata export and bind its exact bytes."""
    path = Path(path)
    if path.stat().st_size > MAX_RESPONSE_BYTES:
        raise ValueError('AC response exceeds the bounded export size')
    data = path.read_bytes()
    try:
        rows = [tuple(float(value) for value in line.split())
                for line in data.decode('ascii').splitlines() if line.strip()]
    except (UnicodeError, ValueError) as error:
        raise ValueError('malformed AC response export') from error
    result = analyze_response(rows, points_per_decade=points_per_decade)
    result['response_sha256'] = hashlib.sha256(data).hexdigest()
    result['response_bytes'] = len(data)
    return result
