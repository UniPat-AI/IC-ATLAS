"""Shared SC2 measurement and functional contract, independent of reward policy."""
import math
from .errors import InvalidPerfError

PREFIX = "converter_measurements."
FUNCTION_GATES = (
    (PREFIX + "vcm_avg", "range", (0.85, 0.93)),
    (PREFIX + "vcm_min", "range", (0.85, 0.93)),
    (PREFIX + "vcm_max", "range", (0.85, 0.93)),
    (PREFIX + "vcm_cycle_drift_v", "range", (0.0, 0.0002)),
    # Supply tracking at VDD=1.6 V: the 1.8 V window scaled by 1.6/1.8.
    (PREFIX + "vcm_avg_vdd1p6", "range", (0.755, 0.827)),
    # (vcm_avg - vcm_avg_vdd1p6) / 0.2 V: 0.5 for a VDD/2 generator.
    (PREFIX + "vcm_supply_slope", "range", (0.40, 0.60)),
    # Loaded-efficiency run (R1 = 4.5 MOhm, VDD = 1.8 V). A linear source has
    # efficiency <= vcm/VDD and load-current gain VDD*I_load/P_in <= 1; an ideal
    # 2:1 switched-capacitor converter has gain 2.
    (PREFIX + "vcm_avg_load", "range", (0.70, 0.93)),
    (PREFIX + "load_efficiency", "range", (0.55, 1.0)),
    (PREFIX + "load_current_gain", "range", (1.41, math.inf)),
)
# Global FET process corners: fixtures converter_measurements_<c>.spice and
# converter_load_efficiency_<c>.spice differ from the TT fixtures only in their
# .lib section. The TT output, loaded-output, efficiency and current-gain
# windows apply unchanged at every corner (prefix converter_measurements_<c>.).
CORNERS = ("ss", "ff", "sf", "fs")
CORNER_GATES = (
    ("vcm_avg", (0.85, 0.93)),
    ("vcm_min", (0.85, 0.93)),
    ("vcm_max", (0.85, 0.93)),
    ("vcm_cycle_drift_v", (0.0, 0.0002)),
    ("vcm_avg_vdd1p6", (0.755, 0.827)),
    ("vcm_supply_slope", (0.40, 0.60)),
    ("vcm_avg_load", (0.70, 0.93)),
    ("load_efficiency", (0.55, 1.0)),
    ("load_current_gain", (1.41, math.inf)),
)
FUNCTION_GATES += tuple((f"converter_measurements_{corner}.{name}", "range", limits)
                        for corner in CORNERS for name, limits in CORNER_GATES)
# Rated device voltages (perf/device_stress.py): absolute rating x 1.1 per device
# class, worst sustained (>= 1 ns) value over every transient of TT and the corners.
STRESS_GATES = (
    ("device_overstress_thin_v", (0.0, 1.98)),
    ("device_overstress_3v3_v", (0.0, 3.63)),
    ("device_overstress_thick_v", (0.0, 5.5)),
)
FUNCTION_GATES += tuple((PREFIX + name, "range", limits) for name, limits in STRESS_GATES)
CORNER_REQUIRED_METRICS = (
    "vcm_avg", "vcm_min", "vcm_max", "vcm_pp", "vcm_cycle_drift_v",
    "vcm_avg_vdd1p6", "vcm_supply_slope", "vcm_avg_load", "load_current_na",
    "load_output_power_nw", "dut_load_input_power_nw", "load_efficiency", "load_current_gain",
)
REQUIRED_METRICS = (
    "vcm_avg", "vcm_min", "vcm_max", "vcm_pp", "vcm_err_mv", "vcm_pp_mv",
    "vcm_cycle_drift_v", "output_step_max_change_v", "vcm_avg_vdd1p6", "vcm_supply_slope", "idd_na",
    "fixture_source_power_nw", "dut_total_input_power_nw",
    "power_step_relative_change", "dut_power_step_relative_change", "power_max_step_s",
    "vcm_cycle_20_mean_v", "vcm_cycle_21_mean_v", "vcm_cycle_22_mean_v",
    "vcm_cycle_23_mean_v", "vcm_cycle_24_mean_v",
    "vcm_avg_load", "load_current_na", "load_output_power_nw", "dut_load_input_power_nw",
    "load_efficiency", "load_current_gain",
    # Scored worst case: smallest load_efficiency over TT and the four corners.
    "load_efficiency_worst",
) + tuple(name for name, _ in STRESS_GATES)
# Derived impedance metrics emitted only when computable: abs(vcm_avg -
# vcm_avg_load) divided by the measured positive load current, in ohm, per
# condition (TT: output_impedance_tt_ohm; corner c: converter_measurements_<c>.
# output_impedance_ohm). The scored output_impedance_ohm is the largest of the
# five. A value is absent only when a load current is not positive, which fails
# that condition's load_current_gain gate.
CONDITIONAL_METRICS = ("output_impedance_ohm", "output_impedance_tt_ohm")
CORNER_CONDITIONAL_METRICS = ("output_impedance_ohm",)


def finite(value):
    if type(value) not in (float, int):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def validate_metrics(values):
    for name in REQUIRED_METRICS:
        key = PREFIX + name
        if not finite(values.get(key)):
            raise InvalidPerfError("Missing or nonfinite shared SC2 metric: " + key)
    for name in ("fixture_source_power_nw", "dut_total_input_power_nw", "vcm_pp", "vcm_cycle_drift_v",
                 "load_output_power_nw", "dut_load_input_power_nw", "load_efficiency",
                 *(name for name, _ in STRESS_GATES)):
        if values[PREFIX + name] < 0:
            raise InvalidPerfError("Negative nonnegative SC2 measurement: " + name)
    for name in CONDITIONAL_METRICS:
        key = PREFIX + name
        if key in values and (not finite(values[key]) or values[key] < 0):
            raise InvalidPerfError("Invalid derived SC2 metric: " + key)
    for corner in CORNERS:
        prefix = f"converter_measurements_{corner}."
        for name in CORNER_REQUIRED_METRICS:
            if not finite(values.get(prefix + name)):
                raise InvalidPerfError("Missing or nonfinite shared SC2 corner metric: " + prefix + name)
        for name in ("vcm_pp", "vcm_cycle_drift_v", "load_output_power_nw",
                     "dut_load_input_power_nw", "load_efficiency"):
            if values[prefix + name] < 0:
                raise InvalidPerfError("Negative nonnegative SC2 corner measurement: " + prefix + name)
        for name in CORNER_CONDITIONAL_METRICS:
            key = prefix + name
            if key in values and (not finite(values[key]) or values[key] < 0):
                raise InvalidPerfError("Invalid derived SC2 corner metric: " + key)
    for name, bound in (("power_step_relative_change", .005),
                        ("dut_power_step_relative_change", .005),
                        ("output_step_max_change_v", .001)):
        if not 0 <= values[PREFIX + name] <= bound:
            raise InvalidPerfError("SC2 numerical qualification not established: " + name)
    if values[PREFIX + "power_max_step_s"] not in (25e-9, 12.5e-9, 6.25e-9):
        raise InvalidPerfError("SC2 final step has no valid adjacent refinement pair")


def check_function(values):
    report = []
    passed = True
    for key, kind, limits in FUNCTION_GATES:
        value = values.get(key)
        good = finite(value) and limits[0] <= value <= limits[1]
        passed = passed and good
        report.append(f"function {key}: {value!r}, {kind} {list(limits)} -> {'pass' if good else 'FAIL'}")
    return passed, report


def check_gates(values, declared):
    canonical = [(key, kind, tuple(limits)) for key, kind, limits in FUNCTION_GATES]
    supplied = [(key, kind, tuple(limits)) for key, kind, limits in declared]
    if supplied != canonical:
        raise InvalidPerfError("Branch functional declarations differ from the common SC2 science contract")
    return check_function(values)


def qualify_oracle(values):
    validate_metrics(values)
    passed, report = check_function(values)
    if not passed:
        raise InvalidPerfError("The common oracle failed functional qualification\n" + "\n".join(report))
    # The single fixed reference must support both existing score projections.
    # This is reference validity, not an added candidate function gate.
    for name in ("idd_na", "dut_total_input_power_nw"):
        if values[PREFIX + name] <= 0:
            raise InvalidPerfError("Common oracle cannot support the positive reference axis: " + name)
    for name in ("output_impedance_ohm",):
        if not finite(values.get(PREFIX + name)) or values[PREFIX + name] < 0:
            raise InvalidPerfError("Common oracle cannot support the nonnegative reference axis: " + name)
    if values[PREFIX + "load_efficiency_worst"] <= 0:
        raise InvalidPerfError("Common oracle cannot support the positive reference axis: load_efficiency_worst")
    return report
