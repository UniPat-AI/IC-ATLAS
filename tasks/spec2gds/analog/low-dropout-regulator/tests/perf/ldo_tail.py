"""External output extrema in the declared load/no-load steady window.

This reducer adds no circuit assumptions. Functional voltage/peak-to-peak
limits remain explicit in perf_spec.txt; malformed or incomplete traces fail
measurement validity instead of producing a functional verdict.
"""
import math

WINDOW_START_S = 45e-6
WINDOW_STOP_S = 50e-6
ENDPOINT_TOLERANCE_S = 1e-12


def output_tail_stats(rows):
    """Reduce piecewise-linear saved Vout over the inclusive 45–50 us tail."""
    if (len(rows) < 2 or any(len(row) != 3 or not all(math.isfinite(x) for x in row)
                             for row in rows)
            or any(a[0] >= b[0] for a, b in zip(rows, rows[1:]))):
        raise ValueError('Invalid output tail trace')
    if (rows[0][0] > WINDOW_START_S
            or abs(rows[-1][0] - WINDOW_STOP_S) > ENDPOINT_TOLERANCE_S):
        raise ValueError('Output trace does not cover the complete 45–50 us tail')
    actual = [row for row in rows if WINDOW_START_S <= row[0]
              <= WINDOW_STOP_S + ENDPOINT_TOLERANCE_S]
    if len(actual) < 2:
        raise ValueError('Too few actual samples in the output tail')

    def boundary(target):
        for row in rows:
            if row[0] == target:
                return row[1]
        for a, b in zip(rows, rows[1:]):
            if a[0] < target < b[0]:
                fraction = (target - a[0]) / (b[0] - a[0])
                return a[1] + fraction * (b[1] - a[1])
        # The native saved endpoint can differ by floating-point roundoff;
        # only the already declared 1 ps endpoint tolerance is used here.
        if target == WINDOW_STOP_S and abs(rows[-1][0] - target) <= ENDPOINT_TOLERANCE_S:
            return rows[-1][1]
        raise ValueError('Output trace does not bracket a tail boundary')

    values = [boundary(WINDOW_START_S), boundary(WINDOW_STOP_S)]
    values.extend(row[1] for row in actual if row[0] <= WINDOW_STOP_S)
    low, high = min(values), max(values)
    if not math.isfinite(high - low):
        raise ValueError('Nonfinite output tail peak-to-peak')
    return {'window_s': [WINDOW_START_S, WINDOW_STOP_S],
            'actual_tail_samples': len(actual),
            'minimum_v': low, 'maximum_v': high, 'pp_v': high - low,
            'interpolation': 'piecewise-linear saved output voltage; inclusive endpoints',
            'endpoint_tolerance_s': ENDPOINT_TOLERANCE_S,
            'scope': 'external ldo_out only; no internal-node or reference-topology constraint'}


def output_tail_metrics(traces):
    """Publish the same fixed six scalar gates for both task contracts."""
    values = {}
    for leg, prefix in [('load', 'vout_100ma'), ('noload', 'vout_noload')]:
        tail = traces[leg]['output_tail']
        for suffix, field in [('min', 'minimum_v'), ('max', 'maximum_v'), ('pp', 'pp_v')]:
            values[prefix + '_' + suffix] = tail[field]
    return values
