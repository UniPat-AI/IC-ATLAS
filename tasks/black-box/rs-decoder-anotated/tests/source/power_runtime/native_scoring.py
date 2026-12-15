"""Private read-only native-TB observer composition; no numerical algorithms.

The trusted verifier supplies this manifest. Every native admission is rerun
read-only by the pinned power adapter. F and observer compilations are distinct.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from itertools import zip_longest

BASELINE_SHA = 'fa670c6a427bd360271e19a9c060ea4b0b5354bf53698959aed04fd7045334ec'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
BINDER_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
METHOD = 'native-direct-submitted-netlist-own-vcd-consumed-activity-v1'
POWER_SHA = '551070dc674eb940d5dc372d22cf8c501127ba664715a58033e177385f4ec6a9'
RUNTIME_SHA = 'bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'


def require(value, message):
    if not value:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            digest.update(block)
    return digest.hexdigest()


class Reader:
    """Same immutable artifact reader as the frozen event composer."""
    def __init__(self):
        self.identities = {}

    def path(self, ref):
        require(type(ref) is dict and isinstance(ref.get('path'), str), 'missing trusted artifact')
        path = Path(ref['path'])
        require(path.is_absolute(), 'trusted artifacts need absolute paths')
        path = path.resolve(strict=True)
        identity = ref.get('sha256')
        require(isinstance(identity, str) and len(identity) == 64
                and set(identity) <= set('0123456789abcdef'), 'invalid trusted artifact hash')
        if path not in self.identities:
            require(sha(path) == identity, 'trusted artifact changed: ' + str(path))
            self.identities[path] = identity
        require(self.identities[path] == identity, 'conflicting artifact identities: ' + str(path))
        return path

    def doc(self, ref):
        result = json.loads(self.path(ref).read_text())
        require(type(result) is dict, 'trusted receipt must be an object')
        return result

    def module(self, ref, name, expected=None):
        path = self.path(ref)
        if expected is not None:
            require(ref['sha256'] == expected, 'unsupported shared implementation: ' + name)
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def unchanged(self):
        for path, identity in self.identities.items():
            require(sha(path) == identity, 'artifact changed while composing: ' + str(path))


def validate_native_registry(proof, fcase, registry, case, execution, binding, power_binding):
    """Cross-bind the owner's source-validated P proof to independent final F."""
    fid = fcase['functional_case_id']
    require(proof.get('qualified') is True and proof.get('full_case_completed') is True
            and proof.get('cycle_exact') is True
            and proof.get('native_driver_and_known_inputs_preserved') is True
            and proof.get('functional_case_id') == fid
            and proof.get('case_result', {}).get('passed') is True,
            'complete original oracle-defined P comparison required')
    require(type(proof.get('original_complete_input_rows')) is int
            and proof['original_complete_input_rows'] > 0,
            'source-validated complete input row count required')
    require(type(proof.get('original_complete_sample_count')) is int
            and type(proof.get('oracle_defined_bits')) is int
            and type(proof.get('defined_bits_compared')) is int
            and proof.get('original_complete_sample_count') == fcase['samples']
            and proof.get('oracle_defined_bits') == proof.get('defined_bits_compared')
                == fcase['oracle_defined_bits'], 'native P output denominator differs from final F')
    for key, expected in {
        'canonical_stimulus_sha256': fcase['canonical_stimulus_sha256'],
        'canonical_stimulus_policy_sha256': registry['canonical_stimulus_policy_sha256'],
    }.items():
        require(proof.get(key) == expected, 'native input differs from final F: ' + key)
    require(proof['reference_gold']['sha256'] == fcase['oracle_gold_sha256']
            and proof['comparator']['sha256'] == registry['oracle_comparator_sha256'],
            'P comparison differs from independent RTL gold/comparator')
    require(proof['original_testbench'] == case['original_testbench']
            and proof['original_stimulus'] == case['original_stimulus']
            and proof['observed'] == execution['output'], 'native proof artifact association differs')
    require(binding['compiled_model']['path'] != power_binding['compiled_model']['path']
            and binding['compiler_receipt']['path'] != power_binding['compiler_receipt']['path']
            and binding['compiled_model']['sha256'] != power_binding['compiled_model']['sha256']
            and binding['compiler_receipt']['sha256'] != power_binding['compiler_receipt']['sha256'],
            'observer requires a distinct actual P compilation, never samecompile retagging')


def validate_compile_projection(projection, binding):
    """Require native P-only state estimate, original inputs and unchanged precision and unchanged native precision."""
    require(projection.get('qualified') is True
            and projection.get('compilation_relation') == 'official_udp_estimate_clones_and_observer'
            and all(type(projection.get(key)) is int and projection[key] == 1000 for key in
                ('actual_global_precision_fs', 'functional_global_precision_fs',
                 'power_global_precision_fs')),
            'qualified precision-preserving 1000fs real-input/observer compilation required')
    startup = projection.get('power_testbench')
    require(type(startup) is dict and startup.get('format') == 'chip-power-only-stable-external-startup-v1'
            and startup.get('procedural_assignments_and_absolute_event_times_unchanged') is True,
            'independently regenerated exact P-only startup testbench required')
    view = projection.get('power_initialization_view')
    require(type(view) is dict and view.get('format') == 'chip-native-power-official-udp-estimate-view-v59',
            'explicit checked native measurement-only state view required')
    change = view.get('change', {})
    require(change.get('rule') == 'chip-power-only-official-udp-initial-state-estimate-v1'
            and change.get('fill') == '0' and change.get('scoring_rule_view') is True
            and change.get('private_catalog_sha256') == '280397568aff554bda74050d920d7621347bfb5b5b3056d0910d67bce00cfdfe'
            and change.get('helper_sha256') == '0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8'
            and change.get('official_model_sha256') == binding['fixed_cell_model_sha256']
            and change.get('power_cells_sha256') == view.get('power_cells', {}).get('sha256')
            and projection.get('private_power_cells') == view.get('power_cells')
            and change.get('notifier_assignments') == 0
            and change.get('determinized_via_INIT_Q') == 0
            and change.get('external_storage_determinized_bits') == 0
            and view.get('functional_view', {}).get('sha256') == binding['functional_simulation']['sha256']
            and view.get('fixed_cell_model', {}).get('sha256') == binding['fixed_cell_model_sha256']
            and change.get('functional_view_sha256') == view['functional_view']['sha256']
            and change.get('power_view_sha256') == view.get('power_view', {}).get('sha256'),
            'power identity relation differs from the same submitted F/model')


def _power_case(reader, item, planned, fcase, registry, binding, manifest,
                intake, owner, config, score, core, adapter):
    native, case = reader.doc(item['native_metrics']), reader.doc(item['case_record'])
    cid, fid = planned['id'], planned['functional_case_id']
    require(case.get('format') == 'chip-direct-netlist-native-tb-power-case-v1'
            and case.get('power_case_id') == cid and case.get('functional_case_id') == fid
            and case.get('window_exact') == planned['window']
            and case.get('testcase_manifest_sha256') == manifest['power_plan']['sha256']
            and case['original_stimulus']['sha256'] == planned['stimulus_sha256'],
            'native case differs from fixed complete plan')
    admission = adapter.verify_case(reader.path(manifest['power_config']), reader.path(manifest['intake']),
        reader.path(manifest['functional_binding']), reader.path(item['case_record']),
        reader.path(manifest['full_functional_result']), manifest['expected_functional_case_ids'],
        power_plan_path=reader.path(manifest['power_plan']))
    require(admission.get('qualified') is True and admission.get('numeric_power_executed') is False,
            'read-only native case admission required')
    projection = admission['observer_compile_projection']
    validate_compile_projection(projection, binding)
    execution, p_binding = reader.doc(case['execution']), reader.doc(case['power_binding'])
    proof = admission['native_input_binding']
    require(proof.get('functional_registry') == manifest['functional_workload_evidence'],
            'native reader used another independent final F registry')
    if 'observer_compile_projection' in proof:
        require(proof['observer_compile_projection'] == admission['observer_compile_projection'],
                'native reader and admission used different actual compilations')
    validate_native_registry(proof, fcase, registry, case, execution, binding, p_binding)
    for ref in (proof['reference_gold'], proof['comparator'], proof['original_testbench'],
                proof['original_stimulus'], proof['observed'], execution['vcd']):
        reader.path(ref)
    for key in ('observer_compile_projection', 'native_input_binding',
                'waveform_compiled_model_sha256', 'power_compilation_binding_sha256'):
        require(native.get(key) == admission.get(key), 'native admission/measurement differs: ' + key)
    for key, expected in {
        'format': 'chip-power-metrics-v1', 'status': 'ok', 'method': METHOD,
        'mapping_executed': False, 'power_case_id': cid, 'functional_case_id': fid,
        'fixed_power_plan_sha256': manifest['power_plan']['sha256'],
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'full_functional_result_sha256': manifest['full_functional_result']['sha256'],
        'actual_case_record_sha256': item['case_record']['sha256'],
        'intake_result_sha256': manifest['intake']['sha256'],
        'hardware_graph_sha256': intake['hardware_graph_sha256'],
        'initial_state_sha256': intake['initial_state_sha256'],
        'fixed_cell_model_sha256': binding['fixed_cell_model_sha256'],
        'functional_model_sha256': binding['compiled_model']['sha256'],
        'core_sha256': CORE_SHA, 'measurement_code_sha256': CORE_SHA,
        'bounded_runtime_sha256': RUNTIME_SHA,
        'sta_payload_sha256': PAYLOAD_SHA, 'window_exact': planned['window'],
        'stimulus_sha256': planned['stimulus_sha256'],
        'direct_power_adapter_sha256': POWER_SHA,
        'actual_producer_format': 'chip-native-testbench-execution-v1',
        'scope': case['scope'],
    }.items():
        require(native.get(key) == expected, 'native P receipt differs: ' + key)
    require(native.get('measurement_id') == score.canonical_sha256(
        {k: v for k, v in native.items() if k != 'measurement_id'}), 'native P identity mismatch')
    require(native['bindings']['config'] == manifest['power_config']['sha256']
            and native['bindings']['netlist'] == owner['mapped_netlist_sha256']
            and native['bindings']['vcd'] == execution['vcd']['sha256'],
            'native P consumed another configuration/graph/waveform')
    native_manifest = reader.doc(item['native_manifest'])
    reader.path(item['sta_header'])
    require(native['bindings']['manifest'] == item['native_manifest']['sha256']
            and native['executed_header_sha256'] == item['sta_header']['sha256'],
            'actual native manifest/header differs')
    for key, expected in {
        'case_ids': [cid], 'netlist_sha256': owner['mapped_netlist_sha256'],
        'vcd_sha256': execution['vcd']['sha256'], 'window_exact': planned['window'],
        'testcase_manifest_sha256': manifest['power_plan']['sha256'],
        'compiled_simulation_model_sha256': p_binding['compiled_model']['sha256'],
        'functional_compiled_model_sha256': binding['compiled_model']['sha256'],
        'observer_compile_projection': admission['observer_compile_projection'],
        'functional_binding_sha256': manifest['functional_binding']['sha256'],
        'initial_state_sha256': intake['initial_state_sha256'], 'mapping_executed': False,
    }.items():
        require(native_manifest.get(key) == expected, 'native measurement manifest differs: ' + key)
    artifacts = item['activity_artifacts']
    audit = core.verify_activity_consumption_result(native,
        activity_path=reader.path(artifacts['independent_vcd_activity']),
        pins_path=reader.path(artifacts['physical_pin_inventory']),
        annotation_path=reader.path(artifacts['annotation_snapshot']),
        consumed_path=reader.path(artifacts['consumed_activity']), expected_payload_sha256=PAYLOAD_SHA)
    require(audit.get('qualified') is True, 'unqualified actual physical-pin activity')
    window_sha, duration = score.window_identity(planned['window'])
    score._close(native['vcd']['duration_ns'] * 1e-9, duration, 'actual native P window duration')
    for key in ('internal_w', 'switching_w', 'leakage_w', 'total_w'):
        score._number(native['power'][key], 'actual native ' + key)
    validation = dict(format='chip-ppa-power-oracle-validation-v1', kind='oracle_reference_defined',
        full_case_completed=True, passed=True, cycle_exact=True, functional_case_id=fid,
        canonical_stimulus_sha256=fcase['canonical_stimulus_sha256'],
        canonical_stimulus_policy_sha256=registry['canonical_stimulus_policy_sha256'],
        reference_sha256=fcase['oracle_gold_sha256'], samples=fcase['samples'],
        oracle_defined_bits=fcase['oracle_defined_bits'], comparator_sha256=registry['oracle_comparator_sha256'],
        output_trace_sha256=execution['output']['sha256'], driver_request_sha256=item['case_record']['sha256'],
        replay_sha256=case['execution']['sha256'], vcd_sha256=execution['vcd']['sha256'],
        mapped_netlist_sha256=owner['mapped_netlist_sha256'])
    return dict(id=cid, energy_j=native['power']['total_w'] * duration, duration_s=duration,
        vcd_sha256=execution['vcd']['sha256'], measurement_id=native['measurement_id'],
        stimulus_sha256=planned['stimulus_sha256'], window_sha256=window_sha,
        mapped_netlist_sha256=owner['mapped_netlist_sha256'], ad_metric_sha256=owner['ad_metric_sha256'],
        native_metric_sha256=item['native_metrics']['sha256'], oracle_output_validation=validation,
        actual_complete_input_proof=proof, observer_compile_projection=admission['observer_compile_projection'],
        power_compilation_binding=case['power_binding'], waveform_compiled_model=p_binding['compiled_model'])


def _trace_sample_rows(reader, original_ref, binding_ref, registry_ref, witness_ref, expected):
    original, binding = reader.doc(original_ref), reader.doc(binding_ref)
    registry, witness = reader.doc(registry_ref), reader.doc(witness_ref)
    require(witness.get('format') == 'chip-native-trace-sample-witness-v1'
            and witness.get('original_full_functional') == original_ref
            and witness.get('registry') == registry_ref, 'trace witness belongs to another F/registry')
    require(original.get('format') == 'chip-direct-netlist-full-functional-v1'
            and original.get('binding_sha256') == binding_ref['sha256'], 'trace F binding differs')
    source = reader.doc(witness['original_report'])
    require(original['original_full_f']['sha256'] == witness['original_report']['sha256']
            and source.get('actual_model_sha256') == binding['compiled_model']['sha256'],
            'original raw F report/model differs from trace witness')
    original_rows = original.get('case_results')
    source_rows = source.get('cases')
    require(type(original_rows) is dict and set(original_rows) == set(expected)
            and type(source_rows) is list and len(source_rows) == len(expected)
            and len({row['name'] for row in source_rows}) == len(expected)
            and {row['name']:row for row in source_rows} == original_rows,
            'full F projection changed original raw verdicts')
    cases = witness.get('cases')
    require(type(cases) is list and len(cases) == len(expected)
            and len({row['id'] for row in cases}) == len(expected)
            and {row['id'] for row in cases} == set(expected), 'trace witness denominator differs')
    cases = {row['id']:row for row in cases}
    registry_rows = {row['functional_case_id']:row for row in registry['cases']}
    require(len(registry_rows) == len(expected) and set(registry_rows) == set(expected),
            'registry denominator differs from trace evidence')
    rows = []
    for cid in expected:
        raw, witness_row, registered = original_rows[cid], cases[cid], registry_rows[cid]
        require(raw.get('name') == cid and raw.get('passed') is True and raw.get('evaluated') is True,
                'complete passed original trace result required')
        require(witness_row['original_output_path'] == raw['output_trace_path']
                and witness_row['trace']['sha256'] == raw['output_trace_sha256']
                and witness_row['gold']['sha256'] == registered['oracle_gold_sha256'],
                'trace/gold differs from original result or registry')
        trace, gold = reader.path(witness_row['trace']), reader.path(witness_row['gold'])
        samples = bits = 0
        with trace.open() as observed, gold.open() as reference:
            for actual, wanted in zip_longest(observed, reference):
                require(actual is not None and wanted is not None, 'trace length differs from original gold')
                actual, wanted = ''.join(actual.split()).lower(), ''.join(wanted.split()).lower()
                require(actual and len(actual) == len(wanted) and set(actual + wanted) <= set('01xz'),
                        'trace has unsupported bit encoding')
                require(all(b not in '01' or a == b for a,b in zip(actual,wanted)),
                        'trace differs on an original defined output bit')
                samples += 1; bits += sum(b in '01' for b in wanted)
        require(samples == registered['samples'] and bits == registered['oracle_defined_bits'],
                'actual trace sample/defined-bit denominator differs')
        if 'samples' in raw:
            require(raw['samples'] == samples, 'declared raw sample count differs')
        rows.append(dict(raw, samples=samples))
    return original, registry, rows


def attach_native_trace_registry(full_ref, binding_ref, registry_ref, witness_ref, expected, output_path):
    """Read retained bit traces; preserve all raw verdicts in a separate attachment."""
    output = Path(output_path).absolute()
    require(not output.exists(), 'do not overwrite original F or an existing attachment')
    reader = Reader()
    original, registry, rows = _trace_sample_rows(reader, full_ref, binding_ref, registry_ref, witness_ref, expected)
    report = dict(original, source_full_functional_result=full_ref, cases=rows,
        ppa_functional_workload_evidence_sha256=registry_ref['sha256'],
        trace_sample_witness=witness_ref, trace_attachment_code_sha256=sha(__file__))
    binding = reader.doc(binding_ref)
    fields = dict(design_sha256=binding['hardware_graph']['sha256'],
        hardware_graph_sha256=binding['hardware_graph']['sha256'], hardware_graph_format='json',
        functional_sim_sha256=binding['functional_simulation']['sha256'],
        hardware_sim_binding_sha256=binding_ref['sha256'],
        functional_compile_receipt_sha256=binding['compiler_receipt']['sha256'],
        functional_model_sha256=binding['compiled_model']['sha256'])
    report.update({'ppa_' + key:value for key,value in fields.items()})
    reader.unchanged()
    output.parent.mkdir(parents=True,exist_ok=True)
    with output.open('x') as stream:
        stream.write(json.dumps(report,sort_keys=True,indent=2,allow_nan=False)+'\n')
    return {'path':str(output),'sha256':sha(output)}


def _full_functional(helpers, reader, manifest, binding, binding_ref, score):
    """Adapt a keyed native F receipt in memory; retain source bytes and checks."""
    original_ref = manifest['full_functional_result']
    registered_ref = manifest.get('registered_functional_result', original_ref)
    original, registered = reader.doc(original_ref), reader.doc(registered_ref)
    if 'trace_sample_witness' in manifest:
        _, _, rows = _trace_sample_rows(reader, original_ref, binding_ref,
            manifest['functional_workload_evidence'], manifest['trace_sample_witness'],
            manifest['expected_functional_case_ids'])
        require(registered.get('case_results') == original['case_results']
                and registered.get('cases') == rows
                and registered.get('source_full_functional_result') == original_ref
                and registered.get('trace_sample_witness') == manifest['trace_sample_witness']
                and registered.get('trace_attachment_code_sha256') == sha(__file__),
                'trace attachment changed original verdicts or sample evidence')
        normalized = {reader.path(original_ref):dict(original, cases=rows,
            case_results={row['name']:row for row in rows}),
            reader.path(registered_ref):dict(registered, case_results={row['name']:row for row in rows})}
        class TraceReader:
            def __getattr__(self,name):return getattr(reader,name)
            def doc(self,ref):
                path=reader.path(ref)
                return normalized[path] if path in normalized else reader.doc(ref)
        _, _, registry, fields = helpers._full_functional(TraceReader(),manifest,binding,binding_ref,score)
        return original, registered, registry, fields
    if type(original.get('cases')) is not dict:
        return helpers._full_functional(reader, manifest, binding, binding_ref, score)
    require(original.get('format') == 'chip-direct-netlist-full-functional-v1',
            'unsupported keyed functional receipt')
    if registered_ref['sha256'] != original_ref['sha256']:
        for key in original:
            require(registered.get(key) == original[key],
                    'registry attachment changed original F: ' + key)
    expected = manifest['expected_functional_case_ids']
    require(type(expected) is list and expected and all(type(cid) is str and cid for cid in expected)
            and len(expected) == len(set(expected)),
            'functional case IDs must be unique')

    def normalize(document):
        keyed = document.get('cases')
        require(type(keyed) is dict and set(keyed) == set(expected),
                'keyed functional case denominator differs')
        rows = []
        for name in expected:
            row = keyed[name]
            require(type(row) is dict and row.get('case') == name
                    and row.get('name', name) == name,
                    'keyed functional case identity differs: ' + name)
            require(type(row.get('samples')) is int and row['samples'] > 0,
                    'keyed F sample count must remain an actual positive integer')
            if 'compiled_model_sha256' in row:
                require(row['compiled_model_sha256'] == binding['compiled_model']['sha256'],
                        'keyed F row belongs to another compiled model')
            rows.append(dict(row, name=name))
        if 'registered_case_rows' in document:
            require(document['registered_case_rows'] == rows, 'registered case shadow differs from immutable keyed rows')
        return dict(document, registered_case_rows=rows, cases=rows)

    # Resolve and hash through the original Reader before projecting any schema.
    normalized = {reader.path(original_ref): normalize(original),
                  reader.path(registered_ref): normalize(registered)}

    class FunctionalReader:
        def __getattr__(self, name):
            return getattr(reader, name)

        def doc(self, ref):
            path = reader.path(ref)
            return normalized[path] if path in normalized else reader.doc(ref)

    _, _, registry, fields = helpers._full_functional(
        FunctionalReader(), manifest, binding, binding_ref, score)
    return original, registered, registry, fields


def compose(manifest_path, output_path, *, reference=False):
    """Compose all fixed cases, then validate with the unchanged product-v5 scorer."""
    manifest_path, output = Path(manifest_path).resolve(strict=True), Path(output_path).absolute()
    require(not output.exists(), 'do not overwrite original measurements or prior compositions')
    reader = Reader()
    manifest = reader.doc({'path': str(manifest_path), 'sha256': sha(manifest_path)})
    require(manifest.get('format') == 'chip-native-tb-netlist-scoring-inputs-v1', 'invalid private composition manifest')
    require(POWER_SHA is not None, 'native adapter closure has not been frozen')
    helpers = reader.module(manifest['baseline_helpers'], '_native_baseline_helpers', BASELINE_SHA)
    score = reader.module(manifest['scorer'], '_direct_product_v5', SCORER_SHA)
    binder = reader.module(manifest['binding_validator'], '_direct_actual_binding', BINDER_SHA)
    core = reader.module(manifest['power_core'], '_direct_native_power_observer', CORE_SHA)
    adapter = reader.module(manifest['power_adapter'], '_native_tb_adapter', POWER_SHA)
    intake, binding = reader.doc(manifest['intake']), reader.doc(manifest['functional_binding'])
    require(reader.path(binding['intake_receipt']) == reader.path(manifest['intake']),
            'actual compilation is bound to another accepted submission')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.direct-bind-') as tmp:
        rebound = binder.bind(reader.path(manifest['intake']), reader.path(binding['compiler_receipt']),
                              Path(tmp) / 'binding.json')
        require(rebound['binding_sha256'] == manifest['functional_binding']['sha256'],
                'actual netlist/compiler binding does not reproduce')
    full_f, registered, registry, fields = _full_functional(helpers, reader, manifest, binding,
            manifest['functional_binding'], score)
    plan = reader.doc(manifest['power_plan'])
    planned, workload_sha = score.validate_power_plan(plan)
    linked = score.validate_power_functional_plan(plan, registry, manifest['expected_functional_case_ids'])
    config = reader.doc(manifest['power_config'])
    context = plan['direct_measurement_context']
    require(plan['power_context_id'] == score.canonical_sha256(context)
            and context.get('format') == 'chip-direct-netlist-power-context-v1'
            and context.get('method') == METHOD
            and context.get('scorer_sha256') == SCORER_SHA
            and context.get('power_config_sha256') == manifest['power_config']['sha256']
            and context.get('library_sha256') == config['liberty']['sha256'] == plan['library_sha256']
            and context.get('constraints_sha256') == score.canonical_sha256(config['constraints'])
                == plan['constraints_sha256']
            and context.get('fixed_cell_model_sha256') == config['simulation_model']['sha256']
                == binding['fixed_cell_model_sha256']
            and context.get('sta_payload_sha256') == config['sta_payload']['sha256'] == PAYLOAD_SHA
            and context.get('direct_runtime_sha256')
                == {k: v['sha256'] for k, v in config['direct_netlist_runtime'].items()},
            'power context does not bind the actual fixed direct measurement')
    require(config['direct_netlist_runtime']['native_case_validator'] == manifest['input_validator'],
            'native reader differs between power and composition')
    require(any(ref == manifest['power_adapter'] for ref in config['pinned_files']),
            'actual native adapter absent from fixed context')
    source_plan = reader.doc(plan['source_plan'])
    require(all(plan.get(k) == v for k, v in source_plan.items() if k != 'power_context_id'),
            'new context changed original fixed workloads')
    for ref in config['pinned_files'] + list(config['direct_netlist_runtime'].values()):
        reader.path(ref)
    require(config['direct_netlist_runtime']['direct_ad']['sha256'] == manifest['ad_engine']['sha256'],
            'power and AD use different timing implementations')
    raw_ad, owner = helpers._ad_owner(reader, manifest, intake, binding, fields, plan, score)
    items = manifest['power_cases']
    require(type(items) is list and len(items) == len(planned)
            and len({x['id'] for x in items}) == len(items)
            and {x['id'] for x in items} == set(planned),
            'all fixed power cases are required; no partial aggregation')
    rows = [_power_case(reader, item, planned[item['id']], linked[item['id']], registry,
            binding, manifest, intake, owner, config, score, core, adapter) for item in items]
    evidence = dict(owner, format='chip-ppa-power-evidence-v1', default_activity_used=False, cases=rows)
    score.validate_power_functional_evidence(plan, evidence, registry, manifest['expected_functional_case_ids'])
    summary = score.reduce_power_evidence(plan, evidence, owner)
    result = dict(raw_ad)
    result.update(owner)
    result.update(format='chip-ppa-metrics-v2', status='measured', power_status='measured',
        power_quality='actual_mapped_gate_vcd', power_unit='W', power=summary['power_w'],
        power_context_id=plan['power_context_id'], constraints_sha256=plan['constraints_sha256'],
        library_sha256=plan['library_sha256'], workload_sha256=workload_sha,
        power_evidence=evidence, power_measurement_ids=summary['measurement_ids'],
        power_energy_j=summary['energy_j'], power_duration_s=summary['duration_s'],
        power_case_count=summary['case_count'], configuration_id=plan['configuration_id'],
        functional_workload_evidence_sha256=manifest['functional_workload_evidence']['sha256'],
        functional_workload_sha256=score.canonical_sha256(registry),
        actual_measurement_power_plan=manifest['power_plan'],
        context_only_migration=False,
        composition_manifest_sha256=sha(manifest_path), composition_code_sha256=sha(__file__),
        mapping_executed=False, composition_scope='Read-only dual-compile native TB receipts; unchanged product-v5 reducer.')
    result.pop('measurement_id', None)
    result['measurement_id'] = score.canonical_sha256(result)
    score.validate_metrics(result, fields, plan, reference=reference,
            functional_workload_evidence=registry,
            expected_functional_case_ids=manifest['expected_functional_case_ids'])
    reader.unchanged()
    with output.open('x') as stream:
        stream.write(json.dumps(result, indent=2, sort_keys=True, allow_nan=False) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--reference', action='store_true')
    args = parser.parse_args()
    value = compose(args.manifest, args.output, reference=args.reference)
    print(json.dumps({key: value[key] for key in ('status', 'power', 'area', 'delay', 'measurement_id')}))
