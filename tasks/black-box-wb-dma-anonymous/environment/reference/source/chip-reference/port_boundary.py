"""Private name-only adapter; the native engine keeps its exact original harness."""
import json
from output_visibility import qualify
from pathlib import Path
_PORTS = json.loads(Path(__file__).with_name('port-boundary.json').read_text())

def native_inputs(pins):
    if pins is None:
        return None
    if not isinstance(pins, dict):
        raise ValueError('pins must be an object')
    if set(pins) - set(_PORTS['inputs']):
        raise ValueError('only public input pins may be driven')
    return {_PORTS['inputs'][name]: value for name, value in pins.items()}

def public_snapshot(snapshot):
    return dict(snapshot, outputs=qualify({_PORTS['outputs'][name]: value for name, value in snapshot['outputs'].items()}))

class PortBoundary:
    def __init__(self, engine):
        self._engine = engine
    def __getattr__(self, name):
        return getattr(self._engine, name)
    @property
    def snapshot(self):
        return public_snapshot(self._engine.snapshot)
    def validate_pins(self, pins):
        return self._engine.validate_pins(native_inputs(pins))
    def drive(self, pins):
        return public_snapshot(self._engine.drive(native_inputs(pins)))
    def advance_fs(self, fs):
        return public_snapshot(self._engine.advance_fs(fs))
    def read(self):
        return public_snapshot(self._engine.read())
    def close(self):
        return self._engine.close()
