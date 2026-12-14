"""Private, reproducible pin-driven P preconditioning; no state writes or F changes."""
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

FORMAT = 'chip-existing-cases-power-warmup-receipt-v1'
RULE = 'chip-complete-existing-cases-power-warmup-v1'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return digest(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())


def checked(item):
    p = Path(item['path']).resolve(strict=True)
    with p.open('rb') as f:
        actual = hashlib.file_digest(f, 'sha256').hexdigest()
    if actual != item['sha256']:
        raise ValueError('power warmup artifact changed: ' + str(p))
    return p


def counts(data):
    rows = data.splitlines()
    if not data.endswith(b'\n') or any(not row or row.lstrip().startswith(b'#') for row in rows):
        raise ValueError('fixed complete warmup records require their original canonical rows')
    return len(rows), data.count(b'0') + data.count(b'1')


def prepare(config, profile, storage_rule, original, target_gold, target_rows, target_known):
    """Return full pin input, storage receipt, full fixed gold, and an exact warmup receipt."""
    policy = config['power_warmup']
    if (policy.get('format') != 'chip-fixed-existing-cases-power-warmup-policy-v1'
            or policy.get('rule') != RULE or profile['period_fs'] != policy['period_fs']
            or type(policy.get('prefix')) is not list or not policy['prefix']):
        raise ValueError('fixed complete existing-case warmup policy required')
    raw, gold, prefix_rows, prefix_known, seen = [], [], 0, 0, set()
    for part in policy['prefix']:
        if part['functional_case_id'] in seen:
            raise ValueError('duplicate warmup prefix case')
        seen.add(part['functional_case_id'])
        inp = checked(part['stimulus']).read_bytes()
        expected = checked(part['gold']).read_bytes()
        if counts(inp)[0] != part['rows'] or counts(expected) != (part['rows'], part['known_bits']):
            raise ValueError('complete warmup case counts changed')
        raw.append(inp); gold.append(expected)
        prefix_rows += part['rows']; prefix_known += part['known_bits']
    target = checked(original).read_bytes()
    target_expected = checked(target_gold).read_bytes()
    if (counts(target)[0] != target_rows
            or counts(target_expected) != (target_rows, target_known)):
        raise ValueError('complete target case counts changed')
    raw.append(target); gold.append(target_expected)
    combined, expected = b''.join(raw), b''.join(gold)
    derived, storage = storage_rule.derive(combined, profile['input_format_order'],
            profile['input_formats'], config['power_stimulus_storage_fields'])
    receipt = dict(format=FORMAT, rule=RULE, policy_sha256=canonical(policy),
            prefix=policy['prefix'], period_fs=policy['period_fs'], prefix_rows=prefix_rows,
            target_rows=target_rows, total_rows=prefix_rows + target_rows,
            prefix_known_bits=prefix_known, target_known_bits=target_known,
            total_known_bits=prefix_known + target_known, target_stimulus=original,
            target_gold=target_gold, combined_original_sha256=digest(combined),
            combined_power_stimulus_sha256=digest(derived), combined_gold_sha256=digest(expected),
            prefix_duration_fs=prefix_rows * policy['period_fs'],
            state_override=False, original_target_bytes_unchanged=True)
    return derived, storage, expected, receipt


def actual_window(window, receipt):
    unit_fs = Decimal(str(window['time_unit_s'])) / Decimal('1e-15')
    shift = Decimal(receipt['prefix_duration_fs']) / unit_fs
    if shift != int(shift):
        raise ValueError('warmup duration is not integral in the fixed window timebase')
    result = dict(window)
    for name in ('start_tick', 'end_tick'):
        result[name] += int(shift)
    return result


def replay_comparison(config, receipt, gold_bytes, execution, alignment):
    """Independently compare every fixed prefix/target defined bit in the actual full output."""
    if (execution['original_complete_input_rows'] != receipt['total_rows']
            or alignment['samples'] != receipt['total_rows']
            or execution['stimulus'].get('original_sha256') != receipt['combined_power_stimulus_sha256']):
        raise ValueError('power warmup replay is not complete')
    policy = config['power_warmup']
    comparator_path = checked(policy['comparator'])
    spec = importlib.util.spec_from_file_location('_power_warmup_original_comparator', comparator_path)
    comparator = importlib.util.module_from_spec(spec); spec.loader.exec_module(comparator)
    interface = json.loads(checked(policy['interface']).read_text())
    output = checked(execution['output'])
    with tempfile.TemporaryDirectory(prefix='power-warmup-') as tmp:
        fixed_gold = Path(tmp) / 'expected.samples'; fixed_gold.write_bytes(gold_bytes)
        result = comparator.compare_samples(fixed_gold, output, interface, receipt['total_rows'])
    claimed = alignment.get('power_replay_comparison')
    if (not result['passed'] or not result['full_case_completed']
            or result['defined_bits_compared'] != receipt['total_known_bits']
            or type(claimed) is not dict or claimed.get('passed') is not True
            or claimed.get('samples') != receipt['total_rows']
            or claimed.get('oracle_defined_bits') != receipt['total_known_bits']
            or claimed.get('reference_sha256') != receipt['combined_gold_sha256']
            or claimed.get('output_sha256') != execution['output']['sha256']
            or claimed.get('comparator_sha256') != policy['comparator']['sha256']
            or claimed.get('case_result') != result):
        raise ValueError('power warmup and target defined outputs were not fully checked')
    return dict(qualified=True, total_rows=receipt['total_rows'],
            total_known_bits=receipt['total_known_bits'], original_target_rows=receipt['target_rows'],
            original_target_known_bits=receipt['target_known_bits'],
            actual_full_output_sha256=execution['output']['sha256'],
            fixed_full_gold_sha256=receipt['combined_gold_sha256'],
            independent_comparator_sha256=policy['comparator']['sha256'])
