"""Deterministic external-driver declarations for the private P testbench only.

The original testbench is hash-pinned. Only explicit inventory declaration
lines change; every procedural statement and every event time is retained.
No core signal, vendor model, VCD, functional source or state is modified.
"""
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
RULE = 'chip-power-only-external-driver-startup-v1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    p = Path(path).resolve(strict=True)
    return {'path': str(p), 'sha256': sha(p)}


def derive(source):
    inventory_path = HERE / 'power-startup-inventory.json'
    policy_path = HERE / 'power-startup-policy.json'
    inventory = json.loads(inventory_path.read_text())
    if sha(policy_path) != inventory['policy_sha256']:
        raise ValueError('P startup policy differs from the approved inventory')
    if hashlib.sha256(source.encode()).hexdigest() != inventory['original_testbench_sha256']:
        raise ValueError('P startup requires the exact frozen functional testbench')
    output = source
    for edit in inventory['declaration_edits']:
        old, new = edit['original'], edit['power']
        if output.splitlines().count(old) != 1 or new in output.splitlines():
            raise ValueError('P startup declaration inventory is not unique')
        output = output.replace(old + '\n', new + '\n', 1)
    # The inverse is an independent assertion that no procedural text moved.
    restored = output
    for edit in reversed(inventory['declaration_edits']):
        restored = restored.replace(edit['power'] + '\n', edit['original'] + '\n', 1)
    if restored != source:
        raise ValueError('P startup changed text outside declaration inventory')
    record = {'format': RULE, 'source_testbench_sha256': inventory['original_testbench_sha256'],
              'power_testbench_sha256': hashlib.sha256(output.encode()).hexdigest(),
              'transform': ref(__file__), 'inventory': ref(inventory_path), 'policy': ref(policy_path),
              'declaration_edits': inventory['declaration_edits'], 'inverse_exact': True,
              'procedural_assignments_and_timestamps_unchanged': True,
              'new_clock_edges': 0, 'phase_shift_fs': 0, 'internal_state_assignments': 0}
    return output, record


def write(source, output):
    text, record = derive(Path(source).read_text())
    Path(output).write_text(text)
    return record


def verify(source, output, record):
    text, expected = derive(source)
    if Path(output).read_text() != text or record != expected:
        raise ValueError('P startup TB/receipt differs from independent regeneration')
    return expected


def compile_typed(cycle, *args, **kwargs):
    """Use a private loaded producer; retain its original file and F entry point."""
    original_renderer = cycle.testbench
    def render(*a, **k):
        return derive(original_renderer(*a, **k))[0]
    cycle.testbench = render
    try:
        profile = cycle.compile_model(*args, **kwargs)
    finally:
        cycle.testbench = original_renderer
    interface, clock = profile['interface'], profile['clock_port']
    original = original_renderer(interface, clock, profile['input_formats'])
    _, startup = derive(original)
    receipt_path = Path(profile['compile_receipt']['path'])
    receipt = json.loads(receipt_path.read_text())
    tb = Path(receipt['inputs'][-1]['path'])
    verify(original, tb, startup)
    receipt['power_startup'] = startup
    receipt['power_startup_testbench'] = ref(tb)
    receipt_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    profile['compile_receipt'] = ref(receipt_path)
    profile['power_startup'] = startup
    profile['late_input_initialization'] = 'P_only_zero_declarations_before_initial_processes'
    (receipt_path.parent / 'model-profile.json').write_text(json.dumps(profile, indent=2, sort_keys=True) + '\n')
    return profile
