"""Check the observable POR sequence without matching oracle event times."""
import math
from pathlib import Path


def read_trace(path, columns, endpoint):
    rows = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        try:
            row = [float(value) for value in line.split()]
        except ValueError as error:
            raise ValueError(f'{path}: nonnumeric trace') from error
        if len(row) != columns or not all(math.isfinite(x) for x in row):
            raise ValueError(f'{path}: invalid trace row')
        rows.append(row)
    if len(rows) < 10 or abs(rows[0][0]) > 1e-12:
        raise ValueError(f'{path}: missing transient beginning')
    if abs(rows[-1][0] - endpoint) > 1e-10 * endpoint:
        raise ValueError(f'{path}: incomplete transient endpoint')
    if any(a[0] > b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError(f'{path}: nonmonotonic time')
    return rows


def por_function(path):
    """4 ms TT supply ramp/brownout bench, 1.8 V active-low digital output."""
    rows = read_trace(path, 3, 0.004)
    edges = []
    for a, b in zip(rows, rows[1:]):
        if a[1] > 0.9 >= b[1] or a[1] < 0.9 <= b[1]:
            time = a[0] + (b[0] - a[0]) * (0.9 - a[1]) / (b[1] - a[1])
            edges.append(('fall' if b[1] < a[1] else 'rise', time))
    reasons = []
    if [e[0] for e in edges] != ['fall', 'rise', 'fall', 'rise']:
        reasons.append('Expected exactly two complete active-low reset pulses')
    else:
        a, b, c, d = [e[1] for e in edges]
        if not 2.71 / 3.3 * 0.002 < a < b < 0.0025:
            reasons.append('Startup reset is missing or out of the startup interval')
        if not 0.0032001 < c < d < 0.004:
            reasons.append('Recovery reset must assert after the supply recovers and release before 4 ms')
        for label, start, stop in [('startup', a, b), ('recovery', c, d)]:
            if not 50e-6 <= stop - start <= 300e-6:
                reasons.append(f'{label}: invalid reset duration')
            low = [r[1] for r in rows if start + 1e-6 <= r[0] <= stop - 1e-6]
            if not low or max(low) > 0.36 or min(low) < -0.18:
                reasons.append(f'{label}: reset does not hold a valid low level')
    for label, start, stop in [('between_pulses', 0.0025, 0.0032), ('final', 0.00395, 0.004)]:
        high = [r[1] for r in rows if start <= r[0] <= stop]
        if not high or min(high) < 1.44 or max(high) > 1.98:
            reasons.append(f'{label}: output does not hold a valid released level')
    return {'passed': not reasons, 'reasons': reasons,
            'edges_seconds': [{'direction': a, 'seconds': b} for a, b in edges],
            'samples': len(rows), 'endpoint_seconds': rows[-1][0]}


def _crossings(rows, signal, start=0.0):
    """Interpolate the zero of a sampled signal; equality belongs to arrival."""
    edges = []
    for left, right in zip(rows, rows[1:]):
        old, new = signal(left), signal(right)
        if old > 0 >= new or old < 0 <= new:
            fraction = -old / (new - old)
            at = left[0] + (right[0] - left[0]) * fraction
            if at >= start:
                edges.append({'direction': 'fall' if new < old else 'rise',
                              'seconds': at,
                              'values': [a + (b - a) * fraction for a, b in zip(left, right)]})
    return edges


def _edge_summary(edges):
    return [{'direction': edge['direction'], 'seconds': edge['seconds']} for edge in edges]


def _level(rows, column, start, stop, lower, upper, reasons, label, relative_to=None):
    samples = [row for row in rows if start <= row[0] <= stop]
    if relative_to is not None and any(row[relative_to] <= 0 for row in samples):
        reasons.append(f'{label}: nonpositive reference supply')
        return
    values = [row[column] / row[relative_to] if relative_to is not None else row[column]
              for row in samples]
    if not values or min(values) < lower or max(values) > upper:
        reasons.append(f'{label}: no samples or invalid level in [{lower}, {upper}]')


def reset_outputs_function(path):
    """All three loaded reset outputs, with the existing POR stable windows."""
    # Keep the legacy three-column trace separately for unchanged porb checks.
    rows = read_trace(path, 5, 0.004)  # time, porb, avdd, por, porb_h
    reference = _crossings(rows, lambda row: row[1] - 0.9)
    por = _crossings(rows, lambda row: row[3] - 0.9)
    avdd = [edge for edge in _crossings(rows, lambda row: row[2] - 2.71)
            if edge['direction'] == 'rise']
    reasons = []
    # Before avdd first reaches 2.71 V its rising supply is not a reset edge.
    high_domain = _crossings(rows, lambda row: row[4] - 0.5 * row[2],
                             start=avdd[0]['seconds']) if avdd else []
    expected = ['fall', 'rise', 'fall', 'rise']
    if [edge['direction'] for edge in reference] != expected:
        reasons.append('porb reference must contain exactly two complete reset pulses')
    if not avdd:
        reasons.append('Missing avdd rising crossing at 2.71 V')
    for name, edges, directions in [('por', por, ['rise', 'fall', 'rise', 'fall']),
                                    ('porb_h', high_domain, expected)]:
        if [edge['direction'] for edge in edges] != directions:
            reasons.append(f'{name}: invalid reset edge sequence')
        elif len(reference) == 4 and any(abs(a['seconds'] - b['seconds']) > 1e-6
                                         for a, b in zip(edges, reference)):
            reasons.append(f'{name}: reset edge differs from porb by more than 1 us')
    if [edge['direction'] for edge in reference] == expected:
        a, b, c, d = [edge['seconds'] for edge in reference]
        for label, start, stop in [('startup', a, b), ('recovery', c, d)]:
            _level(rows, 3, start + 1e-6, stop - 1e-6, 1.44, 1.98, reasons, f'por {label}')
            _level(rows, 4, start + 1e-6, stop - 1e-6, -0.1, 0.2, reasons,
                   f'porb_h {label} / avdd', relative_to=2)
    for label, start, stop in [('between_pulses', 0.0025, 0.0032), ('final', 0.00395, 0.004)]:
        _level(rows, 3, start, stop, -0.18, 0.36, reasons, f'por {label}')
        _level(rows, 4, start, stop, 0.8, 1.1, reasons,
               f'porb_h {label} / avdd', relative_to=2)
    return {'passed': not reasons, 'reasons': reasons,
            'por_edges_seconds': _edge_summary(por),
            'porb_h_edges_seconds': _edge_summary(high_domain),
            'samples': len(rows), 'endpoint_seconds': rows[-1][0]}


def trip_function(path):
    """The code-100 sweep must produce a full valid low/high/low waveform."""
    rows = read_trace(path, 3, 0.006)  # time, avdd, dcomp
    edges = _crossings(rows, lambda row: row[2] - 0.9, start=300e-6)
    reasons, metrics = [], {}
    if [edge['direction'] for edge in edges] != ['rise', 'fall']:
        reasons.append('Expected exactly one dcomp rise then one fall from 300 us to 6 ms')
    else:
        rise, fall = edges
        a, b = rise['seconds'], fall['seconds']
        if not 300e-6 < a < 0.003 < b < 0.006:
            reasons.append('dcomp must rise on the upward sweep and fall on the downward sweep')
        _level(rows, 2, 300e-6, a - 1e-6, -0.18, 0.36, reasons, 'dcomp initial low')
        _level(rows, 2, a + 1e-6, b - 1e-6, 1.44, 1.98, reasons, 'dcomp high')
        _level(rows, 2, b + 1e-6, 0.006, -0.18, 0.36, reasons, 'dcomp final low')
        metrics = {'otrip_r': rise['values'][1], 'otrip_f': fall['values'][1]}
    return {'passed': not reasons, 'reasons': reasons, 'metrics': metrics,
            'edges_seconds': _edge_summary(edges),
            'samples': len(rows), 'endpoint_seconds': rows[-1][0]}


def measure_traces(work, native_values):
    """Replace timing from scalar text expansion with saved-vector interpolation.

    Preserve every original native scalar for diagnosis. Missing vector events
    cannot fall back to a rounded or stale native scalar.
    """
    work = Path(work)
    function = por_function(work / 'supply_ramp_power_0.data')
    outputs = reset_outputs_function(work / 'supply_ramp_outputs.data')
    trip = trip_function(work / 'trip_otrip100_trace.data')
    rows = read_trace(work / 'supply_ramp_power_0.data', 3, 0.004)
    edges = _crossings(rows, lambda row: row[1] - 0.9)
    rises = [edge['seconds'] for edge in edges if edge['direction'] == 'rise']
    falls = [edge['seconds'] for edge in edges if edge['direction'] == 'fall']
    avdd_rises = [edge['seconds'] for edge in _crossings(rows, lambda row: row[2] - 2.71)
                  if edge['direction'] == 'rise']
    timing = {}
    if avdd_rises:
        timing['avdd_trip'] = avdd_rises[0]
    for key, times, index in [('por_assert', falls, 0), ('por_release', rises, 0),
                              ('por_assert2', falls, 1), ('por_release2', rises, 1)]:
        if len(times) > index:
            timing[key] = times[index]
    if falls and avdd_rises:
        timing['assert_delay'] = falls[0] - avdd_rises[0]
    if falls and rises:
        timing['reset_window'] = rises[0] - falls[0]
    if len(falls) > 1 and len(rises) > 1:
        timing['glitch_window'] = rises[1] - falls[1]
    values = dict(native_values)
    for key in ('avdd_trip', 'por_assert', 'por_release', 'por_assert2', 'por_release2',
                'assert_delay', 'reset_window', 'glitch_window'):
        values.pop('supply_ramp_power.' + key, None)
    for key in ('otrip_r', 'otrip_f'):
        values.pop('trip_otrip100.' + key, None)
    values.update({'supply_ramp_power.' + key: value for key, value in timing.items()})
    values.update({'trip_otrip100.' + key: value for key, value in trip['metrics'].items()})
    values['supply_ramp_power.sequence_ok'] = int(function['passed'])
    values['supply_ramp_power.outputs_ok'] = int(outputs['passed'])
    values['trip_otrip100.sequence_ok'] = int(trip['passed'])
    record = {'function': function, 'reset_outputs_function': outputs, 'trip_function': trip,
              'legacy_native_metrics': dict(native_values),
              'timing_measurement': 'Piecewise-linear crossings of 17-digit saved vectors; no scalar text-expansion subtraction'}
    return record, values
