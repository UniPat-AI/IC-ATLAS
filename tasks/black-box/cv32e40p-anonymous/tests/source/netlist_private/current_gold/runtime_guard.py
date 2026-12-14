"""Admit exact released native gold; raw production proofs remain in private QC."""
import gzip
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import tempfile


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def artifact(path):
    path = Path(path)
    require(path.is_absolute() and path.is_file() and not path.is_symlink(), 'ordinary absolute trusted file required')
    return {'path': str(path), 'sha256': sha(path)}


def checked(item):
    require(type(item) is dict and set(item) == {'path', 'sha256'}
            and type(item['path']) is str and type(item['sha256']) is str
            and re.fullmatch('[0-9a-f]{64}', item['sha256']), 'invalid trusted artifact reference')
    path = Path(item['path'])
    require(path.is_absolute() and path.is_file() and not path.is_symlink()
            and sha(path) == item['sha256'], 'trusted released-gold artifact changed: ' + str(path))
    return path


def document(item):
    def pairs(rows):
        value = {}
        for key, child in rows:
            require(key not in value, 'duplicate key in trusted JSON')
            value[key] = child
        return value
    def invalid(value):
        raise RuntimeError('nonfinite trusted JSON')
    value = json.loads(checked(item).read_text(), object_pairs_hook=pairs, parse_constant=invalid)
    require(type(value) is dict, 'trusted JSON object required')
    return value


def module(item, name):
    spec = importlib.util.spec_from_file_location(name, checked(item))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def release_context(grader, config):
    """Bind the unchanged canonical descriptor after author-time source closure proof."""
    release = document(config['producer'])
    require(release.get('format') == 'chip-native-final-gold-release-v5'
            and release.get('producer') == 'verified_oracle_netlist_then_output_qualification'
            and release.get('qualification_semantics') == 'mask_only_definite_zero_scalar_or_conjunction',
            'explicit verified native gold release required')
    require(re.fullmatch('[0-9a-f]{64}', release.get('authoring_proof_sha256', '')) is not None,
            'sealed external authoring proof identity required')
    require(release['producer_binding'] == config['producer_binding'], 'released producer binding differs')
    producer = release['producer_binding']
    intake_config = document(grader['intake_config'])
    catalog = document(intake_config['model_contract'])
    require(release.get('initialization_semantics') == producer.get('initialization_semantics')
            == 'real-pin-initialization-v1'
            and release.get('native_cell_semantics') == producer.get('native_cell_semantics')
            == 'official-Nangate-original-v1'
            and producer.get('no_state_overrides') is True
            and producer['fixed_cell_model_sha256'] == grader['functional_config']['cell_model']['sha256']
            == catalog['simulation_model_sha256']
            and producer['model_catalog_sha256'] == intake_config['model_contract']['sha256']
            and catalog.get('INIT_Q_supported_cell_types') == []
            and catalog.get('format') == 'chip-official-nangate-private-catalog-v1'
            and producer['interface_sha256'] == release['interface']['sha256'],
            'released gold requires the actual raw native model and real-pin-only functional startup')
    for field, expected in [('corpus', grader['functional_config']['corpus']),
                            ('interface', grader['functional_config']['interface']),
                            ('registry', grader['functional_registry']),
                            ('canonical_api', grader['canonical_api']),
                            ('canonical_descriptor', grader['canonical_descriptor']),
                            ('port_bijection', grader['port_bijection'])]:
        require(release[field] == expected, 'released reader selects a different ' + field)
        checked(expected)
    api = module(release['canonical_api'], '_released_native_canonical_api')
    descriptor = api.load_configuration(configuration_id='default', task_kind='cv32e40p',
                                        descriptor_path=checked(release['canonical_descriptor']))
    require(descriptor['configuration_context_sha256'] == release['canonical_context_sha256']
            and api.policy_sha256() == release['canonical_policy_sha256'], 'released canonical meaning changed')
    interface = document(release['interface'])
    certificate = document(release['port_bijection'])
    old = {group: dict(descriptor['context'][group]) for group in ('inputs', 'outputs')}
    require(certificate.get('format') == 'chip-private-port-bijection-v1'
            and certificate['old_interface'] == old and certificate['interface'] == interface
            and certificate['oracle_reverse_rename_byte_equal'] is True, 'released boundary proof changed')
    for group in ('inputs', 'outputs'):
        require([(certificate['mapping'][n], w) for n, w in old[group].items()]
                == list(interface[group].items()), 'released boundary changed ordered widths/directions')
    return release, api, descriptor, interface


def check(grader, config, output):
    """Check every current target/input/row before any candidate verdict, without raw duplicates."""
    release, api, descriptor, interface = release_context(grader, config)
    ids = grader['expected_case_ids']
    require(type(ids) is list and ids and len(ids) == len(set(ids))
            and ids == config['expected_case_ids'] == release['case_ids'], 'released denominator differs')
    corpus, registry = document(release['corpus']), document(release['registry'])
    require(corpus.get('format') == 'four-state-public-pin-traces-v1' and corpus.get('validity_mask') is None,
            'four-state native final gold required')
    require([r['name'] for r in corpus['cases']] == ids
            and registry['expected_case_ids'] == ids
            and [r['functional_case_id'] for r in registry['cases']] == ids
            and [r['case_id'] for r in release['cases']] == ids, 'released full case order differs')
    require(registry['canonical_stimulus_policy_sha256'] == release['canonical_policy_sha256']
            and corpus['interface_sha256'] == release['interface']['sha256'], 'released interface/input policy differs')
    policy = document(release['qualification'])
    require(policy['interface_sha256'] == release['interface']['sha256']
            and corpus['output_qualification_sha256'] == release['qualification']['sha256'], 'released output rule differs')
    index = {p: n for n, p in enumerate(interface['outputs'])}
    require(policy.get('format') == 'chip-private-output-qualification-v2', 'explicit released rule schema required')
    relations = qualification_relations(policy['groups'], interface)
    root = Path(config['gold_root']).resolve(strict=True)
    checked_rows = []
    for row, trace, registered in zip(release['cases'], corpus['cases'], registry['cases']):
        relative = Path(row['gold']['path'])
        require(not relative.is_absolute() and '..' not in relative.parts and relative.parts, 'released gold escaped package')
        path = root / relative
        require(path.resolve(strict=True).is_relative_to(root) and not path.is_symlink(), 'released gold is not ordinary')
        require(trace['file'] == str(relative) and row['case_id'] == trace['name'] == registered['functional_case_id'],
                'released case selects another target')
        require(sha(path) == row['gold']['sha256'] == trace['compressed_sha256'] == registered['oracle_gold_sha256'],
                'released compressed gold changed: ' + row['case_id'])
        payload, drives_hash = hashlib.sha256(), hashlib.sha256()
        stimulus = []
        samples = drives = known = 0
        last = -1
        with gzip.open(path, 'rb') as stream:
            for raw in stream:
                require(raw.endswith(b'\n') and len(raw) <= 4096, 'invalid released record framing')
                words = raw.decode('ascii').split()
                require(len(words) >= 2 and words[0] in ('D', 'R') and re.fullmatch('[0-9]+', words[1]),
                        'invalid released native event')
                tick = int(words[1])
                require(last <= tick < 2**64, 'released event time decreased/overflowed')
                if last == -1:
                    require(words[0] == 'D' and tick == 0, 'released first complete drive missing')
                last = tick
                group = interface['inputs'] if words[0] == 'D' else interface['outputs']
                alphabet = '01' if words[0] == 'D' else '01x'
                require(len(words) == len(group) + 2 and all(len(word) == width and set(word) <= set(alphabet)
                        for word, width in zip(words[2:], group.values())), 'released port width/alphabet differs')
                if words[0] == 'D':
                    drives += 1
                    drives_hash.update(raw)
                    stimulus.append(raw)
                else:
                    samples += 1
                    stimulus.append(('R ' + str(tick) + '\n').encode('ascii'))
                    known += sum(word.count('0') + word.count('1') for word in words[2:])
                    for qualifiers, data in relations:
                        if any(words[2 + index[p]] == '0' for p in qualifiers):
                            require(all(words[2 + index[p]] == 'x' * interface['outputs'][p] for p in data),
                                    'released inactive-data rule violated')
                payload.update(raw)
        require(samples == row['samples'] == trace['samples'] == registered['samples'] > 0
                and drives == row['drives'] == trace['drives'] > 0
                and known == row['defined_bits'] == trace['oracle_defined_bits'] == registered['oracle_defined_bits']
                and payload.hexdigest() == row['payload_sha256'] == trace['uncompressed_sha256']
                and drives_hash.hexdigest() == row['input_rows_sha256'], 'released complete target accounting changed')
        # The frozen historical descriptor deliberately has a binary alphabet.
        # Its canonical input excludes R expected values, so never feed new
        # output masks into that unchanged input grammar or alter its context.
        with tempfile.TemporaryDirectory(prefix='released-native-input-') as scratch:
            source = Path(scratch) / 'input.events'
            source.write_bytes(b''.join(stimulus))
            canonical = api.canonical_full_input(source, configuration=descriptor,
                                                configuration_id='default', input_format='pinput')
        require(canonical == row['canonical_stimulus_sha256'] == registered['canonical_stimulus_sha256'],
                'released complete canonical input changed')
        checked_rows.append(dict(case_id=row['case_id'], samples=samples, drives=drives, defined_bits=known,
            gold=artifact(path), payload_sha256=payload.hexdigest(), input_rows_sha256=drives_hash.hexdigest(),
            canonical_stimulus_sha256=canonical))
    require(corpus['case_count'] == registry['case_count'] == len(ids)
            and corpus['samples'] == release['totals']['samples'] == sum(r['samples'] for r in checked_rows)
            and corpus['drives'] == release['totals']['drives'] == sum(r['drives'] for r in checked_rows)
            and corpus['compared_binary_bits'] == release['totals']['defined_bits'] == sum(r['defined_bits'] for r in checked_rows),
            'released aggregate counts changed')
    result = dict(format='chip-native-released-gold-check-v1', passed=True,
        producer=release['producer'], producer_manifest=config['producer'],
        producer_binding=config['producer_binding'], case_ids=ids, case_count=len(ids), cases=checked_rows,
        current_defined_bits=release['totals']['defined_bits'], output_qualification=release['qualification'],
        port_bijection=release['port_bijection'], runtime_checks_final_targets_only=True,
        authoring_proof_sha256=release['authoring_proof_sha256'], original_events_and_samples_preserved=True,
        qualified_bits_are_explicit_scoring_change=True)
    with Path(output).open('x') as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write('\n')
    return result


def qualification_relations(groups, interface):
    require(type(groups) is list and groups, 'invalid released qualification list')
    result, seen = [], set()
    for group in groups:
        require(type(group) is dict, 'invalid released output qualification')
        if set(group) == {'qualifier', 'data'}:
            qualifiers = [group['qualifier']]
        else:
            require(set(group) == {'all_qualifiers', 'data'}
                    and type(group['all_qualifiers']) is list and len(group['all_qualifiers']) == 2,
                    'invalid released output conjunction')
            qualifiers = group['all_qualifiers']
        require(all(type(p) is str for p in qualifiers)
                and len(set(qualifiers)) == len(qualifiers)
                and all(interface['outputs'].get(p) == 1 for p in qualifiers)
                and type(group['data']) is list and group['data']
                and all(type(p) is str and p in interface['outputs'] and p not in qualifiers and p not in seen
                        for p in group['data'])
                and len(set(group['data'])) == len(group['data']), 'invalid released output qualification')
        seen.update(group['data'])
        result.append((qualifiers, group['data']))
    return result


def attach(report, full, grader, config, guard, guard_ref):
    """Bind the actual complete native F to the exact checked release."""
    require(full.get('corpus') == grader['functional_config']['corpus'], 'actual F used another corpus')
    corpus = document(full['corpus'])
    cases = {row['name']: row for row in corpus['cases']}
    ids = grader['expected_case_ids']
    require(full['expected_case_ids'] == guard['case_ids'] == ids and set(cases) == set(ids), 'actual F/current target set differs')
    for fact in guard['cases']:
        cid = fact['case_id']
        actual, trace = full['case_results'][cid], cases[cid]
        expected_samples = actual.get('trace_samples', actual.get('expected_samples', actual['samples']))
        require(actual['name'] == cid and expected_samples == fact['samples']
                and trace['compressed_sha256'] == fact['gold']['sha256']
                and trace['uncompressed_sha256'] == fact['payload_sha256']
                and trace['samples'] == fact['samples'], 'actual F is detached from released gold: ' + cid)
    result = dict(report)
    result.update(current_gold_origin='verified_oracle_netlist', current_gold_guard=guard_ref,
                  current_gold_complete_cases=len(ids), current_gold_all_targets_checked=True,
                  current_gold_producer_binding=dict(config['producer_binding']),
                  historical_PPA_qualification=dict(registry=grader['functional_registry'], oracle_origin='reference_rtl',
                    scope='Independent source/gate qualification retained in private authoring QC; '
                          'current final gold, canonical inputs and full target accounting checked at runtime.'))
    return result
