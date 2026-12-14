"""The single external functional and measurement contract for both inputs."""
import math

FUNCTION_GATES = [('regulator_measurements.startup_settled', 'range', [1.0, 1.0]), ('regulator_measurements.output_bias_consistent', 'range', [1.0, 1.0]), ('regulator_measurements.vout_noload', 'range', [1.775, 1.81]), ('regulator_measurements.vout_100ma', 'range', [1.74, 1.9]), ('regulator_measurements.vout_noload_min', 'range', [1.775, 1.81]), ('regulator_measurements.vout_noload_max', 'range', [1.775, 1.81]), ('regulator_measurements.vout_noload_pp', 'range', [0.0, 0.001]), ('regulator_measurements.vout_100ma_min', 'range', [1.74, 1.9]), ('regulator_measurements.vout_100ma_max', 'range', [1.74, 1.9]), ('regulator_measurements.vout_100ma_pp', 'range', [0.0, 0.001]), ('regulator_measurements.load_regulation', 'range', [0.0, 0.05]), ('regulator_measurements.vout_en18', 'range', [1.775, 1.81]), ('regulator_measurements.enable_loading_ok', 'range', [1.0, 1.0])]
PREFIX = 'regulator_measurements.'
# Global FET process corners: deck ldo_load_<c> (nominal load/no-load deck with
# library section <c>), started from this DUT's own nominal TT startup endpoint.
# Same windows as the nominal tail gates. No corner power; the corner endpoints
# also enter the derived worst-case load_regulation axis (see ldo_measurements).
CORNERS = ('ff', 'sf', 'fs', 'ss')
CORNER_GATES = (('vout_noload', [1.775, 1.81]), ('vout_100ma', [1.74, 1.9]),
                ('vout_noload_min', [1.775, 1.81]), ('vout_noload_max', [1.775, 1.81]),
                ('vout_noload_pp', [0.0, 0.001]), ('vout_100ma_min', [1.74, 1.9]),
                ('vout_100ma_max', [1.74, 1.9]), ('vout_100ma_pp', [0.0, 0.001]))
CORNER_KEYS = tuple(key for key, _ in CORNER_GATES)
FUNCTION_GATES += [(f'regulator_measurements_{corner}.{key}', 'range', list(nums))
                   for corner in CORNERS for key, nums in CORNER_GATES]
# DC line regulation: the no-load window at the ends of the stated supply range,
# ordinary operating points at VDD = en = 2.2 V and 2.5 V with no external load.
LINE_GATES = (('vout_line_lo', [1.775, 1.81]), ('vout_line_hi', [1.775, 1.81]))
FUNCTION_GATES += [(PREFIX + key, 'range', list(nums)) for key, nums in LINE_GATES]
# Device terminal-voltage stress (perf/device_stress.py): absolute rating x 1.1
# per device class, worst over startup, load, no-load and en=1.8 V OP.
STRESS_GATES = (('device_overstress_thin_v', [0.0, 1.98]), ('device_overstress_3v3_v', [0.0, 3.63]),
                ('device_overstress_thick_v', [0.0, 5.5]))
FUNCTION_GATES += [(PREFIX + key, 'range', list(nums)) for key, nums in STRESS_GATES]
NATIVE_PHASES = ('startup', 'ac', 'load', 'en18', 'line_lo', 'line_hi') + tuple('load_' + corner for corner in CORNERS)
REQUIRED_FINITE_KEYS = tuple(PREFIX + key for key in (
    'startup_final_time', 'startup_output', 'startup_output_pp', 'ac_final_frequency',
    'startup_settled', 'output_bias_consistent', 'psrr100_lin', 'psrr100k_lin',
    'psrr_band_max_lin', 'psrr_band_max_freq',
    'load_final_time', 'noload_final_time', 'vout_100ma', 'vout_noload',
    'vout_noload_min', 'vout_noload_max', 'vout_noload_pp',
    'vout_100ma_min', 'vout_100ma_max', 'vout_100ma_pp',
    'droop_100ma', 'vout_en18', 'p_bias_en18_net', 'enable_loading_ok',
    'vout_line_lo', 'vout_line_hi',
    'load_regulation') + tuple(key for key, _ in STRESS_GATES)) + tuple(
    f'regulator_measurements_{corner}.{key}' for corner in CORNERS for key in CORNER_KEYS)
DB_DIAGNOSTICS = {PREFIX + 'psrr100': PREFIX + 'psrr100_lin',
                  PREFIX + 'psrr100k': PREFIX + 'psrr100k_lin',
                  PREFIX + 'psrr_band_max': PREFIX + 'psrr_band_max_lin'}
ORACLE_POSITIVE_KEYS = (PREFIX + 'psrr_band_max_lin', PREFIX + 'p_bias_en18_net')
# Nonnegative-domain score references (scored with a fixed resolution offset).
ORACLE_NONNEGATIVE_KEYS = (PREFIX + 'load_regulation',)


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_values(values):
    """Missing/nonfinite required data is an error; finite failed gates are verdicts."""
    for key in REQUIRED_FINITE_KEYS:
        if not finite(values.get(key)):
            raise ValueError('Missing or nonfinite required shared metric: ' + key)
    for key, linear_key in DB_DIAGNOSTICS.items():
        if key not in values or values[linear_key] < 0:
            raise ValueError('Missing or invalid shared AC diagnostic: ' + key)
        if values[linear_key] == 0:
            if values[key] is not None:
                raise ValueError('Zero response must have an explicit null dB diagnostic')
        elif not finite(values[key]):
            raise ValueError('Positive response requires a finite dB diagnostic')
    for key, value in values.items():
        if not finite(value) and not (key in DB_DIAGNOSTICS and value is None):
            raise ValueError('Invalid shared metric value: ' + key)
    return values


def check_gates(values, gates=None):
    if gates is not None and gates != FUNCTION_GATES:
        raise ValueError('Score adapter cannot change the shared functional contract')
    ok, report = True, []
    for key, kind, nums in FUNCTION_GATES:
        value = values.get(key)
        good = finite(value) and nums[0] <= value <= nums[1]
        ok = ok and good
        report.append(f'function {key}: {value!r}, {kind} {nums} -> {"pass" if good else "FAIL"}')
    return ok, report


def qualify_oracle(values):
    validate_values(values)
    ok, report = check_gates(values)
    if not ok:
        raise ValueError('The live oracle failed common functional qualification\n' + '\n'.join(report))
    for key in ORACLE_POSITIVE_KEYS:
        if values[key] <= 0:
            raise ValueError('The live oracle requires a positive shared reference: ' + key)
    for key in ORACLE_NONNEGATIVE_KEYS:
        if values[key] < 0:
            raise ValueError('The live oracle requires a nonnegative shared reference: ' + key)
    return report
