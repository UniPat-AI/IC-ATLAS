"""Capture the fixed P case on the power-only x->0 INIT model of the F-graded netlist, then use shared native PPA."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import signal
import sys

HERE = Path(__file__).resolve().parent
PRODUCTION_SHA = 'f84415bc8a4ff0a639d2d6aea6e83cd0e1d2c0379f1b12a990507f274984a7ee'
RUNTIME_SHA = 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd'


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
        source_plan = json.loads(checked(cfg['source_power_plan']).read_text())
        selected_ids = source_plan['expected_case_ids']
        selected = {case['name']:case for case in settings['cases'] if case['name'] in selected_ids}
        if len(selected_ids) < 3 or len(selected_ids) != len(set(selected_ids)) or set(selected) != set(selected_ids):
            raise RuntimeError('complete fixed multi-window power cases required')
        functional = load(HERE / 'pin_functional.py', 'actual_same_model_power_capture')
        model = root / 'build/model.vvp'
        compilation = root / 'build/compile-receipt.json'
        binding_path = root / 'hardware-sim-binding.json'
        binding = json.loads(binding_path.read_text())
        if (checked(binding['compiled_model']) != model.resolve(strict=True) or
                checked(binding['compiler_receipt']) != compilation.resolve(strict=True) or
                full['binding_sha256'] != sha(binding_path)):
            raise RuntimeError('P capture does not use the actual F compiled model')
        power = functional.compile_power_model(root / 'intake.json',
            HERE / 'netlist-config.json', directory / 'power-build', manager, uid=1002,
            timeout=settings['compile_timeout_sec'], functional_model=model,
            functional_receipt=compilation)
        power_model, power_compilation = power['model'], power['compile_receipt']
        captures = []
        from decimal import Decimal
        for planned in source_plan['cases']:
            case_id = planned['id']
            window = planned['window']
            ns = [Decimal(value)*Decimal(str(window['time_unit_s']))*Decimal(1000000000) for value in (window['start_tick'],window['end_tick'])]
            if any(value != value.to_integral_value() for value in ns):
                raise RuntimeError('whole-row capture requires exact integer ns')
            start_ns,end_ns = map(int,ns)
            capture = directory / ('capture-' + case_id)
            result = functional.replay_case(selected[case_id], power_model, power_compilation, capture,
                manager, timeout=settings['case_timeout_sec'], uid=1002, capture=(start_ns, end_ns))
            if result.get('passed') is not True or result.get('evaluated') is not True:
                raise RuntimeError('power-only model P replay differs from current oracle-defined gold')
            execution_path = capture / 'native-execution.json'
            if json.loads(execution_path.read_text()) != result['actual_execution']:
                raise RuntimeError('original R7 execution file differs from the actual capture result')
            stdout = capture / 'native.stdout'
            provenance = dict(format='chip-tiny-native-full-pin-delay25-source-provenance-v1',
                qualification_mode='ordinary_complete_full_F',
                full_functional=ref(full_path), current_gold_guard=ref(root / 'current-gold-F-guard.json'),
                driver=ref(HERE / 'pin_replay.v'), interface=ref(HERE / 'interface.json'),
                original_comparer=ref(HERE / 'pin_compare.py'), fixed_cells=ref(HERE / 'fixed-cells/cells.v'),
                functional_registry=cfg['production_inputs']['functional_workload_evidence'],
                selected_case_id=case_id, original_stimulus=selected[case_id]['stimulus'],
                current_stimulus=selected[case_id]['stimulus'], current_gold=selected[case_id]['gold'],
                fixed_plan=cfg['source_power_plan'], functional_binding=ref(binding_path),
                profile=ref(root / 'build/model-profile.json'), compile_receipt=ref(compilation),
                compiled_model=ref(model), runtime_receipt=result['actual_execution']['runtime_receipt'],
                runtime_request=ref(Path(str(stdout) + '.runtime-request.json')),
                child_limits=ref(Path(str(stdout) + '.child-limits.json')),
                runtime_stdout=ref(stdout), runtime_stderr=ref(capture / 'native.stderr'),
                actual_observed=result['observed'], waveform=result['waveform'],
                scope='pin_replay/model', capture_start_ns=start_ns, capture_end_ns=end_ns,
                original_complete_case_verdict=ref(capture / 'case-result.json'),
                power_model=dict(rule_module=ref(HERE / 'power_init/power_init.py'),
                    reused_functional_compilation=power['reused_functional_compilation'],
                    compile_receipt=ref(power_compilation), compiled_model=ref(power_model),
                    profile=ref(power['profile']), power_view=ref(power['power_view']),
                    power_cells=ref(power['power_cells']), private_catalog=ref(HERE/'fixed-cells/model-contract.json'),
                    power_initial_state=ref(power['power_initial_state'])))
            source_request = dict(format='chip-native-case-source-request-v1',
                native_execution_ref=ref(execution_path), provenance=provenance)
            source_path = directory / ('native-case-source-' + case_id + '.json')
            save(source_path, source_request)
            captures.append(dict(id=case_id,case_record=ref(source_path)))
        job = dict(cfg['production_inputs'], format='chip-whole-pin-delay25-production-ppa-job-v1',
            intake=ref(root / 'intake.json'), functional_binding=ref(binding_path),
            full_functional_result=ref(full_path), current_gold_guard=provenance['current_gold_guard'],
            power_plan=cfg['power_plan'], power_cases=captures)
        job_path = directory / 'production-job.json'
        save(job_path, job)
        production.run(job_path, directory / 'native-measurement', args.output,
                       baseline=False, run_manager=manager)
        return 0
    finally:
        cleanup = manager.cancel_owned(wait=True)
        save(directory / 'capture-and-production-lifecycle.json', dict(
            format='chip-same-model-native-P-capture-lifecycle-v1',
            one_R7_manager_for_capture_and_PPA=True, compilation_reused=False,
            bounded_runtime_sha256=RUNTIME_SHA, cleanup=cleanup))
        if cleanup.get('supervisors_remaining') != []:
            raise RuntimeError('owned same-model PPA process cleanup incomplete')


if __name__ == '__main__':
    raise SystemExit(main())
