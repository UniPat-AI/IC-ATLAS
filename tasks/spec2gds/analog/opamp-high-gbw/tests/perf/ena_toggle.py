"""Enable-toggle response from the exported ena_toggle waveform.

The deck holds a unity-gain follower at vinp = 1.65 V, the operating common mode
of the other fixtures, with its load returned to 1.95 V so that the enabled and
disabled output levels differ. Above vinp the amplifier sinks the load current, so
an output pull-down left conducting after disable stays visible on vout: its
current never reaches the avdd measurement, unlike that of an output device on avdd.

ena is low until 2 us, high until 42 us and low until 82 us; the deck exports time,
v(vout) and the avdd source current. Times count from the 50 % point of the ena
edge. A settled level is the mean of vout over a fixed late window of that ena
state, and a time ends at the last entry into +-10 mV of that level, so any disabled
output level (high impedance on the load, or clamped) can count as off.

Complete data always gives finite values, so an amplifier that never turns on,
never turns off or never settles is a functional failure: its time is the whole
observed ena interval, beyond every gate limit. Only malformed data raises
ValueError, a grading exception like any other missing required measurement.
"""
import math
from pathlib import Path

ENA_RISE_S = 2.005e-6
ENA_FALL_S = 42.005e-6
END_S = 82e-6
ON_WINDOW_S = (35e-6, 41e-6)
OFF_WINDOW_S = (72e-6, 82e-6)
VINP_V = 1.65
SETTLE_BAND_V = 0.010
# A settled output within this distance of vinp is following it. Enabled it must
# be (a dead output sits at a rail or near the load reference); disabled it
# must not be (an output stage left driving by stored charge has not turned off).
FOLLOW_TOLERANCE_V = 0.1
MIN_ROWS = 10
MAX_RESPONSE_BYTES = 16 * 1024 * 1024


def _at(rows, column, t):
    for a, b in zip(rows, rows[1:]):
        if a[0] <= t <= b[0] and b[0] > a[0]:
            return a[column] + (b[column] - a[column]) * (t - a[0]) / (b[0] - a[0])
    raise ValueError('ena_toggle response does not cover t=' + format(t, 'g'))


def _mean(rows, column, window):
    """Time-weighted mean of the linearly interpolated column over the window."""
    begin, end = window
    inside = [(begin, _at(rows, column, begin))]
    inside += [(r[0], r[column]) for r in rows if begin < r[0] < end]
    inside.append((end, _at(rows, column, end)))
    area = math.fsum((b[0] - a[0]) * (a[1] + b[1]) / 2 for a, b in zip(inside, inside[1:]))
    return area / (end - begin)


def _last_entry(rows, level, start, stop):
    """Last entry into level +- band within [start, stop]; None if outside the band at stop."""
    region = [r for r in rows if start <= r[0] <= stop]
    error = [abs(r[1] - level) for r in region]
    outside = [i for i, e in enumerate(error) if e > SETTLE_BAND_V]
    if not outside:
        return start
    last = outside[-1]
    if last == len(region) - 1:
        return None
    weight = (error[last] - SETTLE_BAND_V) / (error[last] - error[last + 1])
    return region[last][0] + weight * (region[last + 1][0] - region[last][0])


def reduce_rows(rows):
    """rows: (time_s, vout_v, iavdd_a), the current positive out of the avdd source."""
    if len(rows) < MIN_ROWS:
        raise ValueError(f'ena_toggle response has only {len(rows)} rows')
    for row in rows:
        if len(row) != 3 or not all(math.isfinite(value) for value in row):
            raise ValueError('ena_toggle response needs finite time/vout/iavdd rows')
    if rows[0][0] > 1e-12 or abs(rows[-1][0] - END_S) > END_S * 2e-6:
        raise ValueError('ena_toggle response does not span the transient')
    if any(a[0] > b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError('ena_toggle response time must not decrease')
    vout_on = _mean(rows, 1, ON_WINDOW_S)
    vout_off = _mean(rows, 1, OFF_WINDOW_S)
    on_entry = _last_entry(rows, vout_on, ENA_RISE_S, ON_WINDOW_S[1])
    off_entry = _last_entry(rows, vout_off, ENA_FALL_S, END_S)
    if abs(vout_on - VINP_V) > FOLLOW_TOLERANCE_V:
        on_status = 'not_following'
    else:
        on_status = 'not_settled' if on_entry is None else 'settled'
    if abs(vout_off - vout_on) <= SETTLE_BAND_V:
        off_status = 'no_level_change'
    elif abs(vout_off - VINP_V) <= FOLLOW_TOLERANCE_V:
        off_status = 'still_following'
    else:
        off_status = 'not_settled' if off_entry is None else 'settled'
    return {'schema': 'ams.opamp-ena-toggle.v1', 'rows': len(rows),
            'on_status': on_status, 'off_status': off_status,
            'metrics': {
                'turn_on_s': on_entry - ENA_RISE_S if on_status == 'settled' else ENA_FALL_S - ENA_RISE_S,
                'turn_off_s': off_entry - ENA_FALL_S if off_status == 'settled' else END_S - ENA_FALL_S,
                'iavdd_off_a': _mean(rows, 2, OFF_WINDOW_S),
                'iavdd_on_a': _mean(rows, 2, ON_WINDOW_S),
                'vout_on_v': vout_on, 'vout_off_v': vout_off}}


def reduce_file(path):
    path = Path(path)
    if path.stat().st_size > MAX_RESPONSE_BYTES:
        raise ValueError('ena_toggle response exceeds its size limit')
    return reduce_rows([[float(value) for value in line.split()]
                        for line in path.read_text().splitlines() if line.strip()])
