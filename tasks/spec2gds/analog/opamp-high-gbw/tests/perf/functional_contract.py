"""Single public functional contract, independent of scoring policy."""
import hashlib
import json
import math
from pathlib import Path


PATH = Path(__file__).resolve().with_suffix('.json')


def load():
    raw = PATH.read_bytes()
    contract = json.loads(raw)
    if contract['schema'] != 'ams.shared-functional-contract.v1' or contract['task'] != 'opamp-high-gbw':
        raise ValueError('Wrong common functional contract')
    required = contract['required_measurements']
    if not required or len(required) != len(set(required)) or not all(isinstance(key, str) and key for key in required):
        raise ValueError('Invalid common required measurement set')
    conditional = contract.get('conditional_measurements', {})
    if (not isinstance(conditional, dict) or any(key in required or flag not in required
                                                 for key, flag in conditional.items())):
        raise ValueError('Invalid conditional measurement declaration')
    for gate in contract['gates']:
        if gate['key'] not in required and gate['key'] not in conditional:
            raise ValueError('Functional measurement is not in the common required output')
        kind, arguments = gate['kind'], gate['arguments']
        if kind not in ('positive', 'range') or len(arguments) != (0 if kind == 'positive' else 2):
            raise ValueError('Invalid common functional condition')
        if not all(isinstance(value, (int, float)) and math.isfinite(value) for value in arguments):
            raise ValueError('Nonfinite functional bound')
        if kind == 'range' and arguments[0] > arguments[1]:
            raise ValueError('Reversed functional bounds')
    return contract, hashlib.sha256(raw).hexdigest()


def gate_lines():
    contract, _ = load()
    return [' '.join(['gate', gate['key'], gate['kind'], *(format(v, '.17g') for v in gate['arguments'])])
            for gate in contract['gates']]


def validate_measurements(values):
    """Required acquisition data is shared even if a score does not use it.

    This checks presence and finite numerical data only. Finite values outside
    a functional or scoring domain are left to the unchanged corresponding
    predicates, so complete circuit failure remains distinct from data error.
    """
    contract, digest = load()
    for key in contract['required_measurements']:
        if key not in values or isinstance(values[key], bool):
            raise ValueError('Missing or invalid required common measurement: ' + key)
        try:
            value = float(values[key])
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError('Invalid required common measurement: ' + key) from error
        if not math.isfinite(value):
            raise ValueError('Nonfinite required common measurement: ' + key)
    # A conditional measurement is required exactly when its validity flag is positive.
    # A zero flag is a completed circuit outcome; its gate then fails as a missing value.
    for key, flag in contract.get('conditional_measurements', {}).items():
        if float(values[flag]) > 0:
            try:
                value = float(values[key])
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                raise ValueError('Missing or invalid conditional measurement: ' + key) from error
            if isinstance(values[key], bool) or not math.isfinite(value):
                raise ValueError('Nonfinite conditional measurement: ' + key)
    return {'schema': 'ams.shared-measurement-completeness.v1', 'complete': True,
            'contract_sha256': digest, 'required_measurements': contract['required_measurements']}


def evaluate(values):
    contract, digest = load()
    results = []
    for gate in contract['gates']:
        value = values.get(gate['key'])
        try:
            value = float(value)
        except (ValueError, TypeError):
            value = None
        if value is None or not math.isfinite(value):
            value, passed = None, False
        elif gate['kind'] == 'positive':
            passed = value > 0
        else:
            passed = gate['arguments'][0] <= value <= gate['arguments'][1]
        results.append({**gate, 'observed': value, 'passed': passed})
    return {'schema': 'ams.shared-functional-result.v1', 'contract_sha256': digest,
            'passed': all(gate['passed'] for gate in results), 'gates': results,
            'score_policy_used': False}
