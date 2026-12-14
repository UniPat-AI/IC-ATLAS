"""Authenticate an immutable released oracle corpus; source audits stay at author/seal time."""
import hashlib,importlib.util,json,re
from pathlib import Path

RELEASE_SHA256 = '5bb00c4dcd7be416d0ded6ba45fa241695c14c3852fc61a0a814ba98c232b4fa'

def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()

def need(value, message):
    if not value:
        raise RuntimeError(message)

def document(path):
    path = Path(path)
    need(path.is_file() and not path.is_symlink(), 'ordinary trusted release artifact required')
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, 'duplicate trusted release JSON key')
            result[key] = value
        return result
    def invalid(value):
        raise RuntimeError('nonfinite trusted release JSON value')
    result = json.loads(path.read_text(), object_pairs_hook=pairs, parse_constant=invalid)
    need(type(result) is dict, 'trusted release object required')
    return result

def relative(root, name):
    root = Path(root).resolve()
    need(type(name) is str and name and Path(name).name == name, 'flat released corpus filename required')
    path = root / name
    need(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root),
         'ordinary released corpus artifact required')
    return path

def release(private):
    path = Path(private) / 'functional-release.json'
    need(sha(path) == RELEASE_SHA256, 'fixed trusted functional release manifest changed')
    value = document(path)
    need(value.get('format') == 'chip-fixed-qualified-oracle-release-v1', 'wrong functional release format')
    return value

def _configuration(private, manifest):
    private = Path(private)
    descriptor = private / 'canonical-configuration.json'
    reader = private / 'canonical_input.py'
    need(sha(descriptor) == manifest['descriptor_sha256'] and sha(reader) == manifest['canonical_reader_sha256'],
         'frozen descriptor or canonical reader changed')
    spec = importlib.util.spec_from_file_location('_fixed_release_canonical', reader)
    canonical = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(canonical)
    configuration = canonical.load_configuration(descriptor_path=descriptor, task_kind='verilog_ethernet')
    need(configuration['configuration_context_sha256'] == manifest['configuration_context_sha256']
         and configuration['canonical_stimulus_policy_sha256'] == manifest['canonical_stimulus_policy_sha256'],
         'frozen canonical context or policy changed')
    return canonical, configuration

def frozen_configuration(private):
    """The exact source-verified descriptor is fixed by the immutable release."""
    return _configuration(private, release(private))

def check(private, hidden, expected_ids):
    private, hidden = Path(private), Path(hidden)
    manifest = release(private)
    ids = manifest['expected_case_ids']
    need(type(expected_ids) is list and expected_ids == ids and len(set(ids)) == len(ids)
         and len(ids) == manifest['case_count'], 'complete released case ID order changed')
    registry_path = private / 'functional-workload-evidence.json'
    cases_path = hidden / 'cases.json'
    origin_path = private / 'gold-release-origin.json'
    policy_path = private / 'output-qualification.json'
    interface = Path(__file__).resolve().parent / 'interface.json'
    fixed = [(registry_path, manifest['functional_registry_sha256']),
             (cases_path, manifest['case_manifest_sha256']),
             (origin_path, manifest['origin_receipt_sha256']),
             (policy_path, manifest['output_qualification_sha256']),
             (interface, manifest['interface_sha256'])]
    for path, digest in fixed:
        need(sha(path) == digest, 'released corpus dependency changed: ' + path.name)
    origin = document(origin_path)
    need(origin.get('format') == 'chip-qualified-gold-release-origin-v1'
         and origin['producer'] == 'verified_oracle_netlist_with_output_qualification'
         and origin['source_release_identity'] == manifest['source_release_identity'],
         'released gold origin receipt changed')
    canonical, configuration = _configuration(private, manifest)
    registry = document(registry_path)
    suite = document(cases_path)['cases']
    need([row['name'] for row in suite] == ids
         and registry['expected_case_ids'] == ids
         and [row['functional_case_id'] for row in registry['cases']] == ids
         and [row['case_id'] for row in manifest['cases']] == ids,
         'released case selection, registry or manifest order changed')
    rows = []
    for case, fact, row in zip(suite, registry['cases'], manifest['cases']):
        name = row['case_id']
        need(case['input'] == row['input'] and case['gold'] == row['gold']
             and case['cycles'] == row['cycles'], 'released case paths or samples changed: ' + name)
        stimulus = relative(hidden, row['input']['file'])
        gold = relative(hidden, row['gold']['file'])
        need(sha(stimulus) == row['input']['sha256'] == fact['raw_stimulus_sha256']
             and sha(gold) == row['gold']['sha256'] == fact['oracle_gold_sha256'],
             'released input or final gold SHA changed: ' + name)
        actual = canonical.inspect_functional_case(stimulus, gold=gold,
                configuration=configuration, case_id=name, input_format='functional_trace')
        need(actual['canonical_stimulus_sha256'] == row['canonical_stimulus_sha256']
                == fact['canonical_stimulus_sha256']
             and actual['cycles'] == row['cycles']
             and actual['samples'] == actual['sample_events'] == actual['gold_records']
                == row['samples'] == fact['samples'] == fact['gold_records'] == fact['sample_events']
             and actual['oracle_defined_bits'] == row['oracle_defined_bits'] == fact['oracle_defined_bits'],
             'released canonical input, sample count or known-bit count changed: ' + name)
        fixed.extend([(stimulus, row['input']['sha256']), (gold, row['gold']['sha256'])])
        rows.append({'case_id': name, 'samples': actual['samples'],
                     'oracle_defined_bits': actual['oracle_defined_bits'],
                     'oracle_gold_sha256': actual['oracle_gold_sha256'],
                     'canonical_stimulus_sha256': actual['canonical_stimulus_sha256']})
    need(sum(row['samples'] for row in rows) == manifest['samples']
         and sum(row['oracle_defined_bits'] for row in rows) == manifest['oracle_defined_bits'],
         'complete released corpus totals changed')
    need(all(sha(path) == digest for path, digest in fixed)
         and sha(private / 'functional-release.json') == RELEASE_SHA256,
         'released artifacts changed during validation')
    return {'format': 'chip-fixed-qualified-oracle-release-check-v1', 'passed': True,
            'producer': origin['producer'], 'case_ids': ids, 'case_count': len(ids),
            'release_manifest_sha256': RELEASE_SHA256, 'origin_receipt_sha256': sha(origin_path),
            'author_production_audit_sha256': origin['author_production_audit_sha256'],
            'configuration_context_sha256': configuration['configuration_context_sha256'],
            'canonical_stimulus_policy_sha256': canonical.policy_sha256(),
            'descriptor_sha256': manifest['descriptor_sha256'],
            'policy_sha256': manifest['output_qualification_sha256'],
            'samples': manifest['samples'], 'current_defined_bits': manifest['oracle_defined_bits'],
            'cases': rows,
            'source_validation_scope': 'Exact raw producer and qualification transform validated at author/seal time; fixed final release, descriptor and all canonical inputs/gold authenticated here.'}
