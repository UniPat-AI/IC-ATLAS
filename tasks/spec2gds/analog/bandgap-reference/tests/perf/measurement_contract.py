"""One complete metric/function contract; scoring remains in the outer adapters."""
import json
import math
from pathlib import Path


class MeasurementContractError(ValueError):
    pass


def contract(perf_dir=None):
    root = Path(perf_dir) if perf_dir is not None else Path(__file__).resolve().parent
    value = json.loads((root / 'science_contract.json').read_text())
    if value.get('schema') != 'ams.shared-simulation.bandgap.v1' or value.get('branch_dependent_science') is not False:
        raise MeasurementContractError('Unsupported common BG science contract')
    required = value['required_metrics']
    if len(required) != len(set(required)) or not required:
        raise MeasurementContractError('Ambiguous required metric membership')
    return value


def validate_metrics(values, perf_dir=None):
    """Missing/nonfinite observations are execution errors, never invented zeros."""
    spec = contract(perf_dir)
    checked = {}
    for key in spec['required_metrics']:
        try:
            value = float(values[key])
        except (KeyError, TypeError, ValueError, OverflowError) as error:
            raise MeasurementContractError('Missing or invalid required BG metric: ' + key) from error
        if not math.isfinite(value):
            raise MeasurementContractError('Nonfinite required BG metric: ' + key)
        checked[key] = value
    return checked


# Derived scored observables: no added simulation. They are computed from the
# finite required observations of the same acquisition (candidate and oracle
# alike) and are published only when finite.
SPAN_CORNER_SWEEPS = ('dc_bandgap_ss', 'dc_bandgap_ff', 'dc_bandgap_sf', 'dc_bandgap_fs')
SPAN_WORST_KEY = 'dc_bandgap_simple.delta_worst'
# TT 27 C supply OPs at VDD = 1.62, 1.70, 1.80, 1.90 and 1.98 V (1.8 V +/- 10 %).
LINE_SUPPLY_DECKS = ('line_supply_162', 'line_supply_17', 'line_supply_18', 'line_supply_19', 'line_supply_198')
LINE_REGULATION_KEY = 'line_supply_19.line_regulation'


def startup_mismatch(checked, perf_dir=None):
    """Distance of each settled power-up window from the DC value of the same condition, V."""
    result = {}
    for deck, reference in contract(perf_dir)['startup_dc_reference'].items():
        dc = checked[reference]
        result[deck + '.dc_mismatch_v'] = max(abs(checked[deck + '.vbg_win_min'] - dc), abs(checked[deck + '.vbg_win_max'] - dc))
    return result


def derive_metrics(values, perf_dir=None):
    """Add the worst temperature span and the line regulation to values.

    delta_worst = max(dc_bandgap_simple.delta, max over the ss/ff/sf/fs sweeps
    of vecmax(vbg) - vecmin(vbg)), in V: the largest temperature span of the
    nominal TT sweep and the four process-corner sweeps.
    line_regulation = max - min of v(vbg) over the five supply OPs of
    LINE_SUPPLY_DECKS, in V (the key keeps its earlier name).
    All inputs are required metrics, validated first. A nonfinite result is
    not published; the scorer then gives that candidate axis zero.
    """
    checked = validate_metrics(values, perf_dir)
    spans = [checked['dc_bandgap_simple.delta']]
    spans += [checked[deck + '.vecmax(vbg)'] - checked[deck + '.vecmin(vbg)'] for deck in SPAN_CORNER_SWEEPS]
    line = [checked[deck + '.v(vbg)'] for deck in LINE_SUPPLY_DECKS]
    derived = {SPAN_WORST_KEY: max(spans),
               LINE_REGULATION_KEY: max(line) - min(line)}
    for key in derived:
        if key in values:
            raise MeasurementContractError('Derived BG metric collides with an acquired key: ' + key)
    derived.update(startup_mismatch(checked, perf_dir))
    published = {key: value for key, value in derived.items() if math.isfinite(value)}
    values.update(published)
    return published


def gates(perf_dir=None):
    return [(key, kind, numbers) for key, kind, numbers in contract(perf_dir)['functional_gates']]


def checked_gates(declared, perf_dir=None):
    common = gates(perf_dir)
    if declared != common:
        raise MeasurementContractError('Scoring adapter functional gates differ from common BG science contract')
    return common


def evaluate_function(values, perf_dir=None):
    checked = validate_metrics(values, perf_dir)
    checked.update(startup_mismatch(checked, perf_dir))
    observations = []
    for key, kind, numbers in gates(perf_dir):
        value = checked[key]
        if kind == 'range' and len(numbers) == 2:
            passed = numbers[0] <= value <= numbers[1]
        elif kind == 'positive' and not numbers:
            passed = value > 0
        else:
            raise MeasurementContractError('Unsupported common BG functional predicate: ' + kind)
        observations.append({'metric': key, 'value': value, 'predicate': kind,
                             'limits': numbers, 'passed': passed})
    return {'schema': 'ams.shared-simulation.function-result.v1',
            'complete': True, 'passed': all(item['passed'] for item in observations),
            'observations': observations}


def check_gates(values, declared):
    """Shared predicate/report adapter; scoring code cannot vary BG function."""
    checked_gates(declared)
    result = evaluate_function(values)
    report = [f'function {item["metric"]}: {item["value"]!r}, '
              f'{item["predicate"]} {item["limits"]} -> {"pass" if item["passed"] else "FAIL"}'
              for item in result['observations']]
    return result['passed'], report
