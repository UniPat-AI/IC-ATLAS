"""Validate the trusted release and every complete hidden case before simulation."""
import hashlib
import json
from pathlib import Path

from canonical_input import canonical_full_input
from integrity_trace_io import trace_rows


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_suite(runtime, *, hidden='/opt/grader', entry='/tests/entry.json'):
    runtime, hidden = Path(runtime).resolve(), Path(hidden).resolve()
    entry = json.loads(Path(entry).read_text())
    release_path = runtime/'release-manifest.json'
    if _sha(release_path) != entry['release_manifest_sha256']:
        raise ValueError('trusted release manifest checksum differs')
    release = json.loads(release_path.read_text())
    if release.get('format') != 'chip-pin-runtime-release-v1':
        raise ValueError('unsupported trusted release')
    roots = dict(runtime=runtime, hidden=hidden, ppa_private=runtime/'ppa_private')
    for reference in release['files']:
        root = roots[reference['scope']].resolve()
        path = (root/reference['path']).resolve()
        if not path.is_relative_to(root) or _sha(path) != reference['sha256']:
            raise ValueError('trusted release file differs: '+reference['path'])
    interface = json.loads((runtime/'interface.json').read_text())
    configuration = json.loads((runtime/'ppa_private/canonical-configuration.json').read_text())
    if configuration['context']['interface'] != interface:
        raise ValueError('canonical/public pin schemas differ')
    suite = json.loads((hidden/'cases.json').read_text())
    registry = json.loads((runtime/'ppa_private/functional-workload-evidence.json').read_text())
    ids = entry['case_ids']
    if (not isinstance(suite, list) or not suite or len(ids) != len(set(ids))
            or [case['name'] for case in suite] != ids
            or registry['expected_case_ids'] != ids
            or entry['expected_cases'] != len(ids)
            or release['case_count'] != len(ids)):
        raise ValueError('complete hidden case identity/order differs')
    facts = {case['functional_case_id']: case for case in registry['cases']}
    if len(facts) != len(ids) or set(facts) != set(ids):
        raise ValueError('independent case registry differs')
    inputs = [name for name in interface['inputs'] if name != 'clk']
    total_samples = total_bits = 0
    for case in suite:
        trace, fact = case['trace'], facts[case['name']]
        samples = bits = 0
        if trace['format'] != release['trace_format'] or trace['sha256'] != fact['oracle_gold_sha256']:
            raise ValueError('hidden gold identity differs')
        for _, fields in trace_rows(hidden, trace, interface, input_pins=inputs):
            samples += 1
            bits += sum(fields[index].bit_count() for index in range(1, len(fields), 2))
        if samples != fact['samples'] or bits != fact['oracle_defined_bits']:
            raise ValueError('hidden samples/defined bits differ')
        if canonical_full_input(hidden/trace['file'], configuration=configuration) != fact['canonical_stimulus_sha256']:
            raise ValueError('complete ordered hidden stimulus differs')
        total_samples += samples
        total_bits += bits
    if (total_samples != release['sample_count'] or total_bits != release['defined_bits']):
        raise ValueError('complete release sample/defined-bit totals differ')
    return dict(case_count=len(ids), sample_count=total_samples, defined_bits=total_bits)
