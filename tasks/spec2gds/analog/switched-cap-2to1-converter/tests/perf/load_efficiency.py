"""SC2 loaded-efficiency reductions from full-precision, piecewise-linear data.

The loaded run uses the public fixture tb/converter_load_efficiency.spice:
the scored fixture with R1 lowered to 4.5 MOhm. Linear (non-switching)
midrail sources draw at least the load current from a 1.8 V source, so their
power efficiency cannot exceed vcm/VDD and their load-current gain
VDD*I_load/P_in cannot exceed 1. A 2:1 switched-capacitor converter draws
about half the load charge from VDD (ideal gain 2).
"""
import math
from pathlib import Path

FCLK = 32768.0
TSTOP = 25.0 / FCLK
OUTPUT_WINDOW = (610.352e-6, 762.939e-6)
POWER_WINDOW = (19.75 / FCLK, 24.75 / FCLK)
VDD_V = 1.8
COLUMNS = ["time", "load_vcm_v", "load_current_a", "load_power_w"]
# Reported instead of an undefined ratio when the DUT takes no positive input
# energy in the window; it fails the bounded efficiency gate.
NO_INPUT_RATIO = 1e9


def measure_load_rows(rows):
    """Mean output over the output window; mean load current/power over the power window."""
    sums = {"vcm": [], "current": [], "power": []}
    first = previous = None
    for number, row in enumerate(rows, 2):
        if len(row) != 4:
            raise ValueError(f"invalid loaded-run row {number}")
        t, voltage, current, power = map(float, row)
        if not all(math.isfinite(value) for value in (t, voltage, current, power)) or t < 0:
            raise ValueError(f"nonfinite or negative-time loaded-run row {number}")
        if first is None:
            first = t
        if previous is not None:
            a, va, ia, pa = previous
            if t <= a:
                raise ValueError(f"loaded-run time must increase at row {number}")
            for key, (start, stop), (x0, x1) in (("vcm", OUTPUT_WINDOW, (va, voltage)),
                                                   ("current", POWER_WINDOW, (ia, current)),
                                                   ("power", POWER_WINDOW, (pa, power))):
                left, right = max(a, start), min(t, stop)
                if left >= right:
                    continue
                xl = x0 + (x1 - x0) * ((left - a) / (t - a))
                xr = x0 + (x1 - x0) * ((right - a) / (t - a))
                sums[key].append((right - left) * (xl + xr) / 2)
        previous = t, voltage, current, power
    if (previous is None or first > min(OUTPUT_WINDOW[0], POWER_WINDOW[0])
            or previous[0] < TSTOP - 1e-15):
        raise ValueError("loaded transient did not cover every required window and endpoint")
    result = {
        "vcm_avg_load": math.fsum(sums["vcm"]) / (OUTPUT_WINDOW[1] - OUTPUT_WINDOW[0]),
        "load_current_a": math.fsum(sums["current"]) / (POWER_WINDOW[1] - POWER_WINDOW[0]),
        "load_power_w": math.fsum(sums["power"]) / (POWER_WINDOW[1] - POWER_WINDOW[0]),
    }
    if not all(math.isfinite(value) for value in result.values()) or result["load_power_w"] < 0:
        raise ValueError("unusable loaded-run output summary")
    return result


def measure_load(path):
    with Path(path).open() as trace:
        if trace.readline().lower().split() != COLUMNS:
            raise ValueError("expected " + " ".join(COLUMNS) + " columns")
        return measure_load_rows(line.split() for line in trace)


def efficiency_metrics(load, dut_input_power_w):
    """Combine the load reductions with the all-port positive DUT input power."""
    if not math.isfinite(dut_input_power_w) or dut_input_power_w < 0:
        raise ValueError("invalid loaded-run DUT input power")
    power, current = load["load_power_w"], load["load_current_a"]
    if dut_input_power_w > 0:
        efficiency = power / dut_input_power_w
        gain = VDD_V * current / dut_input_power_w
    else:
        efficiency = 0.0 if power == 0 else NO_INPUT_RATIO
        gain = 0.0 if current == 0 else math.copysign(NO_INPUT_RATIO, current)
    values = {
        "vcm_avg_load": load["vcm_avg_load"],
        "load_current_na": current * 1e9,
        "load_output_power_nw": power * 1e9,
        "dut_load_input_power_nw": dut_input_power_w * 1e9,
        "load_efficiency": efficiency,
        "load_current_gain": gain,
    }
    if not all(math.isfinite(value) for value in values.values()):
        raise ValueError("nonfinite loaded-efficiency metric")
    return values


def output_impedance_ohm(vcm_avg_v, values):
    """Derived output impedance from data already acquired, in ohm.

    abs(vcm_avg - vcm_avg_load) / I_load: vcm_avg is the light-load output mean
    of the converged scored run, vcm_avg_load and the measured load current
    (load_current_na) come from the 4.5 MOhm loaded run. Returns None (the key
    is then not emitted) unless the measured load current is positive; a
    nonpositive load current fails the load_current_gain gate.
    """
    current_a = values["load_current_na"] * 1e-9
    if not (math.isfinite(vcm_avg_v) and math.isfinite(values["vcm_avg_load"])
            and math.isfinite(current_a)) or current_a <= 0:
        return None
    result = abs(vcm_avg_v - values["vcm_avg_load"]) / current_a
    return result if math.isfinite(result) else None


def worst_case_metrics(conditions):
    """Worst case over TT and the process corners, from per-condition values.

    output_impedance_ohm is the largest per-condition impedance; it is None
    (not emitted) if any condition has no positive load current, which fails
    that condition's load_current_gain gate. load_efficiency_worst is the
    smallest per-condition loaded efficiency (always finite).
    """
    impedances = {name: values.get("output_impedance_ohm") for name, values in conditions.items()}
    efficiencies = {name: values["load_efficiency"] for name, values in conditions.items()}
    if not efficiencies or any(not math.isfinite(value) for value in efficiencies.values()):
        raise ValueError("nonfinite per-condition loaded efficiency")
    efficiency_condition = min(efficiencies, key=efficiencies.get)
    if any(value is None for value in impedances.values()):
        impedance_condition, impedance = None, None
    else:
        impedance_condition = max(impedances, key=impedances.get)
        impedance = impedances[impedance_condition]
    return {"output_impedance_ohm": impedance, "output_impedance_worst_condition": impedance_condition,
            "load_efficiency_worst": efficiencies[efficiency_condition],
            "load_efficiency_worst_condition": efficiency_condition,
            "per_condition_output_impedance_ohm": impedances,
            "per_condition_load_efficiency": efficiencies}


def write_load_metrics(stream, values):
    for key in ("vcm_avg_load", "load_current_na", "load_output_power_nw",
                "dut_load_input_power_nw", "load_efficiency", "load_current_gain"):
        stream.write(f"{key} = {values[key]:.17g}\n")
    for key in ("output_impedance_tt_ohm", "output_impedance_ohm", "load_efficiency_worst"):
        if values.get(key) is not None:
            stream.write(f"{key} = {values[key]:.17g}\n")
