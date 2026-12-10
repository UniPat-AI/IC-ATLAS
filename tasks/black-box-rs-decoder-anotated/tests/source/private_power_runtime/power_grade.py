"""Capture a submitted netlist's own traces, then call the shared PPA runner."""
from pathlib import Path
import argparse
import copy
import hashlib
import importlib.util
import json
import os
import signal
import sys
import time
import traceback

sys.dont_write_bytecode = True
sys.path[:0] = ['/P-inputs']
import bounded_runtime
import functional_binding
import native_case
import observer
import projection
import power_view
import power_startup


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path, **extra):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path), **extra}


def save(path, value):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n')


def healthy(record):
    return (record['exit_code'] == 0 and record['timed_out'] is False
            and record['cleanup_errors'] == [])


def load_runner(path):
    spec = importlib.util.spec_from_file_location('qualified_official_native', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def compile_power(manager, work, intake, fbind, fcompile, *, fill='0', seed=0):
    f = json.loads(fcompile.read_text())
    if projection.vvp_precision_fs(f['model']) != 1000:
        raise RuntimeError('unexpected functional simulator precision')
    directory = work / 'compile'
    directory.mkdir(mode=0o755)
    observer_path = directory / 'observer.v'
    observer_path.write_text(observer.source('tb/u', 1000))
    observer_path.chmod(0o644)
    model = directory / 'sim.vvp'
    functional = next(item for item in f['inputs'] if item['argv_path'] == 'functional.v')
    cells = next(item for item in f['inputs'] if item['argv_path'] == 'fixed-cells.v')
    power_source = directory / 'power-functional.v'
    power_cells = directory / 'power-cells.v'
    view_receipt = directory / 'power-view.json'
    power_view.write_view(functional['path'], cells['path'], power_source, power_cells, view_receipt, fill=fill, seed=seed)
    power_source.chmod(0o644)
    power_cells.chmod(0o644)
    tb = next(item for item in f['inputs'] if item['argv_path'] == 'tb.v')
    power_tb = directory / 'power-testbench.v'
    startup_receipt = directory / 'power-testbench.json'
    power_startup.write(tb['path'], power_tb, startup_receipt)
    power_tb.chmod(0o644)
    argv = list(f['argv'])
    argv[argv.index('-o') + 1] = str(model)
    argv[argv.index(functional['argv_path'])] = str(power_source)
    argv[argv.index(tb['argv_path'])] = str(power_tb)
    argv += [str(power_cells), str(observer_path), '-s', 'chip_own_wave_observer']
    inputs = copy.deepcopy(f['inputs'])
    for item in inputs:
        if item['argv_path'] == functional['argv_path']:
            item.update(path=str(power_source), argv_path=str(power_source),
                        sha256_before=sha(power_source), sha256_after=sha(power_source))
        elif item['argv_path'] == tb['argv_path']:
            item.update(path=str(power_tb), argv_path=str(power_tb),
                        sha256_before=sha(power_tb), sha256_after=sha(power_tb))
    inputs.append(dict(ref(power_cells), argv_path=str(power_cells),
                       sha256_before=sha(power_cells), sha256_after=sha(power_cells)))
    inputs.append(dict(ref(observer_path), argv_path=str(observer_path),
                       sha256_before=sha(observer_path), sha256_after=sha(observer_path)))
    for item in inputs:
        if sha(item['path']) != item['sha256_before'] or item['sha256_before'] != item['sha256_after']:
            raise RuntimeError('functional compilation input changed')
    for item in f['tools'] + f['runtime_dependencies']:
        if sha(item['path']) != item['sha256']:
            raise RuntimeError('functional compilation tool changed')
    os.chown(directory, f['compiler_uid'], f['compiler_uid'])
    began = time.monotonic()
    execution = manager.run_process(argv, Path(f['cwd']), 300, uid=f['compiler_uid'],
                                    stem='observer-compile', log_dir=directory)
    if not healthy(execution):
        raise RuntimeError('passive observer compilation failed')
    receipt = {
        'format': f['format'], 'argv': argv, 'cwd': f['cwd'],
        'compiler_uid': f['compiler_uid'], 'exit_code': execution['exit_code'],
        'timed_out': execution['timed_out'], 'cleanup_errors': execution['cleanup_errors'],
        'seconds': time.monotonic() - began, 'tools': copy.deepcopy(f['tools']),
        'runtime_dependencies': copy.deepcopy(f['runtime_dependencies']), 'inputs': inputs,
        'model': dict(ref(model), argv_path=str(model)),
        'outputs': [dict(ref(model), argv_path=str(model))],
        'runtime_execution': ref(directory / 'observer-compile-execution.json'),
        'bounded_runtime': ref('/P-inputs/bounded_runtime.py'),
        'inputs_unchanged': all(sha(i['path']) == i['sha256_before'] for i in inputs)
            and all(sha(i['path']) == i['sha256'] for i in f['tools'] + f['runtime_dependencies']),
        'power_view': ref(view_receipt),
        'power_testbench': ref(startup_receipt),
        'passive_observer': ref(observer_path),
        'observer_renderer': ref('/P-inputs/observer.py'),
    }
    receipt_path = directory / 'compile-receipt.json'
    save(receipt_path, receipt)
    pbind = directory / 'functional-binding.json'
    power_view.bind(intake, fbind, receipt_path, pbind)
    tb = next(item for item in f['inputs'] if item['argv_path'] == 'tb.v')
    tb_ref = {'path': tb['path'], 'sha256': tb['sha256_before']}
    proof = projection.verify_compile_projection(
        ref(fcompile), ref(receipt_path), ref(observer_path), ref('/P-inputs/observer.py'),
        'tb/u', tb_ref, ref('/P-inputs/functional_binding.py'))
    save(directory / 'compile-projection.json', proof)
    return f, model, receipt_path, pbind, observer_path, tb_ref


def capture(manager, work, froot, plan_path, *, fill='0', seed=0):
    intake = froot / 'intake-result.json'
    fbind = froot / 'functional-binding.json'
    fcompile = froot / 'compile/compile-receipt.json'
    full = froot / 'full-functional.json'
    registry_path = Path('/metadata/functional-workload-evidence.json')
    registry = json.loads(registry_path.read_text())
    expected = registry['expected_case_ids']
    report = json.loads(full.read_text())
    if (report.get('F') != 1 or set(report['case_results']) != set(expected)
            or any(row.get('passed') is not True for row in report['case_results'].values())):
        raise RuntimeError('PPA requires complete actual functional success')
    f, model, receipt_path, pbind, observer_path, tb_ref = compile_power(manager, work, intake, fbind, fcompile, fill=fill, seed=seed)
    plan = json.loads(plan_path.read_text())
    (work / 'cases').mkdir(mode=0o755)
    records = []
    for selected in plan['cases']:
        name = selected['id']
        functional_id = selected['functional_case_id']
        directory = work / 'cases' / name
        directory.mkdir(mode=0o755)
        os.chown(directory, f['compiler_uid'], f['compiler_uid'])
        original = Path('/corpus/cases') / (functional_id + '.stim')
        gold = Path('/corpus/cases') / (functional_id + '.expected')
        if sha(original) != selected['stimulus_sha256'] or sha(gold) != selected['oracle_gold_sha256']:
            raise RuntimeError('fixed power input or reference gold differs')
        stimulus = directory / 'in.stim'
        stimulus_receipt = directory / 'power-stimulus.json'
        power_view.write_stimulus(original, stimulus, stimulus_receipt)
        stimulus.chmod(0o644)
        trace, wave = directory / 'own.trace', directory / 'own.vcd'
        start_fs, end_fs = native_case.window_fs(selected['window'])
        argv = ['/usr/bin/vvp', '-n', str(model), '+stim=in.stim', '+out=own.trace',
                '+CHIP_OWN_VCD=own.vcd', '+CHIP_OWN_START_FS=' + str(start_fs),
                '+CHIP_OWN_END_FS=' + str(end_fs)]
        outcome = manager.run_process(argv, directory, 600, uid=f['compiler_uid'], stem='native-replay')
        if not healthy(outcome) or b'REPLAY_DONE' not in (directory / 'native-replay.stdout').read_bytes():
            raise RuntimeError('complete native power replay failed')
        execution = {
            'format': 'chip-native-testbench-execution-v1', 'argv': argv, 'cwd': str(directory),
            'compiler_uid': f['compiler_uid'], 'exit_code': outcome['exit_code'],
            'timed_out': outcome['timed_out'], 'cleanup_errors': outcome['cleanup_errors'],
            'inputs_unchanged': sha(original) == selected['stimulus_sha256'], 'stimulus': ref(stimulus),
            'power_stimulus': ref(stimulus_receipt),
            'output': ref(trace), 'vcd': ref(wave, scope='tb/u'), 'compiled_model': ref(model),
            'compile_receipt': ref(receipt_path), 'capture_start_fs': start_fs,
            'capture_end_fs': end_fs, 'runtime_execution': ref(directory / 'native-replay-execution.json'),
        }
        execution_path = directory / 'execution.json'
        save(execution_path, execution)
        provenance = {
            'functional_case_id': functional_id, 'power_case_id': name,
            'stimulus': ref(original), 'gold': ref(gold), 'original_testbench': tb_ref,
            'comparer': ref('/F-inputs/runtime/verify.py'), 'functional_registry': ref(registry_path),
            'configuration': ref('/metadata/canonical-configuration.json'), 'power_plan': ref(plan_path),
            'functional_compile_receipt': ref(fcompile), 'power_compile_receipt': ref(receipt_path),
            'power_compiled_model': ref(model), 'observer_source': ref(observer_path),
            'observer_renderer': ref('/P-inputs/observer.py'), 'observer_projection': ref('/P-inputs/projection.py'),
            'binding_validator': ref('/P-inputs/functional_binding.py'), 'vvp': ref('/usr/bin/vvp'),
            'runner_uid': f['compiler_uid'], 'functional_binding': ref(fbind), 'power_binding': ref(pbind),
            'canonical_api': ref('/metadata/canonical_input.py'),
            'canonical_policy': ref('/metadata/canonical-policy.json'),
        }
        proof = native_case.verify_native_case(ref(execution_path), provenance)
        alignment_path = directory / 'alignment.json'
        save(alignment_path, {'functional_case_id': functional_id, 'case_result': proof['case_result'],
            'observed': proof['observed'], 'native_driver_and_known_inputs_preserved': True,
            'samples': proof['original_complete_sample_count']})
        record = {
            'format': 'chip-direct-netlist-native-tb-power-case-v1', 'power_case_id': name,
            'functional_case_id': functional_id, 'scope': 'tb/u', 'window_exact': selected['window'],
            'original_stimulus': ref(original), 'testcase_manifest_sha256': sha(plan_path),
            'replay_driver_sha256': tb_ref['sha256'], 'execution': ref(execution_path),
            'alignment': ref(alignment_path), 'power_binding': ref(pbind),
            'observer_source': ref(observer_path), 'original_testbench': tb_ref, 'input_provenance': provenance,
        }
        record_path = directory / 'case-record.json'
        save(record_path, record)
        records.append({'id': name, 'case_record': ref(record_path), 'input_provenance': provenance})
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--functional-work', default='/logs/verifier/functional')
    parser.add_argument('--work', default='/logs/verifier/power-source')
    parser.add_argument('--output', default='/logs/verifier/ppa-metrics.json')
    args = parser.parse_args()
    work, output = Path(args.work), Path(args.output)
    manager = bounded_runtime.RunManager()
    previous = {}
    exit_code = 3
    def interrupted(number, _frame):
        manager.cancel_owned()
        raise InterruptedError('power producer signal ' + str(number))
    try:
        for number in (signal.SIGTERM, signal.SIGINT):
            previous[number] = signal.signal(number, interrupted)
        if work.exists() or output.exists():
            raise RuntimeError('fresh power producer and output required')
        work.mkdir(parents=True, mode=0o755)
        froot = Path(args.functional_work)
        plan_path = Path('/opt/grader/baseline/power-plan.json')
        cases = capture(manager, work, froot, plan_path)
        registry = json.loads(Path('/metadata/functional-workload-evidence.json').read_text())
        job = {
            'format': 'chip-native-tb-netlist-production-ppa-job-v1',
            'composer': ref('/P-inputs/native_scoring.py'), 'baseline_helpers': ref('/P-inputs/event_scoring.py'),
            'scorer': ref('/P-inputs/ppa_scoring.py'), 'binding_validator': ref('/P-inputs/functional_binding.py'),
            'power_core': ref('/P-inputs/power_core.py'), 'power_adapter': ref('/P-inputs/direct_power.py'),
            'input_validator': ref('/P-inputs/native_case.py'), 'intake': ref(froot / 'intake-result.json'),
            'functional_binding': ref(froot / 'functional-binding.json'),
            'full_functional_result': ref(froot / 'full-functional.json'),
            'functional_workload_evidence': ref('/metadata/functional-workload-evidence.json'),
            'expected_functional_case_ids': registry['expected_case_ids'],
            'ad_config': ref('/map-config/direct-config.json'), 'ad_engine': ref('/direct-engine/direct_ad.py'),
            'power_config': ref('/P-inputs/power-config.json'), 'power_plan': ref(plan_path), 'power_cases': cases,
            'policy': json.loads(Path('/opt/grader/configs/policy.json').read_text()),
        }
        job_path = work / 'job.json'
        save(job_path, job)
        runner = load_runner('/P-inputs/official_native.py')
        runner.run(job_path, work / 'measurement', output, run_manager=manager)
        exit_code = 0
    except BaseException as error:
        work.mkdir(parents=True, exist_ok=True)
        path = work / 'producer-error.json'
        if not path.exists():
            save(path, {'status': 'infrastructure_error', 'reward': None,
                        'error': repr(error), 'traceback': traceback.format_exc()})
    finally:
        cleanup = manager.cancel_owned(wait=True)
        if work.is_dir() and not (work / 'producer-cleanup.json').exists():
            save(work / 'producer-cleanup.json', cleanup)
        if cleanup.get('supervisors_remaining'):
            exit_code = 3
        for number, handler in previous.items():
            signal.signal(number, handler)
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())
