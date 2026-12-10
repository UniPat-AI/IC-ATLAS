"""Capture separate measurement-only initial-state estimates using native cells.

The complete F model/stimulus remains unchanged. P uses the pinned expanded-leaf
state recipe and declared external-storage unknown estimates, then real reset
and workload warm-up. Unexplained measured X/Z keeps power unavailable.
"""
import argparse
import hashlib
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = Path('/opt/chip/netlist_config/frontend.json')


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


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


def pinned(cfg, path):
    rows = [r for r in cfg['pinned_files'] if Path(r['path']).resolve() == Path(path).resolve()]
    if len(rows) != 1:
        raise ValueError('stage module absent from the sealed power context: ' + str(path))
    return rows[0]


def run(args):
    cfg = json.loads(CONFIG.read_text())
    job_path = Path(args.job).resolve(strict=True)
    job = json.loads(job_path.read_text())
    pcfg = json.loads(checked(job['power_config']).read_text())
    official = load(pinned(pcfg, HERE / 'official_direct.py'), '_jls_power_stage_official')
    full = json.loads(checked(job['full_functional_result']).read_text())
    if official.functional_fraction(full, job['expected_functional_case_ids']) < 1:
        return official.run(job_path, args.work, args.output, baseline=getattr(args, 'baseline', False))
    capture = load(pcfg['direct_netlist_runtime']['power_capture'], '_jls_power_stage_capture')
    runtime = load(cfg['bounded_runtime'], '_jls_power_stage_runtime')
    cycle = load(cfg['cycle_runtime'], '_jls_power_stage_cycle')
    checker = load(cfg['input_validator'], '_jls_power_stage_input')
    comparer = load(cfg['comparator'], '_jls_power_stage_comparer')
    manager = runtime.RunManager()
    cycle.install_run_manager(manager, cfg['bounded_runtime'])
    try:
        registry = json.loads(checked(cfg['functional_registry']).read_text())
        facts = {r['functional_case_id']: r for r in registry['cases']}
        if sha(checked(cfg['comparator'])) != registry['oracle_comparator_sha256']:
            raise ValueError('power comparison must use the registry comparator')
        index_path = checked(cfg['case_index'])
        index = {c['name']: c for c in json.loads(index_path.read_text())['cases']}
        interface = json.loads(checked(cfg['interface']).read_text())
        transport = json.loads(checked(cfg['transport_profile']).read_text())
        cases = []
        for item in job['power_cases']:
            record = json.loads(checked(item['case_record']).read_text())
            fid = record['functional_case_id']
            case = index[fid]
            window = record['window_exact']
            start, end = (int(Decimal(window[key]) * Decimal(str(window['time_unit_s'])) * Decimal(10 ** 15))
                          for key in ('start_tick', 'end_tick'))
            cases.append({'id': item['id'], 'functional_case_id': fid, 'f_record': checked(item['case_record']),
                          'stimulus': index_path.parent / case['input'], 'gold': index_path.parent / case['expected'],
                          'capture_start_fs': start, 'capture_end_fs': end, 'samples': case['samples'],
                          'oracle_defined_bits': facts[fid]['oracle_defined_bits']})

        def compare(gold, output, case):
            verdict = comparer.compare_native_outputs(output['path'], gold, cycle.row_outputs(interface), case['samples'])
            return {'passed': verdict.get('passed') is True
                    and verdict.get('defined_reference_bits') == case['oracle_defined_bits'],
                    'oracle_defined_bits': verdict.get('defined_reference_bits'), 'samples': case['samples'],
                    'comparator_sha256': registry['oracle_comparator_sha256'], 'result': verdict}

        def align(f_alignment, run_result, comparison, case, proof_ref):
            return dict(f_alignment, observed=run_result['output'])

        def input_check(execution_ref, binding_ref, stimulus_ref):
            return checker.verify_typed_input(execution_ref, binding_ref, transport['interface'], stimulus_ref,
                                              cfg['transport_profile'], cfg['cycle_runtime'])

        root = Path(args.work).absolute().parent / 'power-capture'
        records, summary = capture.capture(root=root, config=pcfg, binding_path=checked(job['functional_binding']),
            cases=cases, cycle=cycle, input_check=input_check, compare=compare, align=align,
            compile_timeout=cfg['compile_timeout_sec'], case_timeout=cfg['case_timeout_sec'])
        by_id = dict(records)
        derived = dict(job, power_cases=[dict(item, case_record=ref(by_id[item['id']])) for item in job['power_cases']],
                       source_production_job=ref(job_path))
        derived_path = root / 'production-job-power.json'
        save(derived_path, derived)
        try:
            return official.run(derived_path, args.work, args.output, baseline=getattr(args, 'baseline', False), run_manager=manager)
        except official.PowerUnavailable as error:
            raise capture.PowerUnavailable(str(error)) from error
    finally:
        manager.cancel_owned(wait=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    parser.add_argument('--work', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    try:
        result = run(args)
    except RuntimeError as error:
        if type(error).__name__ != 'PowerUnavailable':
            raise_infrastructure(args, error)
            return 3
        metric = Path(args.output)
        metric.parent.mkdir(parents=True, exist_ok=True)
        save(metric, {'format': 'chip-ppa-metrics-v2', 'status': 'power_unavailable', 'power_status': 'unavailable',
                      'functional_score': 1.0, 'power': None, 'area': None, 'delay': None, 'reason': str(error),
                      'functional_score_kept': True, 'infrastructure_error': False, 'mapping_executed': False})
        print(json.dumps({'status': 'power_unavailable', 'reason': str(error)}))
        return 0
    except Exception as error:
        raise_infrastructure(args, error)
        return 3
    print(json.dumps({key: result.get(key) for key in ('status', 'power', 'area', 'delay')}))
    return 0


def raise_infrastructure(args, error):
    failure = dict(format='chip-direct-netlist-typed-cycle-production-ppa-error-v1', status='infrastructure_error',
                   error_type=type(error).__name__, error=str(error), reward=None)
    target = Path(args.work) / 'failure.json'
    if target.parent.is_dir() and not target.exists():
        save(target, failure)
    print(json.dumps(failure))


if __name__ == '__main__':
    raise SystemExit(main())
