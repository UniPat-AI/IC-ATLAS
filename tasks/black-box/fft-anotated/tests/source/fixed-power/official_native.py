"""Private production PPA stage for an already F-graded submitted netlist.

The trusted F grader writes the job after writing its immutable full result.
This stage never reads an agent-provided measurement, synthesizes a circuit,
compiles a simulator, or replays a case. Fixed power cases must already retain
their own waveforms from a distinct observer-only compilation. Numeric work is direct AD and the
qualified native power core; the unchanged product-v5 composer validates it.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from contextlib import contextmanager
import signal
import threading

COMPOSER_SHA = '28c17e9eb86122a05bc304a52e15c9cd421add61da42dfc1b669663898acbc97'
RUNTIME_SHA = 'a8b2ffc134d04db97428f42933adb7795054e7ff0b61ab1a1823905ba20fd34f'
PLAN_SHA = '37f9681e068104fb158cd5a68f3d694fd87bb5f906b9c5fb43e43d621d9890d5'
POWER_SHA = 'e3e5724cca5657cadd9f5d87157936dac20cefd7cdf191cb849f96af617467ee'
SCORER_SHA = '97af5589b5eb6dc994219ef02a73158e2cead4d9c3a2a2f716d9fc2246e04f0d'


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def ref(path):
    return {'path': str(Path(path).resolve(strict=True)), 'sha256': sha(path)}


def dump(path, value):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + '\n')


def load_composer(item):
    path = Path(item['path']).resolve(strict=True)
    if COMPOSER_SHA is None or item['sha256'] != COMPOSER_SHA or sha(path) != COMPOSER_SHA:
        raise ValueError('qualified native-TB composer required')
    spec = importlib.util.spec_from_file_location('_production_direct_composer', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def functional_fraction(full, expected):
    if (not isinstance(expected, list) or not expected or len(expected) != len(set(expected))
            or full.get('format') != 'chip-direct-netlist-full-functional-v1'
            or set(full.get('case_results', {})) != set(expected)):
        raise ValueError('actual F result must contain the complete independent fixed denominator')
    values = [full['case_results'][cid].get('passed') for cid in expected]
    if any(type(value) is not bool for value in values):
        raise ValueError('functional verdict is not an evaluated boolean')
    return sum(values) / len(values)


def _run(job_path, work, output, *, baseline=False, manager_holder, run_manager=None):
    job_path, work, output = Path(job_path).resolve(strict=True), Path(work).absolute(), Path(output).absolute()
    if output.exists() or work.exists():
        raise ValueError('fresh private PPA work and output paths required')
    job_hash = sha(job_path)
    job = json.loads(job_path.read_text())
    if job.get('format') != 'chip-native-tb-netlist-production-ppa-job-v1':
        raise ValueError('trusted production PPA job required')
    composer = load_composer(job['composer'])
    reader = composer.Reader()
    reader.path(ref(job_path))
    full = reader.doc(job['full_functional_result'])
    fraction = functional_fraction(full, job['expected_functional_case_ids'])
    work.mkdir(parents=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    if fraction < 1:
        result = dict(format='chip-ppa-metrics-v2', status='skipped', power_status='skipped',
            functional_score=fraction, power=None, area=None, delay=None,
            reason='F<1: no AD or power measurement executed', mapping_executed=False)
        reader.unchanged()
        dump(output, result)
        return result

    score = reader.module(job['scorer'], '_production_product_v5', SCORER_SHA)
    binding = reader.doc(job['functional_binding'])
    if full.get('binding_sha256') != job['functional_binding']['sha256']:
        raise ValueError('F result belongs to another compiled netlist')
    intake_path = reader.path(job['intake'])
    reader.path(binding['compiler_receipt'])
    ad_config = reader.path(job['ad_config'])
    power_config = reader.path(job['power_config'])
    timing = reader.module(job['ad_engine'], '_production_direct_ad')
    if POWER_SHA is None:
        raise ValueError('native power adapter has not been frozen')
    power = reader.module(job['power_adapter'], '_production_native_power', POWER_SHA)
    cfg = reader.doc(job['power_config'])
    runtime_ref = cfg['direct_netlist_runtime']['bounded_runtime']
    if run_manager is None:
        runtime = reader.module(runtime_ref, '_native_job_bounded_runtime', RUNTIME_SHA)
        manager = runtime.RunManager()
    else:
        reader.path(runtime_ref)
        if runtime_ref['sha256'] != RUNTIME_SHA:
            raise ValueError('qualified shared bounded runtime required')
        manager = run_manager
        validate_run_manager(manager, expected_path=reader.path(runtime_ref))
    if not manager_holder:
        manager_holder.append(manager)
    elif manager_holder != [manager]:
        raise ValueError('one shared manager is required for the whole grade')
    if baseline:
        sealer = reader.module(job['plan_sealer'], '_production_plan_sealer', PLAN_SHA)
        sealed = sealer.seal_direct_plan(reader.path(job['source_power_plan']), power_config,
                work / 'power-plan.sealed.json', scorer_path=reader.path(job['scorer']))
        plan_ref = {'path': sealed['path'], 'sha256': sealed['sha256']}
    else:
        plan_ref = job['power_plan']
    plan = reader.doc(plan_ref)
    planned, _ = score.validate_power_plan(plan)
    registry = reader.doc(job['functional_workload_evidence'])
    registered = reader.doc(job.get('registered_functional_result', job['full_functional_result']))
    score.functional_workload_evidence_from_report(registered, registry,
        job['expected_functional_case_ids'], job['functional_workload_evidence']['sha256'])
    score.validate_power_functional_plan(plan, registry, job['expected_functional_case_ids'])
    cases = job['power_cases']
    if (len(cases) != len(planned) or len({row['id'] for row in cases}) != len(cases)
            or {row['id'] for row in cases} != set(planned)):
        raise ValueError('production job omits or duplicates a fixed power case')

    ad_path = work / 'ad-metrics.json'
    with attach_ad_manager(timing, manager):
        code = timing.measure_direct(ad_config, intake_path, work / 'direct-ad', ad_path)
    if code != 0 or json.loads(ad_path.read_text()).get('status') != 'measured':
        raise RuntimeError('direct AD unavailable; retain its original receipt, no zero/fallback')
    measurements = []
    for ordinal, item in enumerate(cases):
        directory = work / ('power-' + str(ordinal))
        directory.mkdir()
        original = reader.doc(item['case_record'])
        if (original.get('format') != 'chip-direct-netlist-native-tb-power-case-v1'
                or original.get('input_provenance') != item['input_provenance']
                or original.get('power_case_id') != item['id']
                or original.get('functional_case_id') != planned[item['id']]['functional_case_id']
                or original.get('window_exact') != planned[item['id']]['window']):
            raise ValueError('F waveform descriptor differs from the fixed complete power case')
        # The F producer may use the original plan while a baseline seals its
        # final context. Only this measurement-plan association is added here;
        # original execution, comparator, inputs and waveform refs stay intact.
        actual_case = dict(original, testcase_manifest_sha256=plan_ref['sha256'],
                           source_native_case_descriptor=item['case_record'])
        case_path = directory / 'case.json'
        dump(case_path, actual_case)
        metric_path = directory / 'native-power.json'
        measured = power.measure_case(power_config, intake_path,
            reader.path(job['functional_binding']), case_path,
            reader.path(job['full_functional_result']), job['expected_functional_case_ids'],
            directory / 'analysis', metric_path, power_plan_path=reader.path(plan_ref), run_manager=manager)
        if measured.get('status') != 'ok':
            raise RuntimeError('native power unavailable for ' + item['id'] + '; no partial aggregate')
        native_root = directory / 'analysis/native'
        artifacts = measured['activity_consumption']['artifacts']
        measurements.append(dict(id=item['id'], case_record=ref(case_path),
            native_metrics=ref(metric_path), native_manifest=ref(directory / 'analysis/manifest.json'),
            sta_header=ref(directory / 'analysis/header/header.tcl'),
            activity_artifacts={key: ref(native_root / value['path']) for key, value in artifacts.items()},
            input_provenance=item['input_provenance']))

    keys = ('baseline_helpers', 'power_adapter', 'scorer', 'binding_validator', 'power_core', 'input_validator', 'intake',
            'functional_binding', 'full_functional_result', 'functional_workload_evidence',
            'expected_functional_case_ids', 'ad_config', 'ad_engine', 'power_config')
    manifest = {key: job[key] for key in keys}
    if 'registered_functional_result' in job:
        manifest['registered_functional_result'] = job['registered_functional_result']
    manifest.update(format='chip-native-tb-netlist-scoring-inputs-v1', power_plan=plan_ref,
                    ad_metrics=ref(ad_path), power_cases=measurements)
    manifest_path = work / 'composition.json'
    dump(manifest_path, manifest)
    result = composer.compose(manifest_path, output, reference=baseline)
    if baseline:
        fields = {'format': 'chip-ppa-functional-binding-v2'}
        fields.update({key: result[key] for key in score.FUNCTIONAL_HASH_FIELDS + ('hardware_graph_format',)})
        dump(work / 'reference-functional-binding.json', fields)
        normalized = score.combine_score(1, result, result, policy=job.get('policy'),
            expected_functional_binding=fields, reference_functional_binding=fields,
            workload_plan=plan, functional_workload_evidence=registry,
            expected_functional_case_ids=job['expected_functional_case_ids'])
        if normalized['reward'] != 1:
            raise RuntimeError('actual baseline did not normalize to one')
        dump(work / 'baseline-self-score.json', normalized)
    if sha(job_path) != job_hash:
        raise ValueError('trusted production job changed during measurement')
    reader.unchanged()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--job', required=True)
    parser.add_argument('--work', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--baseline', action='store_true')
    args = parser.parse_args()
    try:
        result = run(args.job, args.work, args.output, baseline=args.baseline)
    except Exception as error:
        failure = dict(format='chip-native-tb-netlist-production-ppa-error-v1', status='infrastructure_error',
            error_type=type(error).__name__, error=str(error), reward=None)
        target = Path(args.work) / 'failure.json'
        if target.parent.is_dir() and not target.exists():
            dump(target, failure)
        print(json.dumps(failure))
        return 3
    print(json.dumps({key: result.get(key) for key in ('status', 'power', 'area', 'delay')}))
    return 0


@contextmanager
def attach_ad_manager(timing, manager):
    """Only replace execution transport after the pinned AD loader verifies core."""
    original = timing.intake.trusted
    def trusted(config):
        core = original(config)
        if not callable(getattr(core, 'launch', None)):
            raise ValueError('pinned timing core has no bounded launch boundary')
        def launch(argv, cwd, log, limits):
            try:
                manager.run(argv, cwd, log, limits)
            except RuntimeError as exc:
                # Preserve the timing core's clean-tool failure type.  The
                # intake reader distinguishes an elaboration rejection from
                # a broken supervisor, timeout, signal or resource failure.
                receipt_path = Path(log).with_suffix(Path(log).suffix + '.runtime.json')
                if type(exc) is RuntimeError and str(exc) == 'trusted subprocess failed: ' + str(log) and receipt_path.is_file():
                    receipt = json.loads(receipt_path.read_text())
                    code = receipt.get('exit_code')
                    if (isinstance(code, int) and not isinstance(code, bool) and code > 0
                            and receipt.get('argv') == list(map(str, argv))
                            and receipt.get('runtime_sha256') == RUNTIME_SHA
                            and receipt.get('status') == 'failed'
                            and receipt.get('error_type') == 'RuntimeError'
                            and receipt.get('error') == 'trusted subprocess exited ' + str(code)
                            and not receipt.get('timed_out') and not receipt.get('cancel_signal')
                            and receipt.get('owned_process_tree_reaped') is True
                            and receipt.get('owned_remaining') == []
                            and receipt.get('cleanup_errors') == []):
                        raise core.MeasurementError('tool failed (' + str(code) + '), see ' + Path(log).name) from exc
                raise
            return Path(log).read_text(errors='replace')
        core.launch = launch
        return core
    timing.intake.trusted = trusted
    try:
        yield
    finally:
        timing.intake.trusted = original


def validate_run_manager(manager, *, expected_path=None):
    """Fresh imports share source identity, not Python module/class identity."""
    if type(manager).__name__ != 'RunManager':
        raise ValueError('actual qualified RunManager required')
    for name in ('run', 'run_process', 'cancel_owned'):
        method = getattr(manager, name, None)
        function = getattr(method, '__func__', None)
        code = getattr(function, '__code__', None)
        if (getattr(method, '__self__', None) is not manager or code is None
                or function is not getattr(type(manager), name, None)
                or sha(code.co_filename) != RUNTIME_SHA
                or (expected_path is not None
                    and Path(code.co_filename).resolve() != Path(expected_path).resolve())):
            raise ValueError('shared manager method source differs from qualified runtime')


def run(job_path, work, output, *, baseline=False, run_manager=None):
    if run_manager is not None:
        validate_run_manager(run_manager)
    managers = [] if run_manager is None else [run_manager]
    handlers = {}
    returned = False
    def stop(signum, frame):
        for manager in managers:
            manager.cancel_owned(wait=False)
        raise InterruptedError('native PPA job received signal ' + str(signum))
    if threading.current_thread() is threading.main_thread():
        for sig in (signal.SIGTERM, signal.SIGINT):
            handlers[sig] = signal.signal(sig, stop)
    try:
        value = _run(job_path, work, output, baseline=baseline, manager_holder=managers,
                     run_manager=run_manager)
        returned = True
    finally:
        cleanup = [manager.cancel_owned(wait=True) for manager in managers]
        for sig, handler in handlers.items():
            signal.signal(sig, handler)
        if managers and Path(work).is_dir():
            dump(Path(work) / 'process-lifecycle.json', dict(
                format='chip-native-tb-job-process-lifecycle-v1', runtime_sha256=RUNTIME_SHA,
                one_manager_per_job=len(managers) == 1, cleanup=cleanup,
                job_returned=returned, new_compilation=False, new_simulation=False))
        if any(item.get('supervisors_remaining') != [] for item in cleanup):
            raise RuntimeError('owned native PPA process cleanup incomplete')
    if managers and value.get('status') == 'measured':
        composition = Path(work) / 'composition.json'
        if not composition.is_file():
            raise RuntimeError('measured job has no immutable composition manifest')
        manifest = json.loads(composition.read_text())
        dump(Path(work) / 'completion.json', dict(
            format='chip-native-tb-netlist-production-ppa-completion-v1',
            status='measured', job=ref(job_path), implementation=ref(__file__), baseline=baseline,
            metric=ref(output), composition_manifest=ref(composition),
            sealed_power_plan=manifest['power_plan'], process_lifecycle=ref(Path(work) / 'process-lifecycle.json'),
            mapping_executed=False, new_simulation=False, new_compilation=False))
    return value


if __name__ == '__main__':
    raise SystemExit(main())
