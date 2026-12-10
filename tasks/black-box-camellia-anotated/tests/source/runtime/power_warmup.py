"""P-only fixed real-pin preconditioning; independent of candidate architecture.

The complete existing prefix and complete target retain their original bytes
and gold. There are no state writes, candidate feedback, changed data bits or
window searches. Native readers reconstruct and compare the entire execution.
"""
import hashlib
import json
from pathlib import Path

FORMAT = 'chip-c017-fixed-real-pin-power-warmup-receipt-v1'
POLICY_FORMAT = 'chip-c017-existing-whole-case-power-warmup-v1'
RULE = 'same_fixed_true_pin_prefix_then_unchanged_target'

def sha(data):
    return hashlib.sha256(data).hexdigest()

def checked(item):
    p = Path(item['path']).resolve(strict=True)
    data = p.read_bytes()
    if sha(data) != item['sha256']:
        raise ValueError('Fixed power warmup artifact changed: ' + str(p))
    return data

def rows(data, width):
    if not data.endswith(b'\n'):
        raise ValueError('Complete LF-terminated warmup/target rows required')
    values = data.splitlines()
    if not values or any(len(x) != width or set(x) - set(b'01xz') for x in values):
        raise ValueError('Malformed fixed whole-pin warmup/target rows')
    return values

def derive(policy, original, power_body, target_gold):
    if (policy.get('format') != POLICY_FORMAT or policy.get('rule') != RULE
            or policy.get('row_period_ns') != 25):
        raise ValueError('Exact fixed real-pin warmup policy required')
    prefix = checked(policy['prefix_stimulus'])
    prefix_gold = checked(policy['prefix_gold'])
    pr, pg = rows(prefix, 390), rows(prefix_gold, 129)
    src, body, gold = Path(original).read_bytes(), Path(power_body).read_bytes(), Path(target_gold).read_bytes()
    sr, br, gr = rows(src, 390), rows(body, 390), rows(gold, 129)
    if (src != body or len(sr) != len(br) or len(sr) != len(gr)
            or any(set(x) - set(b'01') for x in pr + br)):
        raise ValueError('This boundary has no storage response fill; complete binary original inputs must be unchanged')
    prefix_known = sum(x.count(b'0') + x.count(b'1') + x.count(b'z') for x in pg)
    if (len(pr) != len(pg) or len(pr) != policy.get('prefix_rows')
            or prefix_known != policy.get('prefix_known_bits')
            or policy.get('prefix_duration_ns') != len(pr) * 25):
        raise ValueError('Complete fixed prefix counts/time changed')
    combined, expected = prefix + body, prefix_gold + gold
    receipt = dict(format=FORMAT, rule=RULE,
        policy_sha256=sha(json.dumps(policy, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()),
        prefix_case_id=policy['prefix_case_id'], prefix_stimulus=policy['prefix_stimulus'], prefix_gold=policy['prefix_gold'],
        prefix_rows=len(pr), prefix_known_bits=prefix_known, target_rows=len(br),
        target_known_bits=sum(x.count(b'0') + x.count(b'1') + x.count(b'z') for x in gr),
        total_rows=len(pr) + len(br), original_stimulus_sha256=sha(src), target_power_stimulus_sha256=sha(body),
        target_gold_sha256=sha(gold), prepared_stimulus_sha256=sha(combined), prepared_gold_sha256=sha(expected),
        prefix_duration_ns=len(pr) * 25, row_period_ns=25,
        state_writes=False, candidate_feedback=False, original_target_bytes_unchanged=True)
    return combined, expected, receipt

def write(policy_path, original, power_body, target_gold, stimulus_path, gold_path, receipt_path):
    policy = json.loads(Path(policy_path).read_text())
    data, expected, receipt = derive(policy, original, power_body, target_gold)
    Path(stimulus_path).write_bytes(data)
    Path(gold_path).write_bytes(expected)
    Path(receipt_path).write_text(json.dumps(receipt, sort_keys=True, indent=2) + '\n')
    return receipt

def verify(policy, original, power_body, target_gold, prepared_stimulus, prepared_gold, receipt_path):
    data, expected, receipt = derive(policy, original, power_body, target_gold)
    if (Path(prepared_stimulus).read_bytes() != data or Path(prepared_gold).read_bytes() != expected
            or json.loads(Path(receipt_path).read_text()) != receipt):
        raise ValueError('Prepared P input/gold/receipt does not exactly reconstruct from fixed real prefix and original target')
    return receipt

def actual_window(window, receipt):
    if window.get('time_unit_s') not in (1e-15, '0.000000000000001', '1e-15'):
        raise ValueError('Original whole-pin femtosecond window required')
    shift = receipt['prefix_duration_ns'] * 1000000
    result = dict(window)
    for key in ('start_tick', 'end_tick'):
        if type(window.get(key)) is not int:
            raise ValueError('Integer original window required')
        result[key] += shift
    return result
