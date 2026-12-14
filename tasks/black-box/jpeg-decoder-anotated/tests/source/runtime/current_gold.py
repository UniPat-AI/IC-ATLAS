"""Strict runtime final-gold release checks; authoring proofs remain private."""
from pathlib import Path
import gzip
import hashlib
import json
import re

HERE = Path(__file__).resolve().parent
FORMAT = 'chip-final-qualified-native-gold-release-v1'
MANIFEST = 'release-gold.json'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require(value, message):
    if not value:
        raise ValueError(message)


def document(path):
    def unique(pairs):
        out = {}
        for key, value in pairs:
            require(key not in out, 'duplicate trusted JSON key')
            out[key] = value
        return out
    def nonfinite(value):
        raise ValueError('nonfinite trusted JSON')
    return json.loads(Path(path).read_text(), object_pairs_hook=unique, parse_constant=nonfinite)


def positive(value):
    return type(value) is int and value > 0


def artifact(root, item):
    require(type(item) is dict and set(item) == {'path', 'sha256'}, 'exact release artifact required')
    relative = Path(item['path'])
    require(not relative.is_absolute() and relative.parts and '..' not in relative.parts,
            'release artifact must be package relative')
    path = root / relative
    require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root)
            and path.stat().st_nlink == 1, 'release artifact must be an independent regular file')
    require(type(item['sha256']) is str and re.fullmatch('[0-9a-f]{64}', item['sha256'])
            and sha(path) == item['sha256'], 'final gold or stimulus bytes changed')
    return path


def load(source):
    source = Path(source).resolve()
    manifest_path = source / MANIFEST
    manifest = document(manifest_path)
    require(manifest.get('format') == FORMAT and
            manifest.get('producer') == 'verified_oracle_netlist_with_output_qualification',
            'final verified-netlist release manifest required')
    profile = document(HERE / 'models/functional-profile.json')
    require(manifest['fixed_cell_model_sha256'] == sha(HERE / 'models/cells.v')
            and manifest['functional_profile_sha256'] == sha(HERE / 'models/functional-profile.json')
            and manifest['functional_iverilog_flags'] == profile['icarus_flags']
            == ['-g2012', '-gno-specify', '-DTETRAMAX']
            and manifest['driver_sha256'] == sha(HERE / 'original_tb.sv'),
            'official gold model, actual functional profile or driver changed')
    ports = document(HERE / 'ports.json')
    require(manifest['port_schema_sha256'] == sha(HERE / 'ports.json') and
            manifest['qualification_policy_sha256'] == sha(HERE / 'output-qualification.json') and
            manifest['qualification_helper_sha256'] == sha(HERE / 'output_qualification.py'),
            'final interface or known-zero qualification rule changed')
    registry_path = HERE / 'functional_registry/functional-workload-evidence.json'
    registry = document(registry_path)
    require(registry['qualified_gold_producer'] == {
        'path': '/opt/grader/boundary/' + MANIFEST, 'sha256': sha(manifest_path)},
        'final registry/release binding changed')
    require(registry['source_qualification'] == {'sha256': manifest['authoring_proof_sha256']},
            'final authoring-seal identity differs')
    ids = registry['expected_case_ids']
    require(type(ids) is list and len(ids) == len(set(ids)) == registry['case_count'] == manifest['total']
            and all(type(value) is str and value for value in ids) and manifest['case_ids'] == ids,
            'complete fixed case list/order changed')
    rows = manifest['cases']
    require(type(rows) is list and [row['name'] for row in rows] == ids,
            'missing, duplicate or reordered final case')
    facts = registry['cases']
    require(type(facts) is list and [row['functional_case_id'] for row in facts] == ids,
            'final functional registry order differs')
    output_widths = [ports['interface']['outputs'][name] for name in ports['output_order']]
    response_widths = [ports['interface']['inputs'][name] for name in ports['response_order']]
    gold_row = re.compile(rb'([0-9]+) ([LH]) ' + b' '.join(rb'[01xz]{%d}' % width for width in output_widths) + rb'\n')
    input_row = re.compile(rb'[0-9a-fA-F]{10} ' + b' '.join(rb'[01xXzZ]{%d}' % width for width in response_widths) + rb'\n')
    totals = {'cycles': 0, 'samples': 0, 'defined_bits': 0}
    for row, fact in zip(rows, facts):
        require(positive(row['cycles']) and positive(row['samples']) and row['samples'] == 2 * row['cycles']
                == fact['samples'] == fact['gold_records'] == fact['sample_events'],
                'complete native sample denominator changed')
        require(type(row['defined_bits']) is int and row['defined_bits'] >= 0
                and row['defined_bits'] == fact['oracle_defined_bits']
                and row['gold']['sha256'] == fact['oracle_gold_sha256']
                and row['input']['sha256'] == fact['raw_stimulus_sha256']
                and row['canonical_stimulus_sha256'] == fact['canonical_stimulus_sha256'],
                'final case input/gold/known-bit binding differs')
        stimulus, gold = artifact(source, row['input']), artifact(source, row['gold'])
        count = 0
        with stimulus.open('rb') as stream:
            for line in stream:
                require(input_row.fullmatch(line) is not None, 'malformed complete native stimulus row')
                count += 1
        require(count == row['cycles'], 'stimulus row count differs')
        count = known = 0
        payload = hashlib.sha256()
        with gzip.open(gold, 'rb') as stream:
            for line in stream:
                match = gold_row.fullmatch(line)
                require(match is not None and int(match[1]) == count // 2
                        and match[2] == (b'L' if count % 2 == 0 else b'H'),
                        'malformed, missing or reordered final gold sample')
                words = line.split(b' ', 2)[2]
                known += words.count(b'0') + words.count(b'1')
                payload.update(line)
                count += 1
        require(count == row['samples'] and known == row['defined_bits']
                and payload.hexdigest() == row['plain_output_sha256'],
                'complete final gold samples, known-bit count or payload digest differs')
        for key in totals:
            totals[key] += row[key]
    require(all(manifest[key] == value for key, value in totals.items()), 'final corpus totals differ')
    return manifest, {row['name']: row for row in rows}


def case(source, name):
    manifest, rows = load(source)
    return manifest, rows[name]
