"""Private same-submission intake, actual fixed-model compilation and full boundary F.

No synthesis/mapping, reference RTL, RAM model or PPA algorithm is used here.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import time

from case_comparison import compare_event_samples
from trace_codec import original_events, output_fields


def sha(path):
    with Path(path).open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n')


def checked(ref):
    path = Path(ref['path']).resolve(strict=True)
    if sha(path) != ref['sha256']:
        raise RuntimeError('trusted verifier dependency changed: ' + str(path))
    return path


def load(ref, name):
    path = checked(ref)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def grade(package, config_path, work):
    started = time.monotonic()
    cfg = json.loads(Path(config_path).read_text())
    work = Path(work)
    work.mkdir(parents=True, exist_ok=False)
    report_path = work / 'result.json'
    result = {'format': 'chip-direct-netlist-full-functional-v1', 'status': 'infrastructure_error',
              'score': None, 'functional_score': None, 'mapping_executed': False,
              'case_results': {}, 'cases': [], 'P': None, 'A': None, 'D': None}
    manager, executor = None, None
    try:
        if cfg['format'] != 'chip-external-boundary-netlist-verifier-v1':
            raise RuntimeError('unsupported trusted verifier profile')
        corpus_path = checked(cfg['corpus'])
        corpus = json.loads(corpus_path.read_text())
        registry_path = checked(cfg['registry'])
        registry = json.loads(registry_path.read_text())
        case_ids = registry['expected_case_ids']
        cases = corpus['cases']
        if (len(case_ids) != len(set(case_ids)) or len(cases) != len(case_ids)
                or {c['name'] for c in cases} != set(case_ids)):
            raise RuntimeError('trusted complete corpus/registry case IDs differ')
        registry_cases = {row['functional_case_id']: row for row in registry['cases']}
        interface = json.loads(checked(cfg['interface']).read_text())
        canonical = load(cfg['canonical_runtime'], 'new_boundary_canonical')
        configuration = json.loads(checked(cfg['canonical_configuration']).read_text())
        snapshot = load(cfg['snapshot'], 'new_boundary_snapshot')
        runtime = load(cfg['runtime_manager'], 'new_boundary_shared_runtime')
        manager = runtime.RunManager()
        def cancel(number, frame):
            manager.cancel_owned(wait=False)
            raise RuntimeError('owned complete functional phase received signal ' + str(number))
        signal.signal(signal.SIGTERM, cancel)
        signal.signal(signal.SIGINT, cancel)
        try:
            frozen = snapshot.snapshot_netlist(package, work / 'submission', reader_uid=1000,
                                              timeout_sec=cfg['snapshot_timeout_sec'],
                                              limits={'max_bytes': None})
        except snapshot.CandidateError as error:
            result.update(status='candidate_failure', score=0.0, functional_score=0.0,
                          candidate_error=str(error), cases=None, rejection_phase='package')
            return 0, result
        intake = load(cfg['intake'], 'new_boundary_intake')
        intake_config = checked(cfg['intake_config'])
        intake_path = work / 'intake-result.json'
        code = intake.intake(intake_config, [row['path'] for row in frozen['files']],
                             work / 'intake', intake_path, source_root=frozen['source_root'])
        accepted = json.loads(intake_path.read_text())
        if code == 2:
            result.update(status='candidate_failure', score=0.0, functional_score=0.0,
                          candidate_error=accepted.get('error'), cases=None, rejection_phase='structural_intake',
                          intake_receipt={'path': str(intake_path), 'sha256': sha(intake_path)})
            return 0, result
        if code != 0 or accepted.get('status') != 'accepted':
            raise RuntimeError('trusted structural intake did not complete: ' + repr(accepted.get('error')))
        # Only the trusted emitted view is compiled. Root retains write control;
        # the compiler UID receives directory traversal/read access.
        (work / 'intake').chmod(0o755)
        driver = load(cfg['event_driver'], 'new_boundary_static_event_driver')
        driver.install_run_manager(manager)
        profile = driver.compile_model(
            accepted['artifacts']['functional.v']['path'], checked(cfg['cell_model']), interface,
            work / 'compile', compiler=checked(cfg['compiler']), vvp=checked(cfg['vvp']),
            plugin=cfg['plugin'], cycle_runtime=cfg['cycle_support'],
            timeout=cfg['compile_timeout_sec'], uid=1002, output_fields=output_fields())
        binding_api = load(cfg['functional_binding'], 'new_boundary_functional_binding')
        binding = binding_api.bind(intake_path, profile['compile_receipt']['path'], work / 'binding.json')
        result.update(binding['ppa_fields'])
        result.update(binding_path=str(work / 'binding.json'), binding_sha256=binding['binding_sha256'],
                      functional_binding=binding['functional_binding'],
                      intake_result_path=str(intake_path), intake_result_sha256=sha(intake_path),
                      compiled_model_sha256=profile['model']['sha256'],
                      event_profile=profile, corpus_sha256=sha(corpus_path),
                      functional_registry_sha256=sha(registry_path))
        dump(work / 'functional-binding-result.json', binding)
        deadline = started + cfg['functional_timeout_sec']
        corpus_root = corpus_path.parent
        case_root = work / 'cases'
        case_root.mkdir()
        capture_ids = cfg['power_capture_case_ids']
        if (len(capture_ids) != len(set(capture_ids)) or not set(capture_ids) <= set(case_ids)):
            raise RuntimeError('fixed private power capture case IDs differ from the complete registry')
        result['ppa_functional_workload_evidence_sha256'] = sha(registry_path)
        result['fixed_power_capture_case_ids'] = capture_ids
        def one(case):
            stimulus = corpus_root / case['input']
            gold = corpus_root / case['expected']
            raw = stimulus.read_bytes()
            if hashlib.sha256(raw).hexdigest() != case['input_sha256']:
                raise RuntimeError('trusted original input bytes changed')
            canonical_sha = canonical.canonical_full_input(stimulus, configuration=configuration,
                                                           input_format='functional_trace')
            trusted = registry_cases[case['name']]
            if (canonical_sha != trusted['canonical_stimulus_sha256']
                    or case['expected_sha256'] != trusted['oracle_gold_sha256']):
                raise RuntimeError('actual source input/gold differs from independent new registry')
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError('complete functional phase exhausted its deadline')
            directory = case_root / case['name']
            execution = driver.run_case(profile, original_events(raw), directory,
                                        timeout=min(cfg['case_timeout_sec'], remaining), uid=1002,
                                        capture_start_fs=0 if case['name'] in capture_ids else None,
                                        finish_time_fs=case['cycles'] * 10_000_000 + 1)
            observed = checked(execution['output'])
            samples, verdict = compare_event_samples(observed, gold, case)
            rendered = directory / 'original-format.samples'
            rendered.write_bytes(samples)
            verdict.update(passed=verdict['pass'], canonical_stimulus_sha256=canonical_sha,
                           raw_stimulus_sha256=case['input_sha256'],
                           actual_execution={'path': str(directory / 'case-execution.json'),
                                             'sha256': sha(directory / 'case-execution.json')},
                           original_format_samples={'path': str(rendered), 'sha256': sha(rendered)})
            dump(directory / 'comparison.json', verdict)
            return verdict
        executor = ThreadPoolExecutor(max_workers=cfg['case_parallelism'])
        futures = [executor.submit(one, case) for case in sorted(cases, key=lambda row: -row['cycles'])]
        for future in as_completed(futures):
            verdict = future.result()
            result['case_results'][verdict['name']] = verdict
            count = len(result['case_results'])
            if count % 8 == 0 or count == len(case_ids):
                print(json.dumps({'completed': count, 'total': len(case_ids),
                                  'passed': sum(row['passed'] for row in result['case_results'].values()),
                                  'elapsed_seconds': time.monotonic() - started}), flush=True)
        executor.shutdown(wait=True)
        executor = None
        if set(result['case_results']) != set(case_ids):
            raise RuntimeError('complete functional case set missing')
        result['cases'] = [result['case_results'][name] for name in case_ids]
        passed = sum(row['passed'] for row in result['cases'])
        result.update(status='graded', score=passed / len(case_ids), functional_score=passed / len(case_ids),
                      passed_cases=passed, total_cases=len(case_ids),
                      reference_defined_output_bits_only=True, output_bits_per_sample=262,
                      reward=None, reward_status='separate_mandatory_same_graph_PAD_required')
        return 0, result
    except BaseException as error:
        result.update(status='infrastructure_error', score=None, functional_score=None,
                      error_type=type(error).__name__, error=repr(error))
        return 2, result
    finally:
        if manager is not None:
            manager.cancel_owned(wait=True)
        if executor is not None:
            executor.shutdown(wait=True, cancel_futures=True)
        result['elapsed_seconds'] = time.monotonic() - started
        result['verifier_source_sha256'] = sha(__file__)
        dump(report_path, result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--submission', default='/app/submission')
    parser.add_argument('--config', default='/opt/circuit_private/verifier.json')
    parser.add_argument('--work', default='/logs/verifier/full-primary')
    args = parser.parse_args()
    code, report = grade(args.submission, args.config, args.work)
    print(json.dumps({'status': report['status'], 'functional_score': report['functional_score'],
                      'report': str(Path(args.work) / 'result.json')}), flush=True)
    raise SystemExit(code)
