"""Authenticate the sealed final scoring data; authoring proof is retained outside Task."""
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re

RELEASE_SHA = 'fbe97f16876553240ca2bfd6e7b3012c9db89b2d71a823cd4907402d5ab36c10'

def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def local(root, item):
    name = PurePosixPath(item['path'])
    if name.is_absolute() or '..' in name.parts or str(name) != item['path']:
        raise ValueError('release path escapes runtime root')
    path = root / name
    if path.is_symlink() or not path.is_file() or sha(path) != item['sha256']:
        raise ValueError('sealed runtime artifact changed: ' + str(name))
    return path

def check(root, output=None):
    root = Path(root).resolve()
    release_path = root / 'private_inputs/runtime-release.json'
    if sha(release_path) != RELEASE_SHA:
        raise ValueError('trusted runtime release identity changed')
    release = json.loads(release_path.read_text())
    if release.get('format') != 'chip-official-nangate-scoring-release-v1':
        raise ValueError('sealed scoring release required')
    local(root, release['stored_state_model'])
    state_contract = json.loads(local(root, release['state_contract']).read_text())
    if (release.get('stored_state_initialization') != 'unknown-until-actual-public-pin-transactions-v1'
            or state_contract.get('format') != 'chip-official-nangate-private-catalog-v1'
            or state_contract.get('INIT_Q_supported_cell_types') != []
            or state_contract.get('simulation_model_sha256') != release['stored_state_model']['sha256']
            or release['stored_state_model']['sha256'] != '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
            or state_contract.get('other_instance_parameters_allowed') is not False):
        raise ValueError('sealed real-input-only stored-state contract differs')
    simulation = json.loads(local(root, release['simulation_profile']).read_text())
    if (release['simulation_profile']['sha256'] != 'e92debf6b756b21e14f93445a86672124202349f2a377538982abd10ae656b15'
            or simulation['model_sha256'] != release['stored_state_model']['sha256']):
        raise ValueError('sealed official functional simulation profile differs')
    interface = json.loads(local(root, release['interface']).read_text())
    profile = json.loads(local(root, release['transport_profile']).read_text())
    local(root, release['qualification_engine'])
    spec = json.loads(local(root, release['qualification_spec']).read_text())
    local(root, release['canonical_configuration'])
    registry = json.loads(local(root, release['functional_registry']).read_text())
    index = json.loads(local(root, release['case_index']).read_text())
    rows = [[name, width] for name, width in interface['outputs'].items()]
    rows += [[name + '@9', interface['outputs'][name]] for name in profile.get('post_outputs', [])]
    pins = {row[0]: row[1] for row in spec['pins']}
    if (any(pins.get(name) != width for name, width in interface['outputs'].items())
            or rows != spec['gold_fields'] or spec.get('format') != 'chip-reference-output-qualification-v2'
            or profile.get('post_sample_fs') != 9000000 or profile.get('late_drive_fs') != 6000000
            or profile.get('late_input_initialization') != 'unknown_until_late_drive'
            or list(interface['inputs']) != profile['input_port_order']
            or list(interface['outputs']) != profile['output_port_order']
            or profile['format'] != 'chip-typed-static-cycle-transport-profile-v2'
            or profile['clock_port'] != 'clk' or profile['period_fs'] != 10000000
            or profile['sample_fs'] != 4000000
            or profile['public_input_initialization'] != 'static_zero_declarations_before_initial_processes'
            or profile['fall_boundary_policy'] != 'same_active_group_as_following_row_input_assignment'):
        raise ValueError('sealed interface/qualification/transport contract differs')
    ids = [row['name'] for row in index['cases']]
    if (not ids or len(ids) != len(set(ids)) or ids != release['case_ids']
            or ids != registry['expected_case_ids'] or ids != [row['case_id'] for row in release['cases']]
            or index['case_count'] != len(ids) or registry['case_count'] != len(ids)):
        raise ValueError('sealed complete denominator/order differs')
    facts = {row['functional_case_id']: row for row in registry['cases']}
    inputs = [(name, interface['inputs'][name], profile['input_formats'][name]) for name in profile['input_format_order']]
    if [name for name, _, _ in inputs] != [name for name in interface['inputs'] if name != 'clk']:
        raise ValueError('sealed input field order differs')
    results = []
    for case, declared in zip(index['cases'], release['cases']):
        source = local(root, declared['input'])
        gold = local(root, declared['gold'])
        if (declared['input']['path'] != 'hidden/' + case['input']
                or declared['gold']['path'] != 'hidden/' + case['expected']
                or declared['input']['sha256'] != case['input_sha256']
                or declared['gold']['sha256'] != case['expected_sha256']):
            raise ValueError('sealed current case locator differs')
        input_rows = 0
        with source.open(encoding='ascii') as stream:
            for raw in stream:
                fields = raw.split()
                if len(fields) != len(inputs):
                    raise ValueError('sealed input field count differs')
                for text, (_, width, encoding) in zip(fields, inputs):
                    if encoding == 'd':
                        if not re.fullmatch('[0-9]+', text) or int(text) >= 2 ** width:
                            raise ValueError('sealed decimal input format differs')
                    elif encoding != 'b' or len(text) != width or set(text) - set('01xz'):
                        raise ValueError('sealed four-state input format differs')
                input_rows += 1
        samples = known = 0
        with gold.open(encoding='ascii') as stream:
            for raw in stream:
                fields = raw.split()
                if len(fields) != len(rows) + 1 or fields[0] != 'C':
                    raise ValueError('sealed gold record format differs')
                for word, (_, width) in zip(fields[1:], rows):
                    if len(word) != width or set(word) - set('01xz'):
                        raise ValueError('sealed gold width/state format differs')
                    known += word.count('0') + word.count('1')
                samples += 1
        fact = facts[case['name']]
        if (input_rows != samples or samples != case['samples'] or samples != declared['samples']
                or samples != fact['samples'] or known != declared['known_bits']
                or known != fact['oracle_defined_bits'] or fact['oracle_gold_sha256'] != declared['gold']['sha256']
                or fact['raw_stimulus_sha256'] != declared['input']['sha256']):
            raise ValueError('sealed samples/known bits/registry binding differs')
        results.append({'case_id': case['name'], 'samples': samples, 'defined_bits': known,
                        'qualified_gold_sha256': declared['gold']['sha256'], 'input_sha256': declared['input']['sha256']})
    if (sum(row['samples'] for row in results) != release['samples']
            or sum(row['defined_bits'] for row in results) != release['known_bits']):
        raise ValueError('sealed aggregate counts differ')
    report = {'format': 'chip-native-scoring-release-check-v1', 'passed': True,
              'case_count': len(results), 'samples': release['samples'], 'defined_bits': release['known_bits'],
              'release_sha256': RELEASE_SHA, 'cases': results,
              'scope': 'Final input/gold/interface/rule/transport/descriptor integrity; raw oracle conversion was verified and sealed at authoring, identically for every candidate.'}
    if output is not None:
        Path(output).write_text(json.dumps(report, indent=2, sort_keys=True) + '\n')
    return report
