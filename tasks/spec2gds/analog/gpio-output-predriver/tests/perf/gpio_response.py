"""Observe the four declared GPIO responses from one complete native trace.

No simulation, resampling, smoothing or threshold tolerance is introduced here.
Absent responses are functional failures; unavailable waveform data are errors.
"""
import hashlib
import math
from pathlib import Path


TRACE_FILE = 'gpio_response.data'
THRESHOLD = 2.5
STOP = 1e-6
EPOCHS = (
    ('rise', 200e-9, 400e-9, -1, ''),
    ('fall', 400e-9, 600e-9, 1, ''),
    ('rise', 600e-9, 800e-9, -1, '_slow'),
    ('fall', 800e-9, STOP, 1, '_slow'),
)


def read_trace(path):
    """Read wr_singlescale columns time, OUT, PU_H_N[3], PD_H[4]."""
    rows = []
    with Path(path).open() as stream:
        for number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            fields = line.split()
            if len(fields) != 4:
                raise ValueError(f'GPIO trace line {number}: expected exactly four columns')
            row = tuple(float(field) for field in fields)
            if not all(math.isfinite(value) for value in row):
                raise ValueError(f'GPIO trace line {number}: nonfinite sample')
            if rows and row[0] < rows[-1][0]:
                raise ValueError(f'GPIO trace line {number}: decreasing time')
            rows.append(row)
    if len(rows) < 10 or rows[0][0] != 0.0 or not STOP <= rows[-1][0] <= STOP + 1e-16:
        raise ValueError('GPIO trace requires at least ten samples covering 0..1 us')
    return rows


def value_at(rows, column, time):
    """Piecewise linear interpolation; use the last sample at duplicate times."""
    for index in range(len(rows) - 1, -1, -1):
        left = rows[index]
        if left[0] <= time:
            if left[0] == time:
                return left[column]
            if index + 1 == len(rows):
                break
            right = rows[index + 1]
            return left[column] + (right[column] - left[column]) * (time - left[0]) / (right[0] - left[0])
    raise ValueError('GPIO interpolation outside observed interval')


def crossings(rows, column, threshold):
    """Count changes between strict sides, excluding tangency at the threshold.

    A threshold plateau that eventually crosses is timed at its first arrival.
    A plateau that returns to the same side is not an edge. A signal stuck at
    threshold has no edge and cannot satisfy the strict response endpoint states.
    """
    events = []
    previous = None
    plateau_start = None
    for row in rows:
        time, value = row[0], row[column] - threshold
        side = (value > 0) - (value < 0)
        if not side:
            if previous is not None and plateau_start is None:
                plateau_start = time
            continue
        if previous is not None and side != previous[2]:
            old_time, old_value, _ = previous
            crossing = plateau_start if plateau_start is not None else old_time - old_value * (time - old_time) / (value - old_value)
            events.append((crossing, side))
        previous = (time, value, side)
        plateau_start = None
    return events


def overlap_duration(rows, begin, end):
    """Exact duration of PU3<2.5 and PD4>2.5 on the linear sampled trace."""
    duration = 0.0
    for left, right in zip(rows, rows[1:]):
        lo, hi = max(begin, left[0]), min(end, right[0])
        if hi <= lo:
            continue
        step = right[0] - left[0]
        splits = [lo, hi]
        for column in (2, 3):
            a, b = left[column] - THRESHOLD, right[column] - THRESHOLD
            if a * b < 0:
                crossing = left[0] - a * step / (b - a)
                if lo < crossing < hi:
                    splits.append(crossing)
        splits = sorted(set(splits))
        for a, b in zip(splits, splits[1:]):
            fraction = ((a + b) / 2 - left[0]) / step
            pu = left[2] + fraction * (right[2] - left[2])
            pd = left[3] + fraction * (right[3] - left[3])
            if pu < THRESHOLD and pd > THRESHOLD:
                duration += b - a
    return duration


def extrema(rows, column, begin, end, reducer):
    values = [value_at(rows, column, begin), value_at(rows, column, end)]
    values.extend(row[column] for row in rows if begin <= row[0] <= end)
    return reducer(values)


def observe(path):
    rows = read_trace(path)
    events = {column: crossings(rows, column, 0.9 if column == 1 else THRESHOLD)
              for column in (1, 2, 3)}
    values = {}
    issues = []
    responses = []
    for edge, begin, end, direction, suffix in EPOCHS:
        label = edge + (suffix or '_fast')
        response = {'name': label, 'window_s': [begin, end], 'issues': []}
        # The fixture edge occupies [begin, begin+1 ns]. No other OUT crossing
        # is permitted before the next commanded input edge.
        inputs = [(time, side) for time, side in events[1] if begin <= time < end]
        if len(inputs) != 1 or inputs[0][1] != -direction or not begin < inputs[0][0] < begin + 1e-9:
            response['issues'].append('missing, repeated or misplaced OUT trigger')
        else:
            trigger = inputs[0][0]
            response['trigger_s'] = trigger
            for column, key in ((2, 'td_rise_pu' if edge == 'rise' else 'td_fall_puoff'),
                                (3, 'td_rise_pdoff' if edge == 'rise' else 'td_fall_pd')):
                key += suffix
                targets = [(time, side) for time, side in events[column] if begin <= time < end]
                # Require the old state at the input threshold and the new state
                # at the response deadline; equality at 2.5 V is not a state.
                before = value_at(rows, column, trigger) - THRESHOLD
                after = value_at(rows, column, end) - THRESHOLD
                if before * direction >= 0 or after * direction <= 0:
                    response['issues'].append(key + ': invalid pre/post state')
                if len(targets) != 1 or targets[0][1] != direction:
                    response['issues'].append(key + ': missing or repeated response edge')
                    continue
                delay = targets[0][0] - trigger
                if delay <= 0:
                    response['issues'].append(key + ': response does not follow trigger')
                    continue
                values[key] = delay
            on = ('td_rise_pu' if edge == 'rise' else 'td_fall_pd') + suffix
            off = ('td_rise_pdoff' if edge == 'rise' else 'td_fall_puoff') + suffix
            if on in values and off in values:
                values['bbm_' + edge + suffix] = values[on] - values[off]
        responses.append(response)
        issues.extend(label + ': ' + issue for issue in response['issues'])
    values['responses_ok'] = float(not issues)
    values['strong_overlap_s'] = overlap_duration(rows, EPOCHS[0][1], STOP)
    for key, column, begin, end, reducer in (
        ('vpu3_on_max_slow', 2, 700e-9, 800e-9, max),
        ('vpd4_off_max_slow', 3, 700e-9, 800e-9, max),
        ('vpu3_off_min_slow', 2, 900e-9, STOP, min),
        ('vpd4_on_min_slow', 3, 900e-9, STOP, min),
    ):
        values[key] = extrema(rows, column, begin, end, reducer)
    if 'td_rise_pu_slow' in values and 'td_rise_pu' in values:
        values['slow_added_delay'] = values['td_rise_pu_slow'] - values['td_rise_pu']
    # Derived from the edges measured above; no new data. turn_on_delay (scored)
    # is the slower of the two fast-mode strong-driver turn-on responses. The
    # gated slow-mode ratios compare each slow turn-on with its fast-mode
    # counterpart. Every delay stored above is strictly positive, so each
    # quotient is finite; any value whose operand is undefined is omitted and
    # its gate fails as a functional result.
    if 'td_rise_pu' in values and 'td_fall_pd' in values:
        values['turn_on_delay'] = max(values['td_rise_pu'], values['td_fall_pd'])
    for name, slow, fast in (('slow_rise_ratio', 'td_rise_pu_slow', 'td_rise_pu'),
                             ('slow_fall_ratio', 'td_fall_pd_slow', 'td_fall_pd')):
        if slow in values and fast in values and values[fast] > 0:
            ratio = values[slow] / values[fast]
            if math.isfinite(ratio):
                values[name] = ratio
    return {'schema': 'ams.gpio-response.v1', 'trace_sha256': hashlib.sha256(Path(path).read_bytes()).hexdigest(),
            'samples': len(rows), 'observed_interval_s': [rows[0][0], rows[-1][0]],
            'metrics': values, 'responses': responses, 'issues': issues}
