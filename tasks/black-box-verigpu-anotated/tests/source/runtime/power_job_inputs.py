"""Construct private PPA input records from the completed functional phase.

This is metadata wiring plus the separate native P-only initial-state estimate:
when the rule changes the accepted view, the power view is compiled separately with
the unchanged event driver and the fixed power cases are replayed on it (F evidence is
never modified). The common producer owns graph checks, original event validation,
numerical measurement, aggregation and final scoring.
"""
import importlib.util
import json
from pathlib import Path

from netlist_verify import checked, dump, sha


def ref(path):
    path = Path(path).resolve(strict=True)
    return dict(path=str(path), sha256=sha(path))


def _module(item, name):
    spec = importlib.util.spec_from_file_location(name, checked(item))
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def _power_capture(cfg, full, root, profile, plan, work, run_manager, *, fill='0', seed=0):
    """Return (power binding ref, power profile path, executions by case, power capture record)."""
    capture = cfg['power_capture']
    pc = _module(capture['module'], '_power_only_init_capture')
    verifier = json.loads(checked(capture['verifier_config']).read_text())
    cells = checked(verifier['cell_model'])
    intake_path = root / 'intake-result.json'
    built = pc.build_view(capture['rule_module'], intake_path, cells, work / 'power-view', fill=fill, seed=seed)
    record = dict(rule_module=capture['rule_module'], initialization_fill=fill, initialization_seed=seed if fill == 'random' else None, power_view=built['view'],
                  power_cells=built['power_cells'], power_initial_state=built['state'], noop=built['noop'])
    if built['noop']:
        # Byte-identical power view: reuse the F compilation and its own captures.
        return ref(root / 'binding.json'), root / 'compile/model-profile.json', None, record
    if run_manager is None:
        raise ValueError('power-only capture requires the shared stage RunManager')
    driver = _module(verifier['event_driver'], '_power_only_event_driver')
    driver.install_run_manager(run_manager)
    binder = _module(verifier['functional_binding'], '_power_only_binding_checker')
    interface = json.loads(checked(verifier['interface']).read_text())
    if profile['interface'] != interface:
        raise ValueError('F model interface differs from the fixed verifier interface')
    power_profile = pc.compile_model(driver,
        built['view']['path'], cells, built['power_cells']['path'], interface, work / 'power-compile',
        compiler=checked(verifier['compiler']), vvp=checked(verifier['vvp']),
        plugin=verifier['plugin'], cycle_runtime=verifier['cycle_support'],
        timeout=verifier['compile_timeout_sec'], uid=1002, output_fields=profile['output_fields'])
    profile_path = work / 'power-compile/model-profile.json'
    binding_ref, _ = pc.write_binding(
        intake_path=intake_path, functional_binding_path=root / 'binding.json',
        rule_ref=capture['rule_module'], cell_model=cells, view=built['view'], power_cells=built['power_cells'], state=built['state'],
        compile_receipt_path=power_profile['compile_receipt']['path'], profile_path=profile_path,
        binder=binder, output=work / 'power-binding.json', fill=fill, seed=seed)
    from case_comparison import compare_event_samples
    from trace_codec import original_events
    corpus_path = checked(verifier['corpus'])
    corpus = {row['name']: row for row in json.loads(corpus_path.read_text())['cases']}
    executions = {}
    (work / 'power-cases').mkdir()
    for selection in plan['cases']:
        name = selection['functional_case_id']
        case = corpus[name]
        stimulus, gold = corpus_path.parent / case['input'], corpus_path.parent / case['expected']
        raw = stimulus.read_bytes()
        if sha(stimulus) != case['input_sha256'] or sha(gold) != case['expected_sha256']:
            raise ValueError('trusted original power-case input/gold changed')
        directory = work / 'power-cases' / name
        execution = driver.run_case(power_profile, original_events(raw), directory,
                                    timeout=verifier['case_timeout_sec'], uid=1002, capture_start_fs=0,
                                    finish_time_fs=case['cycles'] * 10_000_000 + 1)
        samples, verdict = compare_event_samples(checked(execution['output']), gold, case)
        if verdict['pass'] is not True:
            raise pc.PowerUnavailable('power-only view replay differs from oracle-defined gold: ' + name)
        rendered = directory / 'original-format.samples'
        rendered.write_bytes(samples)
        f_verdict = full['case_results'][name]
        verdict.update(passed=True, canonical_stimulus_sha256=f_verdict['canonical_stimulus_sha256'],
                       raw_stimulus_sha256=case['input_sha256'],
                       actual_execution=ref(directory / 'case-execution.json'),
                       original_format_samples=ref(rendered))
        dump(directory / 'comparison.json', verdict)
        executions[name] = (directory / 'case-execution.json', verdict)
    record.update(power_binding=binding_ref, power_model_profile=ref(profile_path))
    return binding_ref, profile_path, executions, record


def build(config_path, full_result_path, work, *, run_manager=None, initialization_fill='0', initialization_seed=0):
    config_path, full_result_path, work = map(Path, (config_path, full_result_path, work))
    cfg = json.loads(config_path.read_text())
    full = json.loads(full_result_path.read_text())
    registry = json.loads(checked(cfg['functional_workload_evidence']).read_text())
    expected = registry['expected_case_ids']
    if (full.get('format') != 'chip-direct-netlist-full-functional-v1'
            or full.get('ppa_functional_workload_evidence_sha256') != cfg['functional_workload_evidence']['sha256']
            or set(full.get('case_results', {})) != set(expected)
            or any(row.get('passed') is not True for row in full['case_results'].values())):
        raise ValueError('complete passing same-submission functional result required')
    root = full_result_path.parent
    binding_path = root / 'binding.json'
    if sha(binding_path) != full['binding_sha256']:
        raise ValueError('functional compiled binding changed')
    profile_path = root / 'compile/model-profile.json'
    profile = json.loads(profile_path.read_text())
    if profile != full['event_profile']:
        raise ValueError('actual complete functional model profile differs')
    plan_path = checked(cfg['power_plan'])
    plan = json.loads(plan_path.read_text())
    if set(full.get('fixed_power_capture_case_ids', [])) != set(plan['expected_case_ids']):
        raise ValueError('complete F did not capture exactly the fixed power cases')
    work.mkdir(parents=True, exist_ok=False)
    power_binding, power_profile_path, power_executions, power_record = _power_capture(
        cfg, full, root, profile, plan, work, run_manager, fill=initialization_fill, seed=initialization_seed)
    power_profile = json.loads(Path(power_profile_path).read_text())
    rows = []
    for selection in plan['cases']:
        name = selection['functional_case_id']
        if power_executions is None:
            directory = root / 'cases' / name
            execution_path = directory / 'case-execution.json'
            verdict = full['case_results'][name]
            if checked(verdict['actual_execution']) != execution_path.resolve(strict=True):
                raise ValueError('full F evaluated another case execution')
        else:
            execution_path, verdict = power_executions[name]
        execution = json.loads(execution_path.read_text())
        if (checked(execution['compiled_model']) != checked(power_profile['model'])
                or checked(execution['compile_receipt']) != checked(power_profile['compile_receipt'])
                or 'vcd' not in execution):
            raise ValueError('fixed case lacks its own power-model waveform')
        checked(execution['vcd'])
        observed = checked(execution['output'])
        provenance = json.loads(checked(cfg['case_provenance'][selection['id']]).read_text())
        # Preserve source/gold refs and associate only the model that produced the waveform.
        provenance['model_profile'] = ref(power_profile_path)
        provenance_path = work / (selection['id'] + '.provenance.json')
        dump(provenance_path, provenance)
        # These are the existing F verdict and actual execution refs. The
        # shared comparison adapter independently verifies them before it
        # derives any cycle-exact transport metadata.
        capture = dict(verdict, execution=ref(execution_path),
                       vcd=execution['vcd'],
                       original_format_samples=verdict['original_format_samples'],
                       provenance=ref(provenance_path))
        capture_path = work / (selection['id'] + '.capture-comparison.json')
        dump(capture_path, capture)
        alignment = dict(format='chip-original-full-event-comparison-alignment-v1',
                         functional_case_id=name, observed=ref(observed),
                         case_result=full['case_results'][name],
                         original_function_executed_unmodified=True, samples=verdict['samples'],
                         capture_comparison=ref(capture_path))
        alignment_path = work / (selection['id'] + '.alignment.json')
        dump(alignment_path, alignment)
        case = dict(format='chip-direct-netlist-event-power-case-v1',
                    functional_case_id=name, power_case_id=selection['id'],
                    execution=ref(execution_path), alignment=ref(alignment_path),
                    original_stimulus=provenance['original_stimulus'], input_provenance=provenance,
                    scope=execution['vcd']['scope'], window_exact=selection['window'],
                    replay_driver_sha256=provenance['event_runtime']['sha256'],
                    testcase_manifest_sha256=sha(plan_path))
        case_path = work / (selection['id'] + '.case.json')
        dump(case_path, case)
        rows.append(dict(id=selection['id'], case_record=ref(case_path), input_provenance=provenance))
    job = dict(cfg['job_template'])
    job.update(format='chip-direct-netlist-event-production-ppa-job-v1',
               intake=ref(root / 'intake-result.json'), functional_binding=ref(binding_path),
               full_functional_result=ref(full_result_path),
               functional_workload_evidence=cfg['functional_workload_evidence'],
               expected_functional_case_ids=expected, power_plan=ref(plan_path), power_cases=rows,
               power_binding=power_binding, power_capture=power_record)
    path = work / 'job.json'
    dump(path, job)
    return ref(path)
