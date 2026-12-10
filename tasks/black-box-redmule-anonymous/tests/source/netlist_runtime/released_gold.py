"""Authenticate the exact released native D/R targets; authoring proof stays private."""
from copy import deepcopy
from pathlib import Path
import gzip
import hashlib
import json
import re

GUARD_FORMAT = 'chip-current-verified-netlist-gold-check-v1'
_SHA = re.compile(r'[0-9a-f]{64}\Z')


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def artifact(path):
    path = Path(path)
    require(path.is_absolute() and path.is_file() and not path.is_symlink(),
            'ordinary absolute released artifact required')
    return dict(path=str(path), sha256=sha(path))


def document(path):
    artifact(path)
    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, 'duplicate released JSON key')
            result[key] = value
        return result
    def bad_constant(value):
        raise RuntimeError('nonfinite released JSON value')
    result = json.loads(Path(path).read_text(), object_pairs_hook=pairs, parse_constant=bad_constant)
    require(type(result) is dict, 'released JSON object required')
    return result


def checked(ref):
    require(type(ref) is dict and type(ref.get('sha256')) is str
            and _SHA.fullmatch(ref['sha256']) is not None, 'exact released SHA256 required')
    path = Path(ref['path'])
    require(artifact(path)['sha256'] == ref['sha256'], 'released dependency changed')
    return path


def relative(root, name):
    require(type(name) is str and name, 'released relative gold path required')
    rel = Path(name)
    require(not rel.is_absolute() and '..' not in rel.parts, 'released gold escapes package')
    path = root / rel
    require(not path.is_symlink() and path.resolve().is_relative_to(root), 'released gold escapes package')
    artifact(path)
    return path


def ids(values):
    require(type(values) is list and values and all(type(v) is str and v for v in values)
            and len(values) == len(set(values)), 'complete unique released case IDs required')
    return values


def count(value):
    require(type(value) is int and value >= 0, 'nonnegative released count required')
    return value


def validate_current(*, producer_path, gold_root, historical_registry_path,
                     expected_case_ids, expected_producer_binding, output=None):
    """Keep the native caller ABI; the registry is the current qualified registry."""
    root = Path(gold_root).resolve(strict=True)
    expected = ids(expected_case_ids)
    release = document(producer_path)
    require(release.get('format') == 'chip-native-event-gold-release-v1'
            and release.get('producer') == 'verified_oracle_netlist_then_output_qualification'
            and release.get('sampling_and_input_rows_unchanged') is True,
            'explicit final native gold release required')
    require(release.get('case_ids') == expected, 'released case identity/order differs')
    binding = release['producer_binding']
    require(type(binding) is dict and type(expected_producer_binding) is dict
            and expected_producer_binding, 'explicit qualified producer identity required')
    for key, value in expected_producer_binding.items():
        require(type(value) is str and _SHA.fullmatch(value) is not None and binding.get(key) == value,
                'released producer differs from verified hardware: ' + key)
    inputs = {str(Path(producer_path)): sha(producer_path)}
    def doc(ref):
        path = checked(ref)
        inputs[str(path)] = ref['sha256']
        return document(path)
    registry_path = checked(release['registry'])
    require(registry_path == Path(historical_registry_path), 'runtime uses a different qualified registry')
    registry = doc(release['registry'])
    interface = doc(release['interface'])
    qualification = doc(release['qualification'])
    corpus = doc(release['corpus'])
    require(sha(root / 'corpus.json') == release['corpus']['sha256'], 'hidden corpus manifest changed')
    inputs[str(root / 'corpus.json')] = release['corpus']['sha256']
    require(registry['expected_case_ids'] == expected
            and [r['functional_case_id'] for r in registry['cases']] == expected
            and [r['name'] for r in corpus['cases']] == expected
            and [r['case_id'] for r in release['cases']] == expected,
            'released case set/order or denominator changed')
    require(qualification['interface_sha256'] == release['interface']['sha256']
            and corpus['interface_sha256'] == release['interface']['sha256']
            and corpus['output_qualification_sha256'] == release['qualification']['sha256'],
            'released interface/qualification differs')
    require(set(interface) == {'inputs', 'outputs'}, 'native interface must contain inputs and outputs')
    for group in ('inputs', 'outputs'):
        require(type(interface[group]) is dict and interface[group]
                and all(type(n) is str and n and type(w) is int and w > 0
                        for n, w in interface[group].items()), 'invalid released interface')
    require(not set(interface['inputs']) & set(interface['outputs']), 'overlapping native input/output')
    index = {name: n for n, name in enumerate(interface['outputs'])}
    groups = qualification['groups']
    for group in groups:
        require(interface['outputs'].get(group['qualifier']) == 1 and type(group['data']) is list
                and group['data'] and len(group['data']) == len(set(group['data']))
                and all(p in index and p != group['qualifier'] for p in group['data']),
                'invalid released output qualification')
    checked_rows = []
    for row, fact, case in zip(release['cases'], registry['cases'], corpus['cases']):
        name = row['case_id']; path = relative(root, row['gold']['path'])
        digest = sha(path)
        require(digest == row['gold']['sha256'] == fact['oracle_gold_sha256'] == case['compressed_sha256']
                and row['gold']['path'] == case['file'], 'released final gold identity changed: ' + name)
        inputs[str(path)] = digest
        samples = drives = known = 0
        payload = hashlib.sha256(); drives_hash = hashlib.sha256(); last_time = -1
        with gzip.open(path, 'rb') as stream:
            for number, raw in enumerate(stream):
                require(len(raw) <= 65536 and raw.endswith(b'\n'), 'invalid released native row boundary')
                payload.update(raw)
                fields = raw.split()
                require(len(fields) >= 3 and fields[0] in (b'D', b'R') and fields[1].isdigit(),
                        'invalid released native event row')
                stamp = int(fields[1]); require(stamp >= last_time, 'native event order changed')
                last_time = stamp
                if number == 0:
                    require(fields[0] == b'D' and stamp == 0, 'native first drive changed')
                direction = 'inputs' if fields[0] == b'D' else 'outputs'
                words = fields[2:]; widths = interface[direction].values()
                require(len(words) == len(interface[direction]), 'native port field count changed')
                alphabet = b'01' if direction == 'inputs' else b'01x'
                require(all(len(word) == width and all(ch in alphabet for ch in word)
                            for word, width in zip(words, widths)), 'invalid native bit field')
                if direction == 'inputs':
                    drives += 1; drives_hash.update(raw)
                else:
                    samples += 1; known += sum(word.count(b'0') + word.count(b'1') for word in words)
                    for group in groups:
                        if words[index[group['qualifier']]] == b'0':
                            require(all(words[index[p]] == b'x' * interface['outputs'][p] for p in group['data']),
                                    'released inactive payload is not qualified')
        require(drives == count(row['drives']) == case['drives']
                and samples == count(row['samples']) == fact['samples'] == case['samples']
                and known == count(row['defined_bits']) == fact['oracle_defined_bits'] == case['oracle_defined_bits']
                and payload.hexdigest() == row['payload_sha256'] == case['uncompressed_sha256']
                and drives_hash.hexdigest() == row['input_rows_sha256']
                and row['canonical_stimulus_sha256'] == fact['canonical_stimulus_sha256'],
                'released event/sample/known-bit/input accounting changed: ' + name)
        checked_rows.append(dict(case_id=name, samples=samples, defined_bits=known,
            gold=artifact(path), payload_sha256=payload.hexdigest(),
            canonical_stimulus_sha256=row['canonical_stimulus_sha256']))
    require(all(sha(path) == digest for path, digest in inputs.items()),
            'released target changed during validation')
    result = dict(format=GUARD_FORMAT, passed=True, producer=release['producer'],
        producer_manifest=artifact(producer_path), historical_registry=artifact(historical_registry_path),
        producer_binding={key: binding[key] for key in expected_producer_binding},
        case_ids=expected, case_count=len(checked_rows), cases=checked_rows,
        current_defined_bits=sum(r['defined_bits'] for r in checked_rows),
        output_qualification=release['qualification'], release_integrity_checked=True,
        source_derivation_proof_sha256=release['authoring_proof_sha256'],
        qualified_bits_are_explicit_scoring_change=True, original_events_and_samples_preserved=True)
    if output is not None:
        with Path(output).open('x') as stream:
            json.dump(result, stream, indent=2, sort_keys=True, allow_nan=False); stream.write('\n')
    return result


def validate_same_gold_registry(check, historical_registry_path):
    require(type(check) is dict and check.get('passed') is True
            and check.get('format') == GUARD_FORMAT, 'validated current release required')
    require(check.get('historical_registry') == artifact(historical_registry_path),
            'qualified registry differs from checked release')
    registry = document(historical_registry_path)
    require(registry['expected_case_ids'] == check['case_ids'], 'functional denominator differs')
    require([r['functional_case_id'] for r in registry['cases']] == check['case_ids'], 'registry order differs')
    for row, fact in zip(check['cases'], registry['cases']):
        require(fact['oracle_gold_sha256'] == row['gold']['sha256']
                and row['samples'] == fact['samples'] and row['defined_bits'] == fact['oracle_defined_bits'],
                'current gold differs from qualified registry')
    return registry


def validate_report_targets(report, check):
    require(type(check) is dict and check.get('passed') is True
            and check.get('format') == GUARD_FORMAT, 'validated current gold check required')
    require(type(report) is dict and type(report.get('cases')) is list,
            'complete original functional report required')
    require([r.get('name') for r in report['cases']] == check['case_ids'],
            'functional report denominator/order differs from current gold')
    for row, fact in zip(report['cases'], check['cases']):
        require(type(row.get('passed')) is bool and row.get('evaluated', True) is True
                and row.get('samples') == fact['samples'], 'incomplete original F verdict')
        require(type(row.get('current_reference')) is dict
                and row['current_reference'].get('sha256') == fact['gold']['sha256'],
                'functional comparator used different current gold')
        require(type(row.get('defined_bits')) is int and row['defined_bits'] == fact['defined_bits'],
                'functional comparator used different known bits')
        require(not row.get('error') and not row.get('infrastructure_error'),
                'functional infrastructure failure cannot be attached')
    result = deepcopy(report)
    result['current_gold_production'] = deepcopy(check)
    result['current_gold_origin'] = 'verified_oracle_netlist'
    result['historical_registry_role'] = 'Exact immutable qualified current targets; authoring source proof retained outside runtime.'
    return result
