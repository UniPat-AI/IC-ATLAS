"""Verify the sealed runtime corpus, then run the unchanged functional scorer."""
from pathlib import Path
import hashlib
import json
import os
import re
import sys


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate_release(settings, root=Path('/')):
    def local(value):
        path = Path(value)
        if not path.is_absolute() or '..' in path.parts:
            raise RuntimeError('invalid sealed runtime path')
        return root / str(path).lstrip('/')
    manifest_path = local(settings['manifest_path'])
    if sha(manifest_path) != settings['manifest_sha256']:
        raise RuntimeError('sealed corpus release manifest changed')
    manifest = json.loads(manifest_path.read_text())
    if manifest.get('format') != 'chip-native-corpus-release-v1':
        raise RuntimeError('wrong sealed corpus release format')
    for row in manifest['artifacts']:
        if sha(local(row['path'])) != row['sha256']:
            raise RuntimeError('sealed runtime artifact changed: ' + row['path'])
    entry = json.loads(local('/tests/entry.json').read_text())
    corpus = json.loads(local('/corpus/cases.json').read_text())['cases']
    registry = json.loads(local('/metadata/functional-workload-evidence.json').read_text())
    ids = manifest['case_ids']
    sys.path[:0] = [str(Path(__file__).resolve().parent), '/F-inputs/runtime']
    import rs_auxiliary
    auxiliary = rs_auxiliary.metadata()
    full_ids = ids + [rs_auxiliary.CASE_ID]
    if (len(ids) != len(set(ids)) or entry['expected_cases'] != len(full_ids)
            or entry['case_ids'] != full_ids or registry['case_count'] != len(full_ids)
            or registry['expected_case_ids'] != full_ids
            or [row['id'] for row in corpus] != ids
            or [row['functional_case_id'] for row in registry['cases']] != full_ids
            or [row['id'] for row in manifest['cases']] != ids):
        raise RuntimeError('sealed corpus case set or order changed')
    widths = manifest['output_widths']
    if widths != [8, 1, 1] + [8, 8, 8, 1, 1] * 8:
        raise RuntimeError('sealed native output schema changed')
    gold_row = re.compile(b' '.join(b'[01x]{%d}' % width for width in widths))
    input_row = re.compile(rb'[01] [01] [0-9a-fA-F]{2}(?: [01xXzZ]{8}){4}')
    rows_total = known_total = sample_events = 0
    for declared, case, evidence in zip(manifest['cases'], corpus, registry['cases']):
        name = declared['id']
        if not re.fullmatch(r'[a-zA-Z0-9_]+', name):
            raise RuntimeError('invalid sealed case identifier')
        for suffix, key, pattern in [('.stim', 'stimulus_sha256', input_row),
                                      ('.expected', 'expected_sha256', gold_row)]:
            path = local('/corpus/cases/' + name + suffix)
            data = path.read_bytes()
            if (hashlib.sha256(data).hexdigest() != declared[key]
                    or case[key] != declared[key] or not data.endswith(b'\n')
                    or data.count(b'\n') != declared['rows']
                    or any(not pattern.fullmatch(line) for line in data.splitlines())):
                raise RuntimeError('sealed case bytes or format changed: ' + name + suffix)
            if suffix == '.expected':
                known = data.count(b'0') + data.count(b'1')
                if (known != declared['known_bits']
                        or evidence['oracle_gold_sha256'] != declared[key]
                        or evidence['oracle_defined_bits'] != known):
                    raise RuntimeError('sealed known-bit denominator changed: ' + name)
            elif evidence['raw_stimulus_sha256'] != declared[key]:
                raise RuntimeError('sealed stimulus identity changed: ' + name)
        if (case['cycles'] != declared['rows'] or evidence['samples'] != declared['rows']
                or evidence['sample_events'] != declared['sample_events']):
            raise RuntimeError('sealed sampling denominator changed: ' + name)
        rows_total += declared['rows']
        known_total += declared['known_bits']
        sample_events += declared['sample_events']
    if (rows_total != manifest['rows'] or known_total != manifest['known_bits']
            or sample_events != manifest['sample_events']):
        raise RuntimeError('sealed complete corpus totals changed')
    extra = registry['cases'][-1]
    if (extra['canonical_stimulus_sha256'] != auxiliary['canonical_stimulus_sha256']
            or extra['oracle_gold_sha256'] != auxiliary['files']['gold.expected']
            or extra['samples'] != auxiliary['rows'] or extra['cycles'] != auxiliary['cycles']):
        raise RuntimeError('auxiliary case differs from final functional registry')
    return {'auxiliary': auxiliary, 'format': 'chip-native-corpus-release-check-v1', 'passed': True,
            'manifest_sha256': settings['manifest_sha256'], 'case_ids': ids,
            'rows': rows_total, 'known_bits': known_total, 'sample_events': sample_events,
            'author_production_proof': manifest['author_production_proof']}


def main():
    here = Path(__file__).resolve().parent
    settings = json.loads((here / 'current-gold-settings.json').read_text())
    result = validate_release(settings)
    output = Path(settings['output'])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + '\n')
    argv = ['/usr/bin/python3', '-B', str(here / 'functional_grade.py'), *sys.argv[1:]]
    os.execv(argv[0], argv)


if __name__ == '__main__':
    main()
