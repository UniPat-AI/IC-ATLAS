"""Separate native-cell power estimation after complete functional all-pass.

The unchanged native model is compiled with one accepted F netlist replaced by
its authenticated measurement-only scalar-state estimate. Only the declared
external storage response X bits are replaced in the separately bound P input.
All real input reset/warm-up transactions and full defined-gold comparisons run.
Neither transformation is imported into F, public probe, or functional gold.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

RULE_SHA = 'f5f65c99740bef6400f9bce7e9e5de16cb8d918b6ee58ad1daff6cf1d988378f'
RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
STIMULUS_RULE = 'chip-power-only-boundary-storage-x-to-0-v1'
ROLE = 'power_only_initial_state_view'


class PowerUnavailable(RuntimeError):
    """Candidate-caused unavailable power: F kept, no final reward, not an infrastructure error."""


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def ref(path):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path)}


def save(path, value):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def checked(item):
    path = Path(item['path']).resolve(strict=True)
    if sha(path) != item['sha256']:
        raise ValueError('trusted artifact changed: ' + str(path))
    return path


def load(item, name):
    spec = importlib.util.spec_from_file_location(name, checked(item))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module



def capture(*, root, config, binding_path, cases, cycle, input_check, compare, align,
            compile_timeout, case_timeout, replay_uid=1002, compile_power=None,
            functional_profile=None):
    """Write one power-case record per fixed power case; return ([(id, path)], summary).

    config: the sealed power configuration (direct_netlist_runtime.power_init/.power_stimulus/
    .typed_transport_profile, simulation_model, power_stimulus_storage_fields).
    cases: [{'id', 'functional_case_id', 'f_record': path of the F-side power-case descriptor,
             'stimulus': path, 'gold': path, 'capture_start_fs', 'capture_end_fs'}]
    input_check(execution_ref, binding_ref, stimulus_ref) -> typed input proof
    compare(gold_path, output_ref, case) -> {'passed': bool, 'oracle_defined_bits': int,
                                            'samples': int, 'comparator_sha256': str, 'result': ...}
    align(f_alignment, run, comparison, case, proof_ref) -> alignment document for the power execution."""
    root, binding_path = Path(root), Path(binding_path)
    support = config['direct_netlist_runtime']
    rule_ref, stim_ref = support['power_init'], support['power_stimulus']
    if rule_ref['sha256'] != RULE_SHA:
        raise ValueError('pinned power-only initial-state rule module required')
    rule = load(rule_ref, '_power_capture_initial_state_rule')
    srule = load(stim_ref, '_power_capture_stimulus_rule')
    warm_ref = support['power_warmup']
    warm = load(warm_ref, '_power_capture_complete_pin_warmup')
    if rule.RULE != RULE or srule.RULE != STIMULUS_RULE:
        raise ValueError('unexpected power-only initial-state rule')
    binding = json.loads(binding_path.read_text())
    if binding.get('format') != 'chip-submitted-netlist-functional-binding-v1' or binding.get('mapping_executed') is not False:
        raise ValueError('actual F compilation binding required')
    if config['simulation_model']['sha256'] != binding['fixed_cell_model_sha256']:
        raise ValueError('power capture and F use different fixed cell models')
    functional_view = checked(binding['functional_simulation'])
    cells = checked(config['simulation_model'])
    profile_doc = json.loads(checked(support['typed_transport_profile']).read_text())
    order, formats = profile_doc['input_format_order'], profile_doc['input_formats']
    storage = config.get('power_stimulus_storage_fields')
    if root.exists():
        raise ValueError('fresh power-capture directory required')
    root.mkdir(mode=0o755)
    for name in ('view', 'stimulus', 'cases'):
        (root / name).mkdir(mode=0o755)
    view, state = root / 'view' / 'power-functional.v', root / 'view' / 'power-init.json'
    power_cells = root / 'view' / 'official-power-cells.v'
    receipt = rule.write(functional_view, cells, view, power_cells, state, catalog_path=checked(config['model_contract']))
    view.chmod(0o444)
    state.chmod(0o444)
    if (receipt['rule'] != RULE or receipt['scoring_rule_view'] is not True
            or receipt['functional_view_sha256'] != binding['functional_simulation']['sha256']
            or receipt['power_view_sha256'] != sha(view)
            or receipt['private_catalog_sha256'] != config['model_contract']['sha256']
            or receipt['helper_sha256'] != rule_ref['sha256']):
        raise ValueError('power view differs from its rule receipt')
    reused = receipt['determinized_state_instances'] == 0
    if reused and view.read_bytes() != functional_view.read_bytes():
        raise ValueError('no-op power view must equal the accepted F view')
    common = {'rule_module': rule_ref, 'reused_functional_compilation': reused,
              'power_view': ref(view), 'power_initial_state': ref(state), 'power_cells': ref(power_cells)}
    compile_receipt = json.loads(checked(binding['compiler_receipt']).read_text())
    profile_path = (Path(functional_profile) if functional_profile is not None
                    else checked(binding['compiler_receipt']).parent / 'model-profile.json')
    f_profile = json.loads(profile_path.read_text())
    if f_profile.get('model') != {k: binding['compiled_model'][k] for k in f_profile.get('model', {})}:
        raise ValueError('F model profile differs from the F binding')
    # Serialized JSON dictionaries may be key-sorted. Port and format order is
    # an ABI: recover it from the explicit F order arrays, never dict insertion.
    ordered_interface = dict(f_profile['interface'])
    for direction, key in (('inputs', 'input_port_order'), ('outputs', 'output_port_order')):
        declared = f_profile.get(key)
        fields = ordered_interface[direction]
        if type(declared) is not list or len(set(declared)) != len(declared) or set(declared) != set(fields):
            raise ValueError('F profile needs an exact explicit ' + key)
        ordered_interface[direction] = {name: fields[name] for name in declared}
    f_profile = dict(f_profile, interface=ordered_interface)
    compile_formats = compile_receipt.get('input_formats', formats)
    if set(compile_formats) != set(order):
        raise ValueError('F input formats differ from the explicit typed transport order')
    ordered_formats = {name: compile_formats[name] for name in order}
    if reused:
        profile, power_binding_path = f_profile, binding_path
    else:
        if compile_power is not None:
            # The task supplies its original builder (e.g. compile_argv_factory and
            # complete closure receipt), changing only the functional-netlist path.
            # Both reader and composer still verify the strict F/P compile relation.
            profile = compile_power(view, cells, root / 'compiled', f_profile, compile_receipt)
        else:
            tools, plugins = compile_receipt['tools'], compile_receipt['runtime_dependencies']
            if len(tools) != 2 or len(plugins) != 1:
                raise ValueError('non-default native compiler closure requires the original task compile_power callback')
            uid = compile_receipt.get('compiler_uid')
            profile = cycle.compile_model(view, cells, f_profile['interface'], root / 'compiled', compiler=tools[0]['path'],
                                          vvp=tools[1]['path'], plugin=dict(plugins[0]),
                                          clock_port=f_profile['clock_port'], input_formats=ordered_formats,
                                          timeout=compile_timeout, uid=None if uid in (None, 0) else uid, additional_sources=[power_cells])
        power_compile = Path(profile['compile_receipt']['path'])
        compilation = json.loads(power_compile.read_text())
        power_binding = {
            'format': 'chip-submitted-netlist-functional-binding-v1', 'role': ROLE,
            'power_initial_state_rule': RULE, 'mapping_executed': False,
            'functional_binding': ref(binding_path), 'functional_view': binding['functional_simulation'],
            'functional_simulation': ref(view), 'power_initial_state': ref(state), 'power_cells': ref(power_cells),
            'compiler_receipt': ref(power_compile),
            'compiled_model': dict(profile['model'], argv_path=compilation['model']['argv_path']),
            'scope': 'Power capture only: native scalar-state estimate before the same real input sequence; F grading never uses this model.'}
        for key in ('intake_receipt', 'hardware_graph', 'physical_netlist', 'initial_state',
                    'library_sha256', 'fixed_cell_model_sha256', 'submitted_netlist_sha256'):
            power_binding[key] = binding[key]
        power_binding_path = root / 'power-binding.json'
        save(power_binding_path, power_binding)
    records, storage_bits = [], {}
    for case in cases:
        fid = case['functional_case_id']
        capture_id = case['id']
        if not isinstance(capture_id, str) or not capture_id or Path(capture_id).name != capture_id or capture_id in ('.', '..'):
            raise ValueError('unique safe power-window ID required')
        f_case_path = Path(case['f_record'])
        f_case = json.loads(f_case_path.read_text())
        functional = checked(f_case['original_stimulus'])
        if functional.resolve() != Path(case['stimulus']).resolve() or sha(functional) != sha(case['stimulus']):
            raise ValueError('F-side power descriptor uses another fixed stimulus')
        power_stimulus = root / 'stimulus' / (capture_id + '.rows')
        stim_receipt_path = root / 'stimulus' / (capture_id + '.json')
        f_alignment = json.loads(checked(f_case['alignment']).read_text())
        power_bytes, sreceipt, gold_bytes, wreceipt = warm.prepare(config, profile_doc, srule,
                f_case['original_stimulus'], ref(case['gold']), f_alignment['samples'],
                f_alignment['oracle_defined_bits'])
        power_stimulus.write_bytes(power_bytes)
        save(stim_receipt_path, sreceipt)
        full_gold = root / 'stimulus' / (capture_id + '.expected.samples')
        full_gold.write_bytes(gold_bytes); full_gold.chmod(0o444)
        warm_path = root / 'stimulus' / (capture_id + '.warmup.json')
        save(warm_path, wreceipt); warm_path.chmod(0o444)
        warm_record = dict(rule_module=warm_ref, receipt=ref(warm_path))
        power_stimulus.chmod(0o444)
        stim_receipt_path.chmod(0o444)
        storage_bits[capture_id] = sreceipt['external_storage_determinized_bits']
        reused_capture = reused and sreceipt['external_storage_determinized_bits'] == 0 and wreceipt['prefix_rows'] == 0
        work = root / 'cases' / capture_id
        work.mkdir(mode=0o755)
        stim = {'rule_module': stim_ref, 'stimulus': ref(power_stimulus), 'receipt': ref(stim_receipt_path),
                'reused_functional_capture': reused_capture}
        if reused_capture:
            stim['consumed_stimulus'] = f_case['original_stimulus']
            record = dict(f_case, power_model=dict(common, power_binding=ref(binding_path)),
                          power_stimulus=stim, functional_power_case=ref(f_case_path))
            save(work / 'power-case.json', record)
            records.append((case['id'], work / 'power-case.json'))
            continue
        replay = work / 'replay'
        shift = wreceipt['prefix_duration_fs']
        run = cycle.run_case(profile, None, replay, stimulus_ref=ref(power_stimulus), timeout=case_timeout,
                             uid=replay_uid, capture_start_fs=case['capture_start_fs'] + shift,
                             capture_end_fs=case['capture_end_fs'] + shift)
        comparison = compare(full_gold, run['output'], dict(case, cycles=wreceipt['total_rows']))
        if comparison.get('passed') is not True:
            raise PowerUnavailable('power-only replay differs from the oracle-defined gold in ' + fid)
        proof = input_check(ref(replay / 'case-execution.json'), ref(power_binding_path), ref(power_stimulus))
        save(work / 'input-proof.json', proof)
        alignment = align(f_alignment, run, comparison, case, ref(work / 'input-proof.json'))
        alignment['samples'] = wreceipt['total_rows']
        alignment.update(functional_alignment=f_case['alignment'], functional_execution=f_case['execution'],
                         power_replay_comparison={'passed': True, 'output_sha256': run['output']['sha256'],
                             'samples': comparison['samples'], 'oracle_defined_bits': comparison['oracle_defined_bits'],
                             'comparator_sha256': comparison['comparator_sha256'], 'reference_sha256': sha(full_gold),
                             'case_result': comparison['result']})
        save(work / 'alignment.json', alignment)
        stim['consumed_stimulus'] = ref(power_stimulus)
        record = dict(f_case, execution=ref(replay / 'case-execution.json'), alignment=ref(work / 'alignment.json'),
                      power_model=dict(common, power_binding=ref(power_binding_path)), power_stimulus=stim,
                      power_warmup=warm_record,
                      functional_power_case=ref(f_case_path), power_input_proof=ref(work / 'input-proof.json'))
        save(work / 'power-case.json', record)
        records.append((case['id'], work / 'power-case.json'))
    summary = dict(receipt, reused_functional_compilation=reused, external_storage_determinized_bits_by_case=storage_bits)
    return records, summary
