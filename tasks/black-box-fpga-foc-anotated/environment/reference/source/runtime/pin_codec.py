"""Mechanical pin replay codec; no circuit scenarios, answers or case lookup."""
import json
import re
import io
from pin_transport import inspect_pin_stream

MAX_RUN_CYCLES = None
MAX_STIMULUS_CHARS = None
DECIMAL = re.compile(r'[0-9]+\Z', re.ASCII)


class RunError(ValueError):
    pass


def parse_stimulus(text):
    if not isinstance(text, str):
        raise RunError('pin stimulus requires ASCII text')
    try:
        result = inspect_pin_stream(io.StringIO(text))
    except (ValueError, UnicodeError) as error:
        raise RunError(str(error)) from error
    return dict(**result, pins=text)


def canonical_record(exit_code, summary, trace_sha256):
    return json.dumps(dict(exit_code=exit_code, summary=summary,
                           trace_sha256=trace_sha256), sort_keys=True,
                      separators=(',', ':'), allow_nan=False) + '\n'


def reject_nonfinite(text):
    raise ValueError('nonfinite process JSON value')


def summary_json(text):
    value = json.loads(text, parse_constant=reject_nonfinite)
    if not isinstance(value, dict):
        raise ValueError('process summary must be an object')
    return value
