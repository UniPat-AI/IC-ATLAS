"""Capture the fixed P case on the power-only x->0 INIT model of the F-graded netlist, then use shared native PPA."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import signal
import sys

HERE = Path(__file__).resolve().parent
# clx-tpl2-B-v1: the fixed power cases and windows come from the pinned source plan
PRODUCTION_SHA = '192a53358c8939868d932541e9aca68c44b5ffca5ef9767b9ac73e823efe0ae8'
INPUT_READER_SHA = '66736619e2f05242e3521ea6ee5d3e514d05f054fbe2c2126bd2a333c235bf71'
WARM_DIGESTS = {'guard_module': '9168d617799987bd9f29ed6c3bb7c4a542dd6bf8158325c08aa546b56f202931', 'target_manifest': 'ae4db62b33850f84047bf4f3cb86cf3b4f43ce401a460600f730233f9ebe7442', 'validation_registry': '2f05c13ecfaece36847ccb4757cba25fb8299aba512c19b441ac85a95e80c085'}
RUNTIME_SHA = 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd'
BUDGET_SHA = '8771e43efeab73accbe9974f0b2c4e5fa5e511eb09d9430533ef169b4e167061'
SCHEDULER_SHA = 'fa8a06978161a04a389c2817b9bd791b9fea7a5bebd7a405881045b66b5788c4'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path)}


def save(path, value):
    with Path(path).open('x') as stream:
        json.dump(value, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write('\n')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def checked(item):
    path = Path(item['path']).resolve(strict=True)
    if sha(path) != item['sha256']:
        raise RuntimeError('private production input changed: ' + str(path))
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    cfg = json.loads((HERE / 'native-cost-config.json').read_text())
    if cfg.get('format') != 'chip-whole-pin-delay25-native-cost-v1':
        raise RuntimeError('private whole-pin production configuration required')
    production_path = checked(cfg['production'])
    if sha(production_path) != PRODUCTION_SHA or sha(HERE / 'bounded_runtime.py') != RUNTIME_SHA:
        raise RuntimeError('frozen production/runtime changed')
    production = load(production_path, 'actual_shared_whole_pin_PPA')
    full_path = root / 'report.json'
    full = json.loads(full_path.read_text())
    ids = cfg['production_inputs']['expected_functional_case_ids']
    fraction = production.functional_fraction(full, ids)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if fraction < 1:
        save(args.output, dict(format='chip-ppa-metrics-v2', status='skipped',
            power_status='skipped', functional_score=fraction, power=None, area=None,
            delay=None, reason='F<1: no AD, capture or power tools invoked', mapping_executed=False))
        return 0
    runtime = load(HERE / 'bounded_runtime.py', 'whole_pin_P_owned_runtime')
    manager = runtime.RunManager()

    def interrupted(number, frame):
        manager.cancel_owned(wait=False)
        raise InterruptedError('owned PPA interrupted ' + str(number))

    for number in (signal.SIGTERM, signal.SIGINT):
        signal.signal(number, interrupted)
    directory = root / 'ppa'
    directory.mkdir(exist_ok=True)
    try:
        settings = json.loads(checked(cfg['functional_settings']).read_text())
        plan = json.loads(checked(cfg['source_power_plan']).read_text())
        planned_ids = plan.get('expected_case_ids')
        # clx-tpl2-B-v1: every fixed power case of the pinned source plan, each with its own window
        if (plan.get('format') != 'chip-ppa-power-plan-v1' or type(planned_ids) is not list or not planned_ids
                or len(set(planned_ids)) != len(planned_ids)
                or [c.get('id') for c in plan.get('cases', [])] != planned_ids):
            raise RuntimeError('fixed complete power cases are missing or duplicated')
        warm_refs = cfg['power_warm']
        for key, digest in WARM_DIGESTS.items():
            if warm_refs[key]['sha256'] != digest:
                raise RuntimeError('exact frozen real-warm P targets/guard required')
            checked(warm_refs[key])
        if cfg['production_inputs']['input_validator']['sha256'] != INPUT_READER_SHA:
            raise RuntimeError('exact installed same-model warm reader required')
        input_reader = load(checked(cfg['production_inputs']['input_validator']), 'strict_warm_input_reader')
        target_reader = input_reader.Reader()
        warm = load(checked(warm_refs['guard_module']), 'actual_real_pin_warm_guard')
        warm_bundle = warm.admit(target_reader, warm_refs['target_manifest'],
            cfg['production_inputs']['functional_workload_evidence'],
            json.loads((root/'current-gold-F-guard.json').read_text()))
        if json.loads(checked(warm_refs['validation_registry']).read_text()) != warm_bundle['portfolio']:
            raise RuntimeError('P-only168 registry does not reproduce from five actual warm targets')
        by_name = {item['id']: dict(name=item['id'],samples=item['samples'],
            oracle_defined_bits=item['oracle_defined_bits'],canonical_stimulus_sha256=item['canonical_stimulus_sha256'],
            stimulus=item['stimulus'],gold=item['gold']) for item in warm_bundle['manifest']['cases']}
        if (planned_ids != list(by_name) or type(cfg.get('max_parallel_captures')) is not int
                or cfg['max_parallel_captures'] != 32 or cfg['power_capture_timeout_sec'] != 8192):
            raise RuntimeError('fixed five workloads and bounded formal capture schedule required')
        target_reader.finish()
        functional = load(HERE / 'pin_functional.py', 'actual_same_model_power_capture')
        stimulus_rule = load(HERE / 'power_init/power_init.py', 'power_stimulus_rule')
        binding_path = root / 'hardware-sim-binding.json'
        binding = json.loads(binding_path.read_text())
        model = checked(binding['compiled_model'])
        compilation = checked(binding['compiler_receipt'])
        if (checked(binding['compiled_model']) != model.resolve(strict=True) or
                checked(binding['compiler_receipt']) != compilation.resolve(strict=True) or
                full['binding_sha256'] != sha(binding_path)):
            raise RuntimeError('P capture does not use the actual F compiled model')
        power = functional.compile_power_model(root / 'intake.json',
            HERE / 'netlist-config.json', directory / 'power-build', manager, uid=1002,
            timeout=settings['compile_timeout_sec'], functional_model=model,
            functional_receipt=compilation)
        power_model, power_compilation = power['model'], power['compile_receipt']
        def capture_one(ordinal, planned):
            case_id = planned['id']
            if case_id not in by_name or planned.get('functional_case_id') != case_id:
                raise RuntimeError('fixed complete power case is missing: ' + str(case_id))
            selected = by_name[case_id]
            window = planned['window']
            if (type(window.get('start_tick')) is not int or type(window.get('end_tick')) is not int
                    or window['start_tick'] % 1000000 or window['end_tick'] % 1000000):
                raise RuntimeError('fixed power window must be integer nanoseconds')
            capture_ns = (window['start_tick'] // 1000000, window['end_tick'] // 1000000)
            case_dir = directory / ('power-case-%d' % ordinal)
            case_dir.mkdir()
            case_dir.chmod(0o755)
            if sha(selected['stimulus']['path']) != selected['stimulus']['sha256']:
                raise RuntimeError('fixed power case stimulus changed')
            power_stimulus, stimulus_receipt = case_dir / 'power-stimulus.bits', case_dir / 'power-stimulus.json'
            stimulus_rule.write_stimulus(selected['stimulus']['path'], HERE / 'interface.json',
                HERE / 'power_init/storage-responses.json', power_stimulus, stimulus_receipt)
            power_stimulus.chmod(0o444)
            stimulus_receipt.chmod(0o444)
            power_case = dict(selected, stimulus={'path': str(power_stimulus), 'sha256': sha(power_stimulus)})
            capture = case_dir / 'whole-case-capture'
            result = functional.replay_case(power_case, power_model, power_compilation, capture,
                manager, timeout=cfg['power_capture_timeout_sec'], uid=1002, capture=capture_ns)
            if result.get('passed') is not True or result.get('evaluated') is not True:
                raise RuntimeError('power-only model P replay differs from current oracle-defined gold')
            execution_path = capture / 'native-execution.json'
            if json.loads(execution_path.read_text()) != result['actual_execution']:
                raise RuntimeError('original R7 execution file differs from the actual capture result')
            stdout = capture / 'native.stdout'
            provenance = dict(format='chip-native-full-pin-delay25-source-provenance-v1',
                qualification_mode='ordinary_complete_full_F',
                full_functional=ref(full_path), current_gold_guard=ref(root / 'current-gold-F-guard.json'),
                driver=ref(HERE / 'pin_replay.v'), interface=ref(HERE / 'interface.json'),
                original_comparer=ref(HERE / 'pin_compare.py'), fixed_cells=ref(HERE / 'fixed-cells/NangateOpenCellLibrary.v'),
                functional_registry=cfg['production_inputs']['functional_workload_evidence'],
                selected_case_id=case_id, original_stimulus=selected['stimulus'],
                power_warm_guard=warm_refs['guard_module'],
                power_warm_target_manifest=warm_refs['target_manifest'],
                power_validation_registry=warm_refs['validation_registry'],
                current_stimulus=selected['stimulus'], current_gold=selected['gold'],
                fixed_plan=cfg['source_power_plan'], functional_binding=ref(binding_path),
                profile=ref(compilation.parent / 'model-profile.json'), compile_receipt=ref(compilation),
                compiled_model=ref(model), runtime_receipt=result['actual_execution']['runtime_receipt'],
                runtime_request=ref(Path(str(stdout) + '.runtime-request.json')),
                child_limits=ref(Path(str(stdout) + '.child-limits.json')),
                runtime_stdout=ref(stdout), runtime_stderr=ref(capture / 'native.stderr'),
                actual_observed=result['observed'], waveform=result['waveform'],
                scope='pin_replay/model', capture_start_ns=capture_ns[0], capture_end_ns=capture_ns[1],
                original_complete_case_verdict=ref(capture / 'case-result.json'),
                power_model=dict(rule_module=ref(HERE / 'power_init/power_init.py'),
                    official_helper=ref(HERE / 'power_init/official_power_init.py'),
                    private_catalog=ref(HERE / 'power_init/private-catalog.json'),
                    reused_functional_compilation=power['reused_functional_compilation'],
                    external_startup=power['external_startup'],
                    compile_receipt=ref(power_compilation), compiled_model=ref(power_model),
                    profile=ref(power['profile']), power_view=ref(power['power_view']),
                    power_cells=ref(power['power_cells']),
                    power_initial_state=ref(power['power_initial_state'])),
                power_stimulus=dict(rule_module=ref(HERE / 'power_init/power_init.py'),
                    storage_responses=ref(HERE / 'power_init/storage-responses.json'),
                    stimulus=ref(power_stimulus), receipt=ref(stimulus_receipt)))
            source_request = dict(format='chip-native-case-source-request-v1',
                native_execution_ref=ref(execution_path), provenance=provenance)
            source_path = case_dir / 'native-case-source.json'
            save(source_path, source_request)
            return dict(id=case_id, case_record=ref(source_path))
        budget_path = checked(cfg['parallel_budget_engine'])
        scheduler_path = checked(cfg['capture_scheduler'])
        if sha(budget_path) != BUDGET_SHA or sha(scheduler_path) != SCHEDULER_SHA:
            raise RuntimeError('qualified resource budget and scheduling sources required')
        budget_module = load(budget_path, 'actual_parent_power_budget')
        scheduler = load(scheduler_path, 'actual_capture_scheduler')
        policy = json.loads(checked(cfg['parallel_budget_policy']).read_text())
        with budget_module.StageBudget(policy, 'capture', cfg['max_parallel_captures'],
                len(plan['cases']), directory / 'capture-capacity.json',
                lambda: manager.cancel_owned(wait=False)) as capacity:
            def bounded_capture(ordinal, item):
                with capacity.window(ordinal, item):
                    return capture_one(ordinal, item)
            power_cases = scheduler.run_windows(plan['cases'], bounded_capture,
                max_workers=capacity.workers, cancel_owned=lambda: manager.cancel_owned(wait=False),
                progress_path=directory / 'capture-window-progress.json')
        job = dict(cfg['production_inputs'], format='chip-whole-pin-delay25-production-ppa-job-v1',
            intake=ref(root / 'intake.json'), functional_binding=ref(binding_path),
            full_functional_result=ref(full_path), current_gold_guard=ref(root / 'current-gold-F-guard.json'),
            power_plan=cfg['power_plan'], power_cases=power_cases)
        job_path = directory / 'production-job.json'
        save(job_path, job)
        production.run(job_path, directory / 'native-measurement', args.output,
                       baseline=False, run_manager=manager)
        return 0
    finally:
        cleanup = manager.cancel_owned(wait=True)
        save(directory / 'capture-and-production-lifecycle.json', dict(
            format='chip-same-model-native-P-capture-lifecycle-v1',
            one_R7_manager_for_capture_and_PPA=True, F_compilation_reused=True,
            P_compilation_separate=True,
            bounded_runtime_sha256=RUNTIME_SHA, cleanup=cleanup))
        if cleanup.get('supervisors_remaining') != []:
            raise RuntimeError('owned same-model PPA process cleanup incomplete')


if __name__ == '__main__':
    raise SystemExit(main())
