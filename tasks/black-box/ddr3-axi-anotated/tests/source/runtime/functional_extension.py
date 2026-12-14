"""Exact legacy workload projection; no testcase, time, bit or P-window omission."""
from pathlib import Path
import copy
import hashlib
import json


def verify_legacy_manifest(manifest, expected_sha256):
    contract = json.loads(Path('/opt/chip/ppa_private/functional-extension.json').read_text())
    if contract['format'] != 'chip-exact-legacy-functional-manifest-projection-v1':
        raise RuntimeError('unsupported workload extension contract')
    if expected_sha256 != contract['legacy_manifest_sha256']:
        raise RuntimeError('workload does not bind the recorded legacy manifest')
    count = contract['legacy_case_count']
    if manifest['expected_cases'] != count + len(contract['added_cases']):
        raise RuntimeError('functional extension denominator changed')
    extension = manifest['cases'][count:]
    if [case['name'] for case in extension] != contract['added_cases']:
        raise RuntimeError('functional extension case identities changed')
    projected = copy.deepcopy(manifest)
    projected['expected_cases'] = count
    projected['cases'] = projected['cases'][:count]
    original_bytes = (json.dumps(projected, indent=2) + '\n').encode()
    if hashlib.sha256(original_bytes).hexdigest() != expected_sha256:
        raise RuntimeError('an original complete functional case or manifest field changed')
    return True
