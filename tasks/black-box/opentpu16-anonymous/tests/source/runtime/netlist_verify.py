"""Private complete-case fixed-library netlist validation and functional binding."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import signal
import sys
import time
import traceback

HERE = Path(__file__).resolve().parent
ROOT = Path('/logs/verifier')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    for name in ('tmp', 'home', 'cache'):
        directory = ROOT / name
        directory.mkdir(exist_ok=True)
        directory.chmod(0o1777)
    began = time.monotonic()
    runtime = load(HERE / 'bounded_runtime.py', 'functional_owned_runtime')
    manager = runtime.RunManager()
    report = None

    def interrupted(number, frame):
        manager.cancel_owned(wait=False)
        raise InterruptedError('owned functional process interrupted ' + str(number))

    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, interrupted)
    try:
        settings_path = Path('/opt/grader/functional-settings.json')
        settings = json.loads(settings_path.read_text())
        registry_path = Path('/opt/chip/functional_registry/functional-workload-evidence.json')
        registry = json.loads(registry_path.read_text())
        suite = settings['cases']
        expected = registry['expected_case_ids']
        if ([case['name'] for case in suite] != expected or len(set(expected)) != len(expected)
                or len(expected) != registry['case_count'] or len(expected) < 101):
            raise RuntimeError('fixed full-case identities differ from final registry')
        facts = {case['functional_case_id']: case for case in registry['cases']}
        for case in suite:
            fact = facts[case['name']]
            if (case['samples'] != fact['samples'] or case['oracle_defined_bits'] != fact['oracle_defined_bits']
                    or case['canonical_stimulus_sha256'] != fact['canonical_stimulus_sha256']
                    or case['gold']['sha256'] != fact['oracle_gold_sha256']
                    or case['stimulus']['sha256'] != fact['raw_stimulus_sha256']
                    or case.get('setup') != fact.get('setup')
                    or case.get('setup_rows') != fact.get('setup_rows')
                    or case.get('driven_rows') != fact.get('driven_rows')
                    or case.get('complete_driven_input_sha256') != fact.get('complete_driven_input_sha256')
                    or case.get('first_observation_time_ns') != fact.get('first_observation_time_ns')):
                raise RuntimeError('private case and independent registry differ')
        gold = load(Path('/tests/gold_production.py'), 'current_fixed_netlist_gold')
        producer = json.loads(Path('/opt/chip/functional_registry/gold-producer-binding.json').read_text())
        gold.validate_current(
            producer_path=Path('/opt/chip/functional_registry/gold-production-attachment.json'),
            gold_root=Path('/opt/grader'),
            historical_registry_path=Path('/opt/chip/functional_registry/historical-source-evidence.json'),
            expected_case_ids=expected, expected_producer_binding=producer,
            output=ROOT / 'current-gold-F-guard.json')
        snapshot = load(HERE / 'netlist_engine/safe_snapshot.py', 'qualified_safe_snapshot')
        try:
            copied = snapshot.snapshot_netlist(
                Path(os.environ.get('SUBMISSION', '/app/submission')), ROOT / 'snapshot',
                reader_uid=1000, timeout_sec=120, limits=settings['package_limits'])
        except snapshot.CandidateError as error:
            report = {'status': 'candidate_rejected', 'score': 0, 'reason': str(error),
                      'PPA_executed': False}
            return
        save(ROOT / 'snapshot-receipt.json', copied)
        # Supervise the complete frozen CLI: the DAG reader loads its own shared
        # intake module, so patching one imported module would not cover it.
        argv = [sys.executable, '-B', str(HERE / 'netlist_engine/netlist_intake.py'),
                '--config', str(HERE / 'netlist-config.json'),
                '--work', str(ROOT / 'intake'), '--result', str(ROOT / 'intake.json'),
                '--source-root', copied['source_root']]
        for member in copied['files']:
            argv += ['--file', member['path']]
        actual_intake = manager.run_process(argv, ROOT, settings['intake_timeout_sec'],
                                            uid=0, stem='intake-native')
        save(ROOT / 'intake-execution.json', actual_intake)
        if (actual_intake['timed_out'] or actual_intake['cleanup_errors'] or
                not actual_intake['owned_process_tree_reaped']):
            raise RuntimeError('trusted fixed-library intake lifecycle failed')
        accepted = json.loads((ROOT / 'intake.json').read_text())
        code = actual_intake['exit_code']
        if code == 2 and accepted.get('status') == 'candidate_rejected':
            report = {'status': 'candidate_rejected', 'score': 0,
                      'reason': accepted['error'], 'PPA_executed': False}
            return
        if code or accepted.get('status') != 'accepted':
            raise RuntimeError('trusted fixed-library intake failed')
        functional = load(HERE / 'pin_functional.py', 'whole_pin_native_functional')
        model, compilation = functional.compile_model(
            ROOT / 'intake.json', HERE / 'netlist-config.json', ROOT / 'build', manager,
            uid=1002, timeout=settings['compile_timeout_sec'])
        binder = load(HERE / 'netlist_binding/functional_binding.py', 'qualified_functional_binding')
        binding = binder.bind(ROOT / 'intake.json', compilation, ROOT / 'hardware-sim-binding.json')
        (ROOT / 'cases').mkdir()
        results = {}

        def one(case):
            work = ROOT / 'cases' / case['name']
            result = functional.replay_case(case, model, compilation, work, manager,
                                            timeout=settings['case_timeout_sec'], uid=1002)
            return result

        pool = ThreadPoolExecutor(max_workers=settings['workers'])
        try:
            pending = {pool.submit(one, case): case['name']
                       for case in sorted(suite, key=lambda c: (-c['samples'], c['name']))}
            for future in as_completed(pending):
                results[pending[future]] = future.result()
                save(ROOT / 'progress.json', {'completed': len(results),
                     'passed': sum(record['passed'] for record in results.values()),
                     'total': len(expected)})
        except BaseException:
            manager.cancel_owned(wait=False)
            pool.shutdown(wait=True, cancel_futures=True)
            raise
        else:
            pool.shutdown(wait=True)
        ordered = [results[name] for name in expected]
        passed = sum(record['passed'] for record in ordered)
        report = {'format': 'chip-direct-netlist-full-functional-v1', 'status': 'graded',
                  'total': len(expected), 'passed': passed, 'score': passed / len(expected),
                  'cases': ordered, 'binding_sha256': binding['binding_sha256'],
                  'submitted_netlist_sha256': accepted['submitted_netlist_sha256'],
                  'netlist_intake_path': str(ROOT / 'intake.json'),
                  'netlist_intake_sha256': sha(ROOT / 'intake.json'),
                  'hardware_graph_sha256': accepted['hardware_graph_sha256'],
                  'ppa_functional_workload_evidence_sha256': sha(registry_path),
                  'ppa_hardware_sim_binding_path': binding['binding_path'],
                  'hardware_sim_binding_path': binding['binding_path'],
                  'current_gold_origin': 'verified_oracle_netlist',
                  'current_gold_guard_sha256': sha(ROOT / 'current-gold-F-guard.json'),
                  'mapped_cell_count': accepted['cell_count'], 'workers': settings['workers'],
                  'synthesis_optimization_or_mapping_executed': False,
                  'PPA_executed': False, 'wall_seconds': time.monotonic() - began,
                  **binding['ppa_fields']}
        save(ROOT / 'full-functional-result.json', report)
    except BaseException as error:
        report = {'status': 'harness_error', 'score': None,
                  'error': type(error).__name__ + ': ' + str(error), 'PPA_executed': False}
        save(ROOT / 'infrastructure-error.json', {**report, 'traceback': traceback.format_exc()})
        raise
    finally:
        try:
            cleanup = manager.cancel_owned(wait=True)
            save(ROOT / 'owned-lifecycle.json', {'same_shared_manager_for_native_calls': True,
                 'bounded_runtime_sha256': sha(HERE / 'bounded_runtime.py'),
                 'cleanup': cleanup})
            if cleanup.get('supervisors_remaining') != []:
                raise RuntimeError('functional worker supervisors remain')
        except BaseException as error:
            report = {'status': 'harness_error', 'score': None,
                      'error': 'cleanup: ' + str(error), 'PPA_executed': False}
            save(ROOT / 'report.json', report)
            raise
        if report is not None:
            save(ROOT / 'report.json', report)


if __name__ == '__main__':
    main()
