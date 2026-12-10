"""Runtime integrity of a privately sealed complete oracle-gold release.

The authoring raw-output/qualification proof is retained outside the runtime
package. This reader checks its trusted final artifacts, not that generation
process again. Candidate and oracle use the same reader and comparator.
"""
from pathlib import Path
import hashlib
import importlib.util
import json
import re

SHA = re.compile(r'[0-9a-f]{64}\Z')
GUARD_FORMAT = 'chip-current-verified-netlist-gold-check-v1'
RELEASE_FORMAT = 'chip-trusted-complete-gold-release-v1'
QUALIFICATION_RULE = 'chip-sram-request-enable-and-v1-valid-qualified-fields-v1'
QUALIFICATION_SHA256 = '7e97ebf45b68a7aac21f7d45c3ff8eebc0ddff62a3c18d75e8ad1beaf40ed7db'

def require(value, message):
    if not value:
        raise RuntimeError(message)

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def _digest(value, label):
    require(type(value) is str and SHA.fullmatch(value) is not None,
            'invalid trusted SHA256: ' + label)
    return value

def artifact(path):
    path = Path(path)
    require(path.is_absolute() and path.is_file() and not path.is_symlink(),
            'absolute regular trusted artifact required')
    return {'path': str(path), 'sha256': sha(path)}

def _json(path):
    path = Path(path)
    require(path.is_absolute() and path.is_file() and not path.is_symlink(),
            'ordinary trusted JSON required: ' + str(path))
    def pairs(rows):
        result = {}
        for key, value in rows:
            require(key not in result, 'duplicate key in trusted JSON: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise RuntimeError('nonfinite trusted JSON: ' + value)
    value = json.loads(path.read_text(), object_pairs_hook=pairs, parse_constant=invalid)
    require(type(value) is dict, 'trusted JSON object required')
    return value

def _new(path, value):
    path = Path(path)
    require(path.is_absolute(), 'absolute new private output required')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as stream:
        json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
        stream.write('\n')
    return artifact(path)

def _relative(root, relative):
    root = Path(root).resolve()
    require(type(relative) is str and relative, 'package-relative gold path required')
    path = Path(relative)
    require(not path.is_absolute() and '..' not in path.parts and path.parts,
            'gold path escapes private package')
    candidate = root / path
    require(not candidate.is_symlink() and candidate.resolve().is_relative_to(root)
            and candidate.is_file(), 'current gold must be an ordinary package artifact')
    return candidate

def _ids(values, label):
    require(type(values) is list and values and all(type(x) is str and x for x in values)
            and len(values) == len(set(values)), 'invalid complete case list: ' + label)
    return values

def _count(value, label, *, positive=False):
    require(type(value) is int and value >= (1 if positive else 0), 'invalid count: ' + label)
    return value

def _check_expected(binding, expected):
    require(type(binding) is dict and type(expected) is dict and expected,
            'explicit expected producer binding required')
    for key, value in expected.items():
        require(binding.get(key) == _digest(value, key), 'different sealed producer: ' + key)

def _checked(ref):
    require(type(ref) is dict and set(ref) == {'path', 'sha256'}, 'exact release artifact required')
    path = Path(ref['path'])
    require(path.is_absolute() and path.is_file() and not path.is_symlink()
            and sha(path) == _digest(ref['sha256'], str(path)), 'released artifact changed: ' + str(path))
    return path

def _stable(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode()

def validate_current(*, release_path, release_sha256, gold_root,
                     expected_case_ids, expected_producer_binding, output=None):
    """Preserve the scoring guard ABI using exact sealed final-artifact checks."""
    path = _checked({'path': release_path, 'sha256': release_sha256})
    release = _json(path)
    require(release.get('format') == RELEASE_FORMAT and
            release.get('producer') == 'verified_oracle_netlist', 'trusted oracle release required')
    expected = _ids(expected_case_ids, 'runtime scoring denominator')
    require(release.get('case_ids') == expected and release.get('case_count') == len(expected),
            'released complete case order/denominator differs')
    _check_expected(release.get('producer_binding'), expected_producer_binding)
    refs = release.get('artifacts')
    require(type(refs) is dict and set(refs) == {
        'case_manifest', 'canonical_api', 'canonical_descriptor', 'canonical_policy',
        'current_registry', 'native_parser', 'comparator', 'runtime_config'},
        'complete runtime integrity references required')
    checked = {key: _checked(ref) for key, ref in refs.items()}
    case_manifest = _json(checked['case_manifest'])
    require([row['id'] for row in case_manifest['cases']] == expected and
            case_manifest.get('count') == len(expected), 'runtime case manifest differs from release')
    registry = _json(checked['current_registry'])
    require(registry.get('expected_case_ids') == expected, 'current registry order differs from release')
    require(registry.get('oracle_origin') == 'verified_oracle_netlist' and
            registry.get('oracle_netlist_sha256') == release['producer_binding']['functional_netlist_sha256'],
            'released registry must identify the verified oracle netlist')
    registered = {row['functional_case_id']: row for row in registry['cases']}
    require(len(registered) == len(expected) and set(registered) == set(expected),
            'current release registry is incomplete')
    descriptor = _json(checked['canonical_descriptor'])
    require(descriptor['configuration_context_sha256'] == release['configuration_context_sha256'],
            'canonical descriptor context changed')
    require(_stable(_json(checked['runtime_config'])['ports']) == _stable(release['ports']),
            'runtime interface changed')
    rule = release.get('output_qualification')
    require(type(rule) is dict and rule.get('rule') == QUALIFICATION_RULE and
            hashlib.sha256(_stable(rule)).hexdigest() == release.get('output_qualification_sha256')
            == QUALIFICATION_SHA256,
            'released known-zero output qualification changed')
    widths = rule['widths']
    require(widths == [1, 1, 1, 16, 16, 1, 9, 9, 34, 1, 1, 8, 8, 36, 1, 1, 7, 7, 34, 1, 1, 9, 9, 34, 1, 1, 8, 8, 36, 1, 1, 7, 7, 34, 1, 1],
            'released native output format changed')
    require(release.get('mechanical_protocol') == dict(cycle_ns=10,
        sample_offsets_ns=[4, 9], native_gold_records_per_cycle=1),
        'released original drive/sample protocol changed')
    spec = importlib.util.spec_from_file_location('_released_native_parser', checked['native_parser'])
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    rows = release.get('cases')
    require(type(rows) is list and [row.get('case_id') for row in rows] == expected,
            'released case records are incomplete or reordered')
    results = []
    for row, case in zip(rows, case_manifest['cases']):
        cid = row['case_id']
        require(row['input']['path'] == case['stimulus'] and row['gold']['path'] == case['expected'],
                'released scoring paths changed: ' + cid)
        source = _relative(gold_root, row['input']['path'])
        gold = _relative(gold_root, row['gold']['path'])
        require(sha(source) == _digest(row['input']['sha256'], cid + ' input') == case['stimulus_sha256'],
                'released complete stimulus changed: ' + cid)
        require(sha(gold) == _digest(row['gold']['sha256'], cid + ' gold') == case['expected_sha256'],
                'released final gold changed: ' + cid)
        config, inputs = parser.parse_stimulus(source.read_text('ascii'))
        require(config == case['config'] == release['configuration'], 'released fixed input header changed')
        samples = _count(row['samples'], cid + ' samples', positive=True)
        require(len(inputs) == samples == case['rows'], 'released complete input sample count changed: ' + cid)
        known = records = 0
        with gold.open('r', encoding='ascii') as stream:
            for line in stream:
                fields = line.split()
                require(len(fields) == len(widths) and all(
                    len(field) == width and set(field) <= set('01xz')
                    for field, width in zip(fields, widths)), 'released gold format changed: ' + cid)
                records += 1
                known += sum(field.count('0') + field.count('1') for field in fields)
        require(records == samples and known == _count(row['defined_bits'], cid + ' known bits'),
                'released gold samples/known bits changed: ' + cid)
        fact = registered[cid]
        require(fact['samples'] == samples and fact['oracle_defined_bits'] == known and
                fact['oracle_gold_sha256'] == row['gold']['sha256'] and
                fact['canonical_stimulus_sha256'] == row['canonical_stimulus_sha256'],
                'released canonical registry changed: ' + cid)
        results.append(dict(case_id=cid, samples=samples, defined_bits=known,
            canonical_stimulus_sha256=row['canonical_stimulus_sha256'],
            gold=artifact(gold), payload_sha256=row['gold']['sha256']))
    require(sum(row['samples'] for row in results) == release['total_samples'] and
            sum(row['defined_bits'] for row in results) == release['current_defined_bits'],
            'released full sample/known-bit totals changed')
    require(sha(path) == release_sha256 and all(sha(checked[key]) == ref['sha256']
            for key, ref in refs.items()), 'released integrity inputs changed during validation')
    result = dict(format=GUARD_FORMAT, passed=True, producer='verified_oracle_netlist',
        producer_manifest=artifact(path), producer_binding=release['producer_binding'],
        case_ids=expected, case_count=len(expected), cases=results,
        current_defined_bits=release['current_defined_bits'],
        validation_stage='runtime_sealed_release_integrity',
        all_current_release_artifacts_checked=True,
        authoring_production_proof=release['authoring_production_proof'])
    if output is not None:
        _new(Path(output).absolute(), result)
    return result
