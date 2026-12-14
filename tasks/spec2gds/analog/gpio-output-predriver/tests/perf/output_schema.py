"""Validate the actual GPIO producer's unconditional and conditional outputs.

This is data completeness, not electrical functional qualification. The runner,
single-input launcher, pair acquisition and both score adapters share it.
"""
import json
import math
from pathlib import Path


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def contract():
    return json.loads(Path(__file__).with_name('output_schema.json').read_text())


def validate(values, *, label='candidate'):
    if not isinstance(values, dict):
        raise ValueError(label + ': common observation is not a metric mapping')
    schema = contract()
    _validate(values, schema, label, frozenset())
    # Every global FET corner copy of a deck has the same completeness contract.
    for corner in schema['corners']:
        view = {}
        for deck in schema['corner_decks']:
            prefix = deck + '_' + corner + '.'
            view.update({deck + '.' + key[len(prefix):]: value for key, value in values.items() if key.startswith(prefix)})
        _validate(view, schema, label + ' ' + corner + ' corner', frozenset(schema['tt_only']))
    for key, operands in schema['derived_worst'].items():
        if all(finite(values.get(operand)) for operand in operands) and not finite(values.get(key)):
            raise ValueError(label + ': missing or nonfinite required measured output: ' + key)


def _validate(values, schema, label, skipped):
    def require(key):
        if not finite(values.get(key)):
            raise ValueError(label + ': missing or nonfinite required measured output: ' + key)

    for key in schema['always_finite']:
        if key not in skipped:
            require(key)
    for key in schema['nonnegative']:
        if key not in skipped and values[key] < 0:
            raise ValueError(label + ': negative measured output: ' + key)

    # A complete trace without an edge has responses_ok=0 and its delay may be
    # undefined. The native observer omits it; an undefined/nonfinite scalar
    # representation likewise fails the functional gate, not data completeness.
    complete_response = values[schema['response_complete_flag']] == 1
    for key in schema['response_delays']:
        if complete_response:
            require(key)
    # Each difference is unconditionally produced whenever both operands exist,
    # including a finite negative BBM or slow-added delay (a value, not data loss).
    for key, operands in schema['derived_differences'].items():
        if all(finite(values.get(operand)) for operand in operands):
            require(key)
    # The scored max summary follows the same conditional production rule.
    for key, rule in schema['derived_extrema'].items():
        if all(finite(values.get(operand)) for operand in rule['operands']):
            require(key)
    # Each gated slow/fast ratio is required exactly when its quotient is
    # computable (finite operands, positive denominator, finite result); an
    # uncomputable ratio is absent and fails its functional gate instead.
    for key, (numerator, denominator) in schema['derived_ratios'].items():
        a, b = values.get(numerator), values.get(denominator)
        if finite(a) and finite(b) and b > 0 and finite(a / b):
            require(key)

    droop = schema['droop']
    eligible = abs(values[droop['baseline']]) < droop['baseline_abs_limit_v']
    if eligible:
        require(droop['metric'])
    elif droop['metric'] in values:
        raise ValueError(label + ': droop output contradicts the measured baseline withholding condition')
