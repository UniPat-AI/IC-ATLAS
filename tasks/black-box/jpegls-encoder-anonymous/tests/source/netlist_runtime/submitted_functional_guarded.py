"""Validate raw gate provenance and reference-only qualification before F."""
import hashlib
import importlib.util
from pathlib import Path
import runpy

QUALIFIED_GUARD_SHA = 'a39845ad7fe5b125f085bc67dbd397808bbb03927c5cf3093b96b1eb367387c4'

def check(root, output):
    path = Path(root) / 'netlist_runtime/qualified_gold_guard.py'
    if hashlib.sha256(path.read_bytes()).hexdigest() != QUALIFIED_GUARD_SHA:
        raise RuntimeError('qualified gold guard changed')
    spec = importlib.util.spec_from_file_location('_current_qualified_gold', path)
    guard = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(guard)
    return guard.check(root, output)

if __name__ == '__main__':
    check('/opt/chip', '/logs/verifier/current-gold-check.json')
    runpy.run_path(str(Path(__file__).with_name('submitted_functional_r3.py')), run_name='__main__')
