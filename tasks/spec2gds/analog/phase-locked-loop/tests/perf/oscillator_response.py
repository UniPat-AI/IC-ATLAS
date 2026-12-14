"""Public external-output predicates, evaluated on the retained native trace.

This qualifies finite output responses at each independent point. For the
open-loop points the window starts at 150 ns and stops at the point's own
transient endpoint. Each closed-loop lock point instead uses its contracted
late window, and its complete late-window periods also give the lock-stability
spread. The native table only needs to start at or before the window start.
These predicates are not a jitter or tighter-solver accuracy test; period CV
and alternate averages are diagnostics.
"""
import hashlib
import math
from bisect import bisect_right
from pathlib import Path
import statistics

START = 150e-9
STOP = 500e-9
CROSSING = 0.9
LOW = 0.36
HIGH = 1.44
MIN_VOLTAGE = -0.10
MAX_VOLTAGE = 2.00
MIN_CYCLES = 6
MIN_DWELL_FRACTION = 0.10
MIN_PERIOD_RATIO = 0.50
MAX_PERIOD_RATIO = 1.50


def _clip(samples, start, stop):
    """Clip piecewise-linear V(t); duplicate-time changes have zero duration."""
    result = [(t, v) for t, v in samples if start <= t <= stop]
    for boundary, first in ((start, True), (stop, False)):
        if any(t == boundary for t, _ in result):
            continue
        for (ta, va), (tb, vb) in zip(samples, samples[1:]):
            if ta < boundary < tb:
                point = (boundary, va + (vb-va) * (boundary-ta)/(tb-ta))
                if first:
                    result.insert(0, point)
                else:
                    result.append(point)
                break
        else:
            raise ValueError('Output trace does not cover the requested window')
    return result


def _segment_dwell(va, vb, duration, threshold, above):
    if duration <= 0:
        return 0.0
    a, b = ((va-threshold, vb-threshold) if above
            else (threshold-va, threshold-vb))
    if a >= 0 and b >= 0:
        return duration
    if a > 0 or b > 0:
        return duration * max(a, b)/(abs(a)+abs(b))
    return 0.0


def _dwell_at_times(samples, times, threshold, above):
    """Cumulative threshold dwell at requested times, O(samples + times log N)."""
    scale = [t for t, _ in samples]
    cumulative = [0.0]
    for (ta, va), (tb, vb) in zip(samples, samples[1:]):
        cumulative.append(cumulative[-1] + _segment_dwell(va, vb, tb-ta, threshold, above))
    result = []
    for t in times:
        i = bisect_right(scale, t)-1
        dwell = cumulative[i]
        ta, va = samples[i]
        if ta < t:
            tb, vb = samples[i+1]
            voltage = va+(vb-va)*(t-ta)/(tb-ta)
            dwell += _segment_dwell(va, voltage, t-ta, threshold, above)
        result.append(dwell)
    return result


def analyze_samples(samples, stop=STOP, start=START):
    """Return functional failure for a complete but invalid output waveform.

    Missing, truncated, malformed or nonfinite raw data is a data error instead.
    No missing edge or measurement is replaced with a nominal period.
    """
    samples = list(samples)
    if (len(samples) < 10 or any(len(row) != 2 for row in samples)
            or not all(math.isfinite(x) for row in samples for x in row)
            or not math.isfinite(start) or start < 0
            or samples[0][0] > start
            or not math.isfinite(stop) or stop <= start
            or abs(samples[-1][0]-stop) > stop*1e-10
            or any(a[0] > b[0] for a, b in zip(samples, samples[1:]))):
        raise ValueError('Incomplete/nonfinite/nonmonotonic oscillator trace')
    # Use the same endpoint tolerance as the complete all-port audit.
    samples[-1] = (stop, samples[-1][1])
    window = _clip(samples, start, stop)
    rises = []
    for (ta, va), (tb, vb) in zip(window, window[1:]):
        if va < CROSSING <= vb:
            rises.append(ta + (tb-ta)*(CROSSING-va)/(vb-va))
    periods = [b-a for a, b in zip(rises, rises[1:])]
    median = statistics.median(periods) if periods else None
    mean = statistics.fmean(periods) if periods else None
    cv = statistics.pstdev(periods)/mean if mean and mean > 0 else None
    reasons, cycles = [], []
    vmin, vmax = min(v for _, v in window), max(v for _, v in window)
    if not MIN_VOLTAGE <= vmin <= vmax <= MAX_VOLTAGE:
        reasons.append('output outside absolute voltage interval')
    if len(periods) < MIN_CYCLES:
        reasons.append('fewer than six complete rising-to-rising cycles')
    if median is None or median <= 0:
        reasons.append('no positive median period')
    else:
        lows = _dwell_at_times(window, rises, LOW, False)
        highs = _dwell_at_times(window, rises, HIGH, True)
        for i, (begin, end, period) in enumerate(zip(rises, rises[1:], periods)):
            low = lows[i+1]-lows[i]
            high = highs[i+1]-highs[i]
            period_ok = MIN_PERIOD_RATIO*median <= period <= MAX_PERIOD_RATIO*median
            dwell_ok = (period > 0 and low >= MIN_DWELL_FRACTION*period
                        and high >= MIN_DWELL_FRACTION*period)
            cycles.append({'begin_s': begin, 'end_s': end, 'period_s': period,
                           'low_dwell_s': low, 'high_dwell_s': high,
                           'period_valid': period_ok, 'levels_valid': dwell_ok})
        if not all(c['period_valid'] for c in cycles):
            reasons.append('cycle interval outside 0.5..1.5 times median')
        if not all(c['levels_valid'] for c in cycles):
            reasons.append('cycle lacks 10 percent low or high dwell')
        if rises[0]-start > MAX_PERIOD_RATIO*median:
            reasons.append('initial activity gap exceeds 1.5 median periods')
        if stop-rises[-1] > MAX_PERIOD_RATIO*median:
            reasons.append('terminal activity gap exceeds 1.5 median periods')
    return {
        'schema': 'ams.pll.external-output-response.v1',
        'complete_trace': True, 'qualified': not reasons, 'reasons': reasons,
        'window_s': [start, stop], 'voltage_interval_v': [MIN_VOLTAGE, MAX_VOLTAGE],
        'low_high_thresholds_v': [LOW, HIGH], 'minimum_dwell_fraction': MIN_DWELL_FRACTION,
        'cycle_interval_to_median_limits': [MIN_PERIOD_RATIO, MAX_PERIOD_RATIO],
        'maximum_boundary_gap_to_median': MAX_PERIOD_RATIO,
        'minimum_complete_cycles': MIN_CYCLES,
        'minimum_voltage_v': vmin, 'maximum_voltage_v': vmax,
        'rising_crossings_s': rises, 'cycles': cycles,
        'median_period_s': median, 'mean_complete_cycle_period_s': mean,
        'period_cv_diagnostic': cv, 'period_cv_gate_applied': False,
        'trace_per5_diagnostic_s': (rises[6]-rises[1])/5 if len(rises) >= 7 else None,
        'native_per5_remains_scored': True,
        'scientific_scope': 'finite external-output waveform predicates over the stated window at one independent point; no numerical-accuracy qualification',
    }


def period_spread(response):
    """Peak-to-peak spread (max-min)/mean of the complete rising-to-rising periods.

    NaN (a functional failure) with fewer than two complete periods in the window.
    """
    periods = [cycle['period_s'] for cycle in response['cycles']]
    if len(periods) < 2:
        return float('nan')
    mean = statistics.fmean(periods)
    return (max(periods)-min(periods))/mean if mean > 0 else float('nan')


def read_response(path, binding, stop=STOP, start=None):
    """Read the physical ua[0] group's voltage, never an internal DUT node."""
    channels = binding['channels']
    indices = [i for i, channel in enumerate(channels)
               if 'ua[0]' in channel['covered_ports']]
    if len(indices) != 1:
        raise ValueError('Exactly one actual port group must cover ua[0]')
    path = Path(path)
    rows = [[float(v) for v in line.split()] for line in path.read_text().splitlines() if line.strip()]
    width = 1+2*len(channels)
    if any(len(row) != width or not all(math.isfinite(v) for v in row) for row in rows):
        raise ValueError('Malformed/nonfinite native port table')
    result = analyze_samples([(row[0], row[1+2*indices[0]]) for row in rows], stop=stop,
                             start=START if start is None else start)
    result.update(file_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                  observed_port='ua[0]', physical_port_group=channels[indices[0]]['port'])
    return result
