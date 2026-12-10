"""Current verified-netlist gold guards, separate from historical PPA records.

No score formula, origin constant, old registry, metric or context is rewritten.
``validate`` keeps Keccak's existing call ABI. ``validate_current`` handles the
shared producer attachment and JPEG's actual saved-stdout package, including
natural knownness gains. An attachment is never independent source correctness.
"""
from copy import deepcopy
from pathlib import Path
import gzip
import hashlib
import json
import os
import re
import uuid


SHA = re.compile(r'[0-9a-f]{64}\Z')
GUARD_FORMAT = 'chip-current-verified-netlist-gold-check-v1'
ATTACHMENT_FORMAT = 'chip-verified-oracle-netlist-gold-attachment-v1'


def require(value, message):
    if not value:
        raise RuntimeError(message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def artifact(path):
    path = Path(path)
    require(path.is_absolute() and path.is_file() and not path.is_symlink(),
            'absolute regular trusted artifact required')
    return {'path': str(path), 'sha256': sha(path)}


def _digest(value, label):
    require(type(value) is str and SHA.fullmatch(value) is not None,
            'invalid trusted SHA256: ' + label)
    return value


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
    require(not candidate.is_symlink() and candidate.resolve().is_relative_to(root) and
            candidate.is_file(), 'current gold must be an ordinary package artifact')
    return candidate


def _payload_sha(path):
    digest = hashlib.sha256()
    opener = gzip.open if Path(path).suffix == '.gz' else open
    with opener(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _ids(values, label):
    require(type(values) is list and values and
            all(type(value) is str and value for value in values) and
            len(set(values)) == len(values), 'complete unique IDs required: ' + label)
    return values


def _count(value, label, *, positive=False):
    require(type(value) is int and value >= int(positive), 'invalid integer count: ' + label)
    return value


def _check_expected(binding, expected):
    require(type(binding) is dict and type(expected) is dict and expected,
            'explicit qualified producer identity required')
    for key, value in expected.items():
        _digest(value, 'qualified producer ' + key)
        require(binding.get(key) == value,
                'current gold producer differs from qualified hardware: ' + key)


def validate(private, grader, runtime, *, binding=None, output=None):
    """Keccak-compatible guard: validate actual gate ledger and all current gold.

    The original registry remains the literal source-RTL/PPA qualification. The
    gate reconstruction has to match the complete current compressed payload;
    hashes of an unverified producer label alone do not select a target.
    """
    private, grader, runtime = map(lambda p: Path(p).resolve(), (private, grader, runtime))
    binding = Path(binding).resolve() if binding is not None else private / 'gold-production-binding.json'
    ledger = _json(binding)
    require(ledger.get('format') == 'chip-authoritative-gate-gold-production-v1' and
            ledger.get('producer') == 'verified_oracle_netlist',
            'current gate gold producer ledger is invalid')
    baseline_path, registry_path = private / 'reference-pad.json', private / 'functional-registry.json'
    baseline, registry = _json(baseline_path), _json(registry_path)
    keys = ('hardware_graph_sha256', 'initial_state_sha256', 'functional_netlist_sha256',
            'functional_model_sha256', 'functional_compile_receipt_sha256', 'library_sha256')
    _check_expected(ledger.get('producer_binding'), {key: baseline.get(key) for key in keys})
    require(sha(registry_path) == ledger.get('legacy_canonical_registry_sha256'),
            'historical source qualification registry changed')
    for path, key in ((runtime / 'fixed-library/cells.v', 'fixed_cell_model_sha256'),
                      (private / 'static-cycle/cycle_replay.py', 'driver_sha256'),
                      (runtime / 'interface.json', 'interface_sha256')):
        require(sha(path) == _digest(ledger['producer_binding'].get(key), key),
                'current gate producer runtime changed: ' + key)
    cases_path = grader / 'cases.json'
    cases = json.loads(cases_path.read_text())
    require(type(cases) is list, 'fixed hidden case list required')
    expected = _ids([row.get('name') for row in cases], 'grader')
    require(registry.get('expected_case_ids') == expected,
            'historical registry and current grader denominator differ')
    rows = ledger.get('cases')
    require(type(rows) is list and [row.get('case_id') for row in rows] == expected,
            'current gate gold case identities differ')
    initial = {str(path): sha(path) for path in (binding, registry_path, baseline_path, cases_path)}
    checked_rows = []
    for case, row in zip(cases, rows):
        trace = _relative(grader, row.get('gold_path'))
        require(Path(row['gold_path']).as_posix() == case['trace']['file'],
                'current gate gold path differs from actual grader selection')
        _count(row.get('samples'), 'complete gate samples', positive=True)
        require(row['samples'] == case['trace']['cycles'] and
                sha(trace) == _digest(row.get('gold_sha256'), 'current gold') == case['trace']['sha256'] and
                _payload_sha(trace) == _digest(row.get('gate_reconstructed_payload_sha256'), 'actual reconstructed payload'),
                'current gate-produced complete gold payload differs')
        for key in ('actual_output_sha256', 'actual_execution_sha256'):
            _digest(row.get(key), key)
        require(row.get('knownness_equal_qualified_source') is True and
                row.get('values_equal_qualified_source') is True,
                'this historical same-gold route requires actual value and knownness equality')
        checked_rows.append({'case_id': row['case_id'], 'samples': row['samples'],
            'gold': artifact(trace), 'payload_sha256': row['gate_reconstructed_payload_sha256'],
            'actual_output_sha256': row['actual_output_sha256'],
            'actual_execution_sha256': row['actual_execution_sha256']})
    require(all(sha(path) == digest for path, digest in initial.items()),
            'trusted producer inputs changed during validation')
    result = {'format': 'chip-authoritative-gate-gold-check-v1', 'passed': True,
        'producer': ledger['producer'], 'binding_sha256': sha(binding), 'binding': artifact(binding),
        'case_count': len(cases), 'case_ids': expected, 'cases': checked_rows,
        'all_complete_gate_payloads_checked': True,
        'legacy_source_qualification_registry_preserved': True,
        'historical_registry': artifact(registry_path), 'hardware_graph_sha256': ledger['producer_binding']['hardware_graph_sha256'],
        'producer_binding': ledger['producer_binding'],
        'source_correctness_scope': 'Existing independent source/gate qualification; this guard verifies current gold selection only.'}
    if output is not None:
        _new(Path(output).absolute(), result)
    return result


def validate_current(*, producer_path, gold_root, historical_registry_path,
                     expected_case_ids, expected_producer_binding, output=None):
    """Validate current gold without pretending its knownness is historical.

    Supports the existing JPEG manifest and the common attachment returned by
    ``bind_current``. Historical registry objects stay unchanged. Current rows
    retain every actual known bit; a source-defined value change/loss requires
    correction before this route can be used. A real X/Z-to-known gain is valid.
    """
    producer_path, registry_path = Path(producer_path).resolve(), Path(historical_registry_path).resolve()
    producer, registry = _json(producer_path), _json(registry_path)
    initial = {str(path): sha(path) for path in (producer_path, registry_path)}
    expected = _ids(expected_case_ids, 'current functional denominator')
    require(registry.get('expected_case_ids') == expected,
            'historical source qualification denominator differs')
    facts = {row['functional_case_id']: row for row in registry['cases']}
    require(len(facts) == len(expected) and set(facts) == set(expected),
            'historical functional registry is incomplete')
    kind = producer.get('format')
    if kind == 'chip-current-verified-netlist-gold-v1':
        require(producer.get('producer') == 'verified_oracle_netlist_actual_saved_stdout',
                'actual verified gate stdout producer required')
        binding = producer
        rows = producer.get('cases')
        require(type(rows) is list and [row.get('name') for row in rows] == expected,
                'current actual gate case order/denominator differs')
        require(producer.get('case_ids') == expected and producer.get('total') == len(expected),
                'current actual gate declared denominator differs')
        require(producer.get('changed_known_values') == 0 and producer.get('lost_known_bits') == 0,
                'current gate source-defined disagreement requires correction')
    elif kind == ATTACHMENT_FORMAT:
        require(producer.get('producer') == 'verified_oracle_netlist', 'verified gate attachment required')
        binding, rows = producer.get('producer_binding'), producer.get('cases')
        require(producer.get('historical_registry', {}).get('sha256') == sha(registry_path),
                'producer attachment changed historical qualification registry')
        require(type(rows) is list and [row.get('case_id') for row in rows] == expected,
                'current attached gate case order/denominator differs')
    else:
        raise RuntimeError('unsupported current gold producer; preserve old records and use an explicit attachment')
    _check_expected(binding, expected_producer_binding)
    checked_rows = []
    for row in rows:
        name = row.get('name', row.get('case_id'))
        fact = facts[name]
        _count(row.get('samples'), name + ' complete samples', positive=True)
        require(row['samples'] == fact['samples'], 'current gate changed sampling/denominator: ' + name)
        for key in ('changed_known_values', 'lost_known_bits'):
            _count(row.get(key, 0), name + ' ' + key)
            require(row.get(key, 0) == 0, 'source-defined disagreement requires correction: ' + name)
        gained = _count(row.get('gained_known_bits', 0), name + ' gained known bits')
        defined = _count(row.get('defined_bits', row.get('oracle_defined_bits')),
                         name + ' actual defined bits')
        require(defined == fact['oracle_defined_bits'] + gained,
                'current knownness is not the complete actual target: ' + name)
        gold_ref = row.get('gold')
        require(type(gold_ref) is dict, 'current package gold reference required')
        gold = _relative(gold_root, gold_ref.get('path'))
        require(sha(gold) == _digest(gold_ref.get('sha256'), 'current actual gold'),
                'current gate gold artifact changed: ' + name)
        payload = row.get('plain_output_sha256', row.get('payload_sha256'))
        require(_payload_sha(gold) == _digest(payload, 'current complete output payload'),
                'current gold payload is detached from actual gate extraction: ' + name)
        if 'scoring_trace' in row:
            _scoring_trace_projection(row, gold_root, gold)
        if 'input' in row:
            source = _relative(gold_root, row['input']['path'])
            require(sha(source) == _digest(row['input'].get('sha256'), 'actual canonical input'),
                    'current gate stimulus changed: ' + name)
        for key in ('actual_stdout_sha256', 'actual_output_sha256'):
            if key in row:
                _digest(row[key], name + ' ' + key)
        actual = row.get('actual_execution')
        if actual is not None:
            _validate_execution(actual)
            recorded = row.get('actual_stdout_sha256', row.get('actual_output_sha256'))
            _execution_output(actual, row, recorded, name, gold_root=gold_root)
        checked_rows.append({'case_id': name, 'samples': row['samples'],
            'defined_bits': defined, 'historical_defined_bits': fact['oracle_defined_bits'],
            'gained_known_bits': gained, 'changed_known_values': 0, 'lost_known_bits': 0,
            'gold': artifact(gold), 'payload_sha256': payload,
            'legacy_gold_sha256': fact['oracle_gold_sha256'],
            'actual_output_sha256': row.get('actual_stdout_sha256', row.get('actual_output_sha256')),
            'actual_output_artifact': row.get('actual_output_artifact', row.get('actual_output')),
            'output_binding': row.get('output_binding'),
            'actual_execution': actual,
            'canonical_stimulus_sha256': fact['canonical_stimulus_sha256']})
    require(all(sha(path) == digest for path, digest in initial.items()),
            'producer/qualification input changed during current gold validation')
    result = {'format': GUARD_FORMAT, 'passed': True, 'producer': 'verified_oracle_netlist',
        'producer_manifest': artifact(producer_path), 'historical_registry': artifact(registry_path),
        'producer_binding': {key: binding[key] for key in expected_producer_binding},
        'case_ids': expected, 'case_count': len(expected), 'cases': checked_rows,
        'all_complete_gate_payloads_checked': True,
        'current_defined_bits': sum(row['defined_bits'] for row in checked_rows),
        'gained_known_bits': sum(row['gained_known_bits'] for row in checked_rows),
        'historical_registry_preserved': True,
        'core_origin_and_numerical_formula_unchanged': True}
    if output is not None:
        _new(Path(output).absolute(), result)
    return result


def _validate_execution(actual):
    if type(actual) is dict and 'source_execution' in actual:
        original_ref = actual['source_execution']
        require(type(original_ref) is dict and sha(Path(original_ref['path'])) == original_ref.get('sha256'),
                'derived execution projection lost its original raw receipt')
        original = _json(Path(original_ref['path']))
        require(actual.get('format') == 'chip-original-execution-schema-projection-v1' and
                type(original.get('raw_exit_code')) is int and
                actual.get('exit_code') == original['raw_exit_code'],
                'derived execution exit is not the actual original raw exit')
        for key in ('argv', 'cwd', 'timed_out', 'cleanup_errors'):
            require(actual.get(key) == original.get(key),
                    'derived execution changed original ' + key)
    require(type(actual) is dict and type(actual.get('exit_code')) is int and
            actual['exit_code'] == 0 and actual.get('timed_out') is False and
            actual.get('cleanup_errors') == [], 'actual gate execution did not complete cleanly')
    if 'owned_process_tree_reaped' in actual:
        require(actual['owned_process_tree_reaped'] is True, 'actual gate tree was not reaped')
    for key in ('error', 'infrastructure_error', 'external_signal'):
        require(not actual.get(key), 'actual gate execution contains infrastructure failure')


def _scoring_trace_projection(row, root, packed_gold):
    """Link iDMA's graded input+output rows to actual packed gate output."""
    projection = row.get('scoring_projection')
    require(type(projection) is dict and projection.get('kind') == 'input_output_words',
            'explicit graded trace projection required')
    item = row['scoring_trace']
    trace = _relative(root, item['path'])
    require(sha(trace) == item['sha256'], 'actual graded trace changed')
    input_digits, output_digits = projection.get('input_hex_digits'), projection.get('output_hex_digits')
    require(type(input_digits) is int and input_digits > 0 and
            type(output_digits) is int and output_digits > 0,
            'complete input/output packed widths required')
    digest, count = hashlib.sha256(), 0
    opener = gzip.open if trace.suffix == '.gz' else open
    with opener(trace, 'rb') as source, packed_gold.open('rb') as reference:
        for line in source:
            require(line.endswith(b'\n'), 'graded packed trace was truncated')
            words = line.rstrip(b'\n').split(b' ')
            require(len(words) == 2 and len(words[0]) == input_digits and
                    len(words[1]) == output_digits and
                    re.fullmatch(b'[0-9a-fA-F]+', words[0]) is not None and
                    re.fullmatch(b'[0-9a-fA-FxXzZ]+', words[1]) is not None,
                    'graded packed trace schema changed')
            require(reference.readline() == words[1] + b'\n',
                    'current graded trace RHS is not the actual gate output')
            digest.update(words[0] + b'\n')
            count += 1
        require(not reference.read(1) and count == row['samples'],
                'current graded trace has incomplete actual rows')
    require(digest.hexdigest() == projection.get('actual_stimulus_sha256'),
            'current graded trace LHS differs from actual gate stimulus')


def _execution_output(actual, row, recorded, name, *, gold_root=None):
    """Bind real stdout OR an explicit named output without rewriting logs."""
    _digest(recorded, name + ' complete actual output')
    explicit = row.get('output_binding')
    output = actual.get('output')
    if type(output) is dict:
        require(output.get('sha256') == recorded,
                'actual named output differs from the original execution: ' + name)
        retained = row.get('actual_output_artifact', row.get('actual_output'))
        if retained is not None:
            require(type(retained) is dict and retained.get('sha256') == recorded and
                    sha(Path(retained['path'])) == recorded,
                    'retained actual named output bytes changed: ' + name)
        return
    if type(explicit) is dict and explicit.get('kind') == 'named_file':
        retained = explicit.get('artifact')
        require(type(retained) is dict, 'actual named output artifact required: ' + name)
        retained_path = Path(retained['path'])
        if not retained_path.is_absolute():
            require(gold_root is not None, 'relative output artifact requires gold package root')
            retained_path = _relative(gold_root, retained['path'])
        require(sha(retained_path) == retained.get('sha256') and
                recorded in (retained['sha256'], _payload_sha(retained_path)),
                'actual named output artifact changed: ' + name)
        actual_path = explicit.get('actual_path', retained.get('path'))
        require(type(actual_path) is str and Path(actual_path).is_absolute(),
                'actual original named output path is required: ' + name)
        argv = actual.get('argv')
        token = explicit.get('argv_token')
        require(type(argv) is list, 'original native argv is required')
        index = explicit.get('argv_index')
        if index is not None:
            require(type(index) is int and 0 <= index < len(argv) and
                    type(argv[index]) is str and explicit.get('argument_role') == 'trace_output',
                    'explicit original positional trace output is required: ' + name)
            actual_argument = argv[index]
        else:
            require(type(token) is str and token in argv, 'named output absent from actual argv: ' + name)
            match = re.fullmatch(r'\+[A-Za-z_][A-Za-z_0-9]*=(.+)', token)
            require(match is not None, 'explicit original HDL output argument required: ' + name)
            actual_argument = match.group(1)
        argument_path = Path(actual_argument)
        if not argument_path.is_absolute():
            require(type(actual.get('cwd')) is str and Path(actual['cwd']).is_absolute(),
                    'relative original output requires its actual cwd')
            argument_path = Path(actual['cwd']) / argument_path
        require(argument_path.resolve() == Path(actual_path).resolve(),
                'original output argument/cwd resolved to another path: ' + name)
        if 'output_sha256' in actual:
            require(actual['output_sha256'] == recorded, 'actual named output hash differs: ' + name)
        return
    require(actual.get('stdout_sha256') == recorded,
            'current gold output is neither original stdout nor a bound named file: ' + name)


def bind_current(*, historical_registry_path, producer_binding, cases, gold_root, output):
    """Create one portable producer attachment from source-bound actual rows.

    Authors use their real decoder to supply package-relative gold paths,
    complete reconstructed payload hashes and actual runtime records. This
    function checks their current gold through ``validate_current`` before
    publishing, so adding a new producer label alone cannot change a target.
    ``gold_root`` is explicit and may differ from the attachment directory.
    """
    registry_path = Path(historical_registry_path).resolve()
    registry = _json(registry_path)
    expected = _ids(registry.get('expected_case_ids'), 'independent historical denominator')
    require(type(cases) is list and [row.get('case_id') for row in cases] == expected,
            'all complete actual gate rows required for producer attachment')
    for row in cases:
        require(type(row.get('actual_execution')) is dict,
                'actual execution evidence required, not a producer label')
        _validate_execution(row['actual_execution'])
        _digest(row.get('actual_output_sha256'), 'actual gate output')
    result = {'format': ATTACHMENT_FORMAT, 'producer': 'verified_oracle_netlist',
        'producer_binding': producer_binding, 'historical_registry': artifact(registry_path),
        'cases': cases, 'case_ids': expected,
        'qualification_scope': 'Source/gate correctness is independently retained. Current targets are actual complete gate outputs.'}
    output = Path(output).absolute()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_name('.' + output.name + '.' + uuid.uuid4().hex + '.uncommitted')
    try:
        _new(temporary, result)
        validate_current(producer_path=temporary, gold_root=gold_root,
            historical_registry_path=registry_path, expected_case_ids=expected,
            expected_producer_binding=producer_binding)
        os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return result


def validate_same_gold_registry(check, historical_registry_path):
    """Return the unchanged historical registry only for exact same gold.

    This route preserves origin, contexts and existing metric validation. It
    cannot be used for JPEG's real knownness gains or a changed gold payload.
    """
    require(type(check) is dict and check.get('passed') is True and
            check.get('case_ids'), 'current producer guard result required')
    path = Path(historical_registry_path).resolve()
    require(check.get('historical_registry', {}).get('sha256') == sha(path),
            'historical registry differs from validated current producer')
    registry = _json(path)
    require(registry['expected_case_ids'] == check['case_ids'], 'functional denominator differs')
    facts = {row['functional_case_id']: row for row in registry['cases']}
    for row in check['cases']:
        fact = facts[row['case_id']]
        require(fact['oracle_gold_sha256'] in (row['gold']['sha256'], row.get('payload_sha256')) and
                row['samples'] == fact['samples'] and
                row.get('defined_bits', fact['oracle_defined_bits']) == fact['oracle_defined_bits'],
                'current gold differs; use explicit current-target validation, not historical registry')
    return registry


def validate_report_targets(report, check, *, case_name_key='name',
                            current_gold_key='current_reference', defined_bits_key='defined_bits',
                            allow_historical_identical=False):
    """Bind actual F results to guarded current targets without changing rows.

    This is an attachment, not a new F verdict. Every already-complete result
    remains Boolean and its original current-gold hash/count must match. For
    exact historical bytes only, callers may explicitly select their original
    reference field; JPEG must use current_reference and natural current bits.
    """
    require(type(check) is dict and check.get('passed') is True and
            check.get('format') in (GUARD_FORMAT, 'chip-authoritative-gate-gold-check-v1'),
            'validated current gold check required')
    require(type(report) is dict and type(report.get('cases')) is list,
            'complete original functional report required')
    rows = report['cases']
    require([row.get(case_name_key) for row in rows] == check['case_ids'],
            'functional report denominator differs from current gold')
    facts = {row['case_id']: row for row in check['cases']}
    for row in rows:
        name = row[case_name_key]
        fact = facts[name]
        require(type(row.get('passed')) is bool and row.get('evaluated', True) is True and
                row.get('samples') == fact['samples'], 'incomplete original current-gold F verdict')
        target = row.get(current_gold_key)
        require(type(target) is dict and target.get('sha256') == fact['gold']['sha256'],
                'actual functional comparator did not use current gate gold: ' + name)
        if 'defined_bits' in fact:
            require(type(row.get(defined_bits_key)) is int and row[defined_bits_key] == fact['defined_bits'],
                    'actual F compared an inherited source mask: ' + name)
        elif not allow_historical_identical:
            raise RuntimeError('explicit same-payload historical route required')
        for key in ('error', 'infrastructure_error'):
            require(not row.get(key), 'functional case infrastructure error cannot be attached')
    result = deepcopy(report)
    result['current_gold_production'] = deepcopy(check)
    result['current_gold_origin'] = 'verified_oracle_netlist'
    result['historical_registry_role'] = 'Immutable source/gate and same-graph PPA qualification; current F targets are checked separately.'
    return result


def validate_output(*, functional_case_id, observed, current_gold, samples,
                    codec='exact_payload', interface=None, output=None):
    """Read-only complete current-gold comparison for baseline/P revalidation.

    ``binary_words`` preserves every 0/1/x/z output bit (BIR). ``jpeg_native``
    projects only the original J-line framing and response echo columns; it
    never masks output ports by enable/valid. ``exact_payload`` proves a saved
    oracle output payload is literally the newly selected complete target.
    """
    actual = Path(observed['path'])
    target = Path(current_gold['path'])
    require(artifact(actual)['sha256'] == observed['sha256'] and
            artifact(target)['sha256'] == current_gold['sha256'],
            'actual/current output artifact changed')
    _count(samples, 'complete current output samples', positive=True)
    before = [(actual, sha(actual)), (target, sha(target))]
    mismatch, compared, defined = None, 0, 0
    if codec == 'exact_payload':
        require(_payload_sha(actual) == _payload_sha(target),
                'saved actual complete output differs from current gold payload')
        compared, defined = samples, None
    else:
        require(interface is not None, 'bound full output interface required')
        interface_path = Path(interface['path'])
        require(artifact(interface_path)['sha256'] == interface['sha256'], 'output interface changed')
        schema = _json(interface_path)
        if codec == 'binary_words':
            ports = schema.get('outputs', schema.get('interface', {}).get('outputs'))
            require(type(ports) is dict and ports, 'complete typed output interface required')
            names, widths = list(ports), list(ports.values())
            responses = 0
        elif codec == 'jpeg_native':
            names = schema['output_order']
            widths = [schema['interface']['outputs'][name] for name in names]
            responses = len(schema['response_order'])
        else:
            raise RuntimeError('unsupported pure current-output codec')
        require(all(type(width) is int and width > 0 for width in widths), 'positive complete output widths required')
        def opened(path):
            return gzip.open(path, 'rt', encoding='ascii', newline='') if path.suffix == '.gz' else path.open('rt', encoding='ascii', newline='')
        def words(stream, *, actual_side):
            vcd_notices = 0
            for line in stream:
                require(line.endswith('\n'), 'truncated current output line')
                values = line.rstrip('\n').split()
                if codec == 'jpeg_native':
                    if actual_side:
                        if not line.startswith('J '):
                            if re.fullmatch(r'VCD info: dumpfile [^\r\n]+ opened for output\.\s*', line):
                                vcd_notices += 1
                                require(vcd_notices == 1, 'duplicate native VCD framing notice')
                                continue
                            require(not line.strip() or re.fullmatch(r'[^\s:]+:[0-9]+: \$finish called at [0-9]+ \([0-9]+[munpf]?s\)\s*', line) is not None,
                                    'unexpected trusted JPEG output framing')
                            continue
                        require(len(values) == 3 + responses + len(names), 'incomplete full JPEG output fields')
                        tag, values = values[1:3], values[3 + responses:]
                    else:
                        require(len(values) == 2 + len(names), 'incomplete current JPEG gold fields')
                        tag, values = values[:2], values[2:]
                    yield tag, values
                else:
                    yield None, values
        with opened(actual) as stream, opened(target) as reference:
            left, right = iter(words(stream, actual_side=True)), iter(words(reference, actual_side=False))
            for index in range(samples):
                a, b = next(left, None), next(right, None)
                require(a is not None and b is not None, 'missing row is infrastructure, not a functional mismatch')
                if codec == 'jpeg_native':
                    tag = [str(index // 2), 'L' if index % 2 == 0 else 'H']
                    require(a[0] == b[0] == tag, 'current JPEG sampling sequence changed')
                require(len(a[1]) == len(b[1]) == len(widths), 'full output field denominator changed')
                for name, width, value, wanted in zip(names, widths, a[1], b[1]):
                    require(len(value) == len(wanted) == width and
                            not set(value.lower()) - set('01xz') and not set(wanted.lower()) - set('01xz'),
                            'malformed four-state current output')
                    value, wanted = value.lower(), wanted.lower()
                    for bit, (got, expected) in enumerate(zip(value, wanted)):
                        if expected in '01':
                            defined += 1
                            if got != expected and mismatch is None:
                                mismatch = {'sample': index, 'port': name, 'bit': width - bit - 1,
                                            'expected': expected, 'actual': got}
                compared += 1
            require(next(left, None) is None and next(right, None) is None,
                    'extra output rows after complete current-gold sample count')
        before.append((interface_path, interface['sha256']))
    require(all(sha(path) == digest for path, digest in before), 'current output comparison input changed')
    result = {'format': 'chip-verified-netlist-current-output-validation-v1',
        'functional_case_id': functional_case_id, 'passed': mismatch is None,
        'full_case_completed': True, 'cycle_exact': True, 'samples': compared,
        'oracle_defined_bits': defined, 'defined_bits_compared': defined,
        'codec': codec, 'interface': interface, 'observed': observed, 'current_gold': current_gold,
        'actual_netlist_gold_comparison': True, 'original_function_executed_unmodified': False,
        'comparator_source': artifact(Path(__file__).resolve()), 'first_mismatch': mismatch}
    if output is not None:
        _new(Path(output).absolute(), result)
    return result
