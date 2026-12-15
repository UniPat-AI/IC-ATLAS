"""Explicit reference-only F expansion; original native measurements stay unchanged."""
import hashlib
import importlib.util
from pathlib import Path
import sys

SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
SOURCE_COMPOSER_SHA = '7ada60c0560583af63e4a0a63c09e27b6a9f5c5834e942a686a8268dddae337f'


def source_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


core = sys.modules.get('ppa_scoring')
_path = Path(core.__file__) if core is not None else Path(__file__).with_name('ppa_scoring.py')
if source_sha(_path) != SCORER_SHA:
    raise ValueError('pinned scoring implementation required')
if core is None:
    _spec = importlib.util.spec_from_file_location('_functional_expansion_product_v5', _path)
    core = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(core)


def require(value, message):
    if not value:
        raise core.ScoringError(message)


def binding_fields(binding, binding_ref):
    return dict(format='chip-ppa-functional-binding-v2',
        design_sha256=binding['hardware_graph']['sha256'],
        hardware_graph_sha256=binding['hardware_graph']['sha256'], hardware_graph_format='json',
        functional_sim_sha256=binding['functional_simulation']['sha256'],
        hardware_sim_binding_sha256=binding_ref['sha256'],
        functional_compile_receipt_sha256=binding['compiler_receipt']['sha256'],
        functional_model_sha256=binding['compiled_model']['sha256'])


def validate_registry_extension(old, new, old_ids, new_ids):
    left, configurations = core.validate_functional_workload_evidence(old, old_ids)
    right, target_configurations = core.validate_functional_workload_evidence(new, new_ids)
    require(configurations == target_configurations and len(configurations) == 1,
        'F extension must retain the original hardware configuration')
    require(set(left) < set(right), 'F extension must retain every old case and add actual cases')
    require([cid for cid in new_ids if cid in left] == old_ids, 'old F case order changed')
    for key in ('canonical_stimulus_policy_sha256', 'oracle_comparator_sha256', 'oracle_origin', 'oracle_rtl_sha256'):
        require(old.get(key) == new.get(key), 'F extension changed original oracle/policy: ' + key)
    require(all(right[cid] == row for cid, row in left.items()),
        'F extension changed a retained complete input/gold/sample row')
    return dict(old_case_count=len(left), new_case_count=len(right),
        retained_case_ids=list(old_ids), added_case_ids=[cid for cid in new_ids if cid not in left])


def validate_context_extension(old_plan, new_plan, old_config, new_config,
        old_config_sha, new_config_sha, old_registry, new_registry, old_registry_sha,
        new_registry_sha, old_ids, new_ids):
    core.validate_power_functional_plan(old_plan, old_registry, old_ids)
    core.validate_power_functional_plan(new_plan, new_registry, new_ids)
    ignored = {'source_plan', 'direct_measurement_context', 'power_context_id', 'functional_workload_sha256'}
    require({k:v for k,v in old_plan.items() if k not in ignored}
        == {k:v for k,v in new_plan.items() if k not in ignored},
        'F extension changed the fixed P inputs/windows/library/constraints')
    # Exact source-qualified RS105 admission successor only. The original
    # numerical P conditions and all non-admission tool/model pins stay fixed.
    predecessor_reader = 'e07023bf74c1c35d2ab1f725c35f63006905880d73bd51c25c8332e2cb3046ba'
    successor_reader = 'b6208ddacfe2186ed7556ce31da4038b6f9b5d0cd3e2c3e17f36b896e98b73ca'
    predecessor_adapter = '372a705fdbc01272828c7a5d4c334e8dbf2ffef90373db210ff8ca72857b1559'
    successor_adapter = '9c36c35f776a48b6033c748c2ddf27e7934cc3df896aa32202d0ad0a29f4e3ff'
    require(old_registry_sha == 'b7cd23d3513f6ebce92b4172ff77612e807edc9ea5f28f0851987f0926f59616'
        and new_registry_sha == '23d312813292beacb5fd76bd8bda78d5bc9064ac235cab97ecadc4e1544876ef',
        'unqualified source or target registry for admission successor')
    expected = dict(old_config)
    expected['pinned_files'] = []
    transformed = set()
    for source_row in old_config['pinned_files']:
        row = dict(source_row)
        if row.get('path') == '/P-inputs/native_case.py':
            require(row['sha256'] == predecessor_reader, 'unsupported predecessor reader')
            row['sha256'] = successor_reader
            transformed.add('reader')
        if row.get('path') == '/P-inputs/direct_power.py':
            require(row['sha256'] == predecessor_adapter, 'unsupported predecessor P adapter')
            row['sha256'] = successor_adapter
            transformed.add('adapter')
        expected['pinned_files'].append(row)
    require(transformed == {'reader', 'adapter'}, 'missing exact admission predecessor pins')
    expected['direct_netlist_runtime'] = {key:dict(value) for key,value in old_config['direct_netlist_runtime'].items()}
    require(expected['direct_netlist_runtime']['native_case_validator']['sha256'] == predecessor_reader,
        'predecessor reader runtime pin differs')
    expected['direct_netlist_runtime']['native_case_validator']['sha256'] = successor_reader
    require(expected == new_config, 'only exact qualified registry/reader/adapter admission pins may change')
    contexts = []
    for plan, config, digest in [(old_plan, old_config, old_config_sha), (new_plan, new_config, new_config_sha)]:
        context = plan['direct_measurement_context']
        core._sha256(digest, 'actual P config SHA')
        require(plan['power_context_id'] == core.canonical_sha256(context)
            and context.get('format') == 'chip-direct-netlist-power-context-v1'
            and context.get('method') == 'native-direct-submitted-netlist-own-vcd-consumed-activity-v1'
            and context.get('power_config_sha256') == digest
            and context.get('scorer_sha256') == SCORER_SHA
            and context.get('library_sha256') == config['liberty']['sha256'] == plan['library_sha256']
            and context.get('constraints_sha256') == core.canonical_sha256(config['constraints']) == plan['constraints_sha256']
            and context.get('fixed_cell_model_sha256') == config['simulation_model']['sha256']
            and context.get('sta_payload_sha256') == config['sta_payload']['sha256']
            and context.get('direct_runtime_sha256') == {k:v['sha256'] for k,v in config['direct_netlist_runtime'].items()},
            'P context does not identify its exact original config')
        contexts.append({k:v for k,v in context.items() if k != 'power_config_sha256'})
    expected_context = dict(contexts[0])
    expected_context['direct_runtime_sha256'] = dict(contexts[0]['direct_runtime_sha256'])
    require(expected_context['direct_runtime_sha256']['native_case_validator'] == predecessor_reader,
        'source context is not the qualified predecessor reader')
    expected_context['direct_runtime_sha256']['native_case_validator'] = successor_reader
    require(expected_context == contexts[1], 'successor changed numerical or other runtime comparison conditions')
    return dict(source_power_context_id=old_plan['power_context_id'],
        target_power_context_id=new_plan['power_context_id'], original_P_context_rewritten=False,
        fixed_P_case_ids=old_plan['expected_case_ids'])


def validate_reference(packet, *, target_workload_plan=None, target_registry=None,
        target_binding=None, expected_case_ids=None, target_power_config=None,
        target_power_config_sha256=None):
    require(packet.get('format') == 'chip-native-functional-expansion-reference-v1'
        and packet.get('reference_only') is True
        and packet.get('reference_family') == 'rs-native-trace-v1',
        'explicit expanded-F RS native-trace reference required')
    require(packet['implementation']['sha256'] == source_sha(__file__)
        and packet['source_composer']['sha256'] == SOURCE_COMPOSER_SHA,
        'unsupported F-expansion implementation or original native composer')
    require(packet['builder']['sha256'] == source_sha(Path(__file__).with_name('reference_builder.py')),
        'unsupported reference builder')
    require(packet['reference_id'] == core.canonical_sha256({k:v for k,v in packet.items() if k != 'reference_id'}),
        'expanded reference identity differs')
    old, new = packet['source'], packet['target']
    inheritance = validate_registry_extension(old['registry'], new['registry'], old['expected_case_ids'], new['expected_case_ids'])
    context = validate_context_extension(old['power_plan'], new['power_plan'],
        old['power_config'], new['power_config'], old['refs']['power_config']['sha256'],
        new['refs']['power_config']['sha256'], old['registry'], new['registry'],
        old['refs']['registry']['sha256'], new['refs']['registry']['sha256'],
        old['expected_case_ids'], new['expected_case_ids'])
    for key in ('hardware_graph', 'physical_netlist', 'functional_simulation', 'initial_state'):
        require(old['binding'][key]['sha256'] == new['binding'][key]['sha256'],
            'expanded F/P reference changes actual graph/INIT: ' + key)
    for key in ('fixed_cell_model_sha256', 'library_sha256', 'submitted_netlist_sha256'):
        require(old['binding'][key] == new['binding'][key], 'expanded reference model/library/submission differs')
    require(old['binding'].get('mapping_executed') is False and new['binding'].get('mapping_executed') is False,
        'expanded reference cannot remap the original measured graph')
    old_fields = binding_fields(old['binding'], old['refs']['binding'])
    new_fields = binding_fields(new['binding'], new['refs']['binding'])
    for side, fields in [(old, old_fields), (new, new_fields)]:
        report = side['registered_functional_result']
        core.validate_functional_binding(fields)
        core.functional_workload_evidence_from_report(report, side['registry'],
            side['expected_case_ids'], side['refs']['registry']['sha256'])
        require(all(report.get('ppa_' + k) == v for k,v in fields.items()
            if k != 'format' and (side is new or 'ppa_' + k in report)),
            'registered F binding differs from actual compilation')
        original = side['full_functional_result']
        require(original.get('binding_sha256') == side['refs']['binding']['sha256']
            and set(original.get('case_results', {})) == set(side['expected_case_ids']),
            'complete actual F denominator/binding required')
        indexed = {r['name']:r for r in report['cases']}
        registry_rows = {r['functional_case_id']:r for r in side['registry']['cases']}
        for cid, row in original['case_results'].items():
            require(row.get('passed') is True and indexed[cid].get('samples') == registry_rows[cid]['samples']
                and ('samples' not in row or row['samples'] == indexed[cid]['samples'])
                and all(indexed[cid].get(k) == v for k,v in row.items()), 'incomplete actual F case: ' + cid)
    raw = new['raw_functional_component']
    require(raw.get('status') == 'graded'
        and type(raw.get('F')) in (int, float) and type(raw.get('score')) in (int, float)
        and raw['F'] == raw['score'] == 1
        and raw.get('passed') == raw.get('total') == len(new['expected_case_ids'])
        and raw.get('actual_model_sha256') == new['binding']['compiled_model']['sha256']
        and raw.get('oracle_comparator_sha256') == new['registry']['oracle_comparator_sha256']
        and raw.get('candidate_hardware_resynthesized') is False,
        'expanded RS trace component lacks actual complete unchanged-model F')
    parameters = new['actual_runtime_parameters']
    require(type(parameters.get('EXPECTED_CASES')) is int
        and parameters['EXPECTED_CASES'] == len(new['expected_case_ids'])
        and parameters.get('old_EXPECTED_CASES') == len(old['expected_case_ids'])
        and parameters.get('parameters_identical_claimed') is False
        and parameters['production_wrapper']['sha256']
            == 'f7f8c4f81ecce2097d270a3ca3f79e2ddf0fb750422a8c5f1349aeeb5e1d0cf7'
        and parameters['unchanged_comparer']['sha256'] == new['registry']['oracle_comparator_sha256'],
        'RS denominator parameterization or original comparer differs from actual F')
    raw_rows = {r['name']:r for r in raw['cases']}
    witness = new['trace_sample_witness']
    require(len(raw_rows) == len(raw['cases']) == len(new['expected_case_ids'])
        and set(raw_rows) == set(new['expected_case_ids'])
        and witness.get('format') == 'chip-native-trace-sample-witness-v1'
        and witness['original_full_functional'] == new['refs']['full_functional_result']
        and witness['original_report'] == new['refs']['raw_functional_component']
        and witness['registry'] == new['refs']['registry']
        and new['full_functional_result']['source_functional_component']['sha256']
            == new['refs']['raw_functional_component']['sha256'],
        'expanded RS full/raw trace report relationship differs')
    traces = {r['id']:r for r in witness['cases']}
    require(len(traces) == len(witness['cases']) == len(raw_rows) and set(traces) == set(raw_rows),
        'expanded trace witness must cover the complete F denominator')
    registered = new['registered_functional_result']
    require(registered.get('source_full_functional_result') == new['refs']['full_functional_result']
        and registered.get('source_raw_functional_component') == new['refs']['raw_functional_component']
        and registered.get('trace_sample_witness') == new['refs']['trace_sample_witness']
        and registered.get('trace_source_composer_sha256') == SOURCE_COMPOSER_SHA,
        'expanded trace registry attachment changes its source evidence')
    new_registry = {r['functional_case_id']:r for r in new['registry']['cases']}
    for cid, row in raw_rows.items():
        counted = new['full_functional_result']['case_results'][cid]
        require(row.get('passed') is True and row.get('evaluated') is True
            and counted == dict(row, samples=new_registry[cid]['samples'])
            and traces[cid]['original_output_path'] == row['output_trace_path']
            and traces[cid]['trace']['sha256'] == row['output_trace_sha256']
            and traces[cid]['gold']['sha256'] == new_registry[cid]['oracle_gold_sha256'],
            'expanded full-F changed raw verdict, sample count or actual trace/gold identity')
    summary = core.validate_metrics(old['metrics'], old_fields, old['power_plan'], reference=True,
        functional_workload_evidence=old['registry'], expected_functional_case_ids=old['expected_case_ids'])
    require(packet['source_recomposition'] == old['metrics'], 'original native P re-composition differs')
    for passed, actual, name in [(target_workload_plan, new['power_plan'], 'plan'),
        (target_registry, new['registry'], 'registry'), (target_binding, new_fields, 'binding'),
        (expected_case_ids, new['expected_case_ids'], 'case IDs'),
        (target_power_config, new['power_config'], 'P config'),
        (target_power_config_sha256, new['refs']['power_config']['sha256'], 'P config SHA')]:
        if passed is not None:
            require(passed == actual, 'entry target differs from expanded reference ' + name)
    return dict(format='chip-native-expanded-F-reference-validation-v1', qualified=True,
        inheritance=inheritance, comparison_context=context, original_power_summary=summary,
        reference_id=packet['reference_id'], source_metrics_sha256=old['refs']['metrics']['sha256'],
        source_metrics_retagged=False, target_reference_functional_binding=new_fields)


def combine_score(functional_score, candidate_metrics=None, reference_metrics=None, policy=None,
        expected_functional_binding=None, reference_functional_binding=None, workload_plan=None,
        functional_workload_evidence=None, expected_functional_case_ids=None,
        candidate_power_config=None, candidate_power_config_sha256=None, source_artifacts=None):
    if functional_score != 1:
        return core.combine_score(functional_score, policy=policy)
    core.validate_policy(policy)
    relation = validate_reference(reference_metrics, target_workload_plan=workload_plan,
        target_registry=functional_workload_evidence, target_binding=reference_functional_binding,
        expected_case_ids=expected_functional_case_ids, target_power_config=candidate_power_config,
        target_power_config_sha256=candidate_power_config_sha256)
    candidate_summary = core.validate_metrics(candidate_metrics, expected_functional_binding, workload_plan,
        functional_workload_evidence=functional_workload_evidence,
        expected_functional_case_ids=expected_functional_case_ids)
    original = reference_metrics['source']['metrics']
    require(candidate_metrics['ad_context_id'] == original['ad_context_id'],
        'candidate/reference actual AD comparison conditions differ')
    result = core.score_numeric_product(1, candidate_metrics, original, policy)
    result.pop('evidence_scope')
    result.update(format='chip-native-expanded-F-score-v1', candidate_metrics=candidate_metrics,
        reference_metrics=reference_metrics, reference_validation=relation,
        candidate_power_summary=candidate_summary, reference_power_summary=relation['original_power_summary'],
        source_artifacts=source_artifacts)
    return result
