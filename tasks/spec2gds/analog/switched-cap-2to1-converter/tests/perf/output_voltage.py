"""SC2 output measurement from full-precision, piecewise-linear voltage data."""
import math
from pathlib import Path

FCLK = 32768.0
TSTOP = 25.0 / FCLK
GATE_WINDOW = (610.352e-6, 762.939e-6)
RIPPLE_WINDOW = (701.904e-6, 762.939e-6)
VOLTAGE_TOL = 1e-3
OUTPUT_KEYS = ("vcm_avg", "vcm_min", "vcm_max", "vcm_pp", "vcm_cycle_drift_v")


def measure_output_rows(rows):
    """Integrate clipped line segments; extrema include interpolated endpoints.

    The five last whole-period means use [20T,21T], ..., [24T,25T].
    Their largest absolute adjacent difference is a finite-window drift metric,
    not proof of indefinite steady state or a prescribed converter topology.
    """
    windows = [GATE_WINDOW, RIPPLE_WINDOW]
    windows.extend((cycle / FCLK, (cycle + 1) / FCLK) for cycle in range(20, 25))
    areas = [[] for _ in windows]
    minima = [math.inf] * len(windows)
    maxima = [-math.inf] * len(windows)
    first = previous = None
    for number, row in enumerate(rows, 1):
        if len(row) != 2:
            raise ValueError(f"invalid output waveform row {number}")
        t, voltage = map(float, row)
        if not (math.isfinite(t) and math.isfinite(voltage)) or t < 0:
            raise ValueError(f"nonfinite or negative-time output row {number}")
        if first is None:
            first = t
        if previous is not None:
            a, va = previous
            if t <= a:
                raise ValueError(f"output time must increase at row {number}")
            for index, (start, stop) in enumerate(windows):
                left, right = max(a, start), min(t, stop)
                if left >= right:
                    continue
                vl = va + (voltage - va) * ((left - a) / (t - a))
                vr = va + (voltage - va) * ((right - a) / (t - a))
                areas[index].append((right - left) * (vl + vr) / 2)
                minima[index] = min(minima[index], vl, vr)
                maxima[index] = max(maxima[index], vl, vr)
        previous = t, voltage
    if previous is None or first > min(window[0] for window in windows) or previous[0] < TSTOP - 1e-15:
        raise ValueError("output transient did not cover every required window and endpoint")
    means = [math.fsum(parts) / (stop - start)
             for parts, (start, stop) in zip(areas, windows)]
    if not all(math.isfinite(value) for value in means + minima + maxima):
        raise ValueError("unusable output voltage summary")
    cycles = means[2:]
    return {
        "vcm_avg": means[0], "vcm_min": minima[0], "vcm_max": maxima[0],
        "vcm_pp": maxima[1] - minima[1],
        "vcm_cycle_drift_v": max(abs(a - b) for a, b in zip(cycles, cycles[1:])),
        "cycle_means_v": cycles,
    }


def measure_output(path):
    with Path(path).open() as trace:
        if trace.readline().lower().split() != ["time", "vcm_output_v"]:
            raise ValueError("expected time and vcm_output_v columns")
        return measure_output_rows(line.split() for line in trace)


def output_changes(current, previous):
    """Absolute changes in every output gate/diagnostic and each cycle mean."""
    changes = {}
    for key in OUTPUT_KEYS:
        values = current[key], previous[key]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("nonfinite output refinement metric")
        changes[key] = abs(values[0] - values[1])
    if len(current["cycle_means_v"]) != 5 or len(previous["cycle_means_v"]) != 5:
        raise ValueError("missing output cycle means")
    for cycle, (a, b) in enumerate(zip(current["cycle_means_v"], previous["cycle_means_v"]), 20):
        if not (math.isfinite(a) and math.isfinite(b)):
            raise ValueError("nonfinite output cycle mean")
        changes[f"cycle_{cycle}_mean"] = abs(a - b)
    if not all(math.isfinite(value) for value in changes.values()):
        raise ValueError("unusable output refinement difference")
    return changes


def write_output_metrics(stream, observation, changes):
    # These full-precision reductions supersede ngspice's rounded print values.
    for key in OUTPUT_KEYS:
        stream.write(f"{key} = {observation[key]:.17g}\n")
    stream.write(f"vcm_err_mv = {(observation['vcm_avg'] - .9) * 1000:.17g}\n")
    stream.write(f"vcm_pp_mv = {observation['vcm_pp'] * 1000:.17g}\n")
    for cycle, value in enumerate(observation["cycle_means_v"], 20):
        stream.write(f"vcm_cycle_{cycle}_mean_v = {value:.17g}\n")
    stream.write(f"output_step_max_change_v = {max(changes.values()):.17g}\n")
