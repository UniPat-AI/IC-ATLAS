"""Private production PPA stage for an already F-graded submitted netlist.

The trusted F grader writes the job after writing its immutable full result.
This stage never reads an agent-provided measurement, synthesizes a circuit,
compiles a simulator, or replays a case. Fixed power cases must already retain
their own waveforms from the exact typed F compilation. Numeric work is direct AD and the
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

COMPOSER_SHA = 'e07bcfbd82e1eee207d23b70e3326aa046bc0f27a60d8ca95929e69de6f9fcb1'
RUNTIME_SHA = 'bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
PLAN_SHA = '43715feecc2542a217e2d26fcd6e4721d7c638fa444aa4ef2cd1bdd89cc9c58f'
POWER_SHA = 'a79d90e207008b3a1926c8d1ba781e19822a0cfdf1786badbeb2bed738c81a68'
INPUT_SHA = '8db716b3d90f5e597300f3bd3cc2031e71f671e2b24f31524583ed1458482bce'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'

POWER_UNAVAILABLE_REASON = 'own VCD does not cover every mapped pin with known values'


class PowerUnavailable(RuntimeError):
    """Candidate-caused unavailable power: F is kept, no final reward, not an infrastructure error."""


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
        raise ValueError('qualified typed-cycle composer required')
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


def validate_case_descriptor(actual, item, planned):
    if (actual.get('format') != 'chip-direct-netlist-power-case-v1'
            or actual.get('power_case_id') != item['id']
            or actual.get('functional_case_id') != planned['functional_case_id']
            or actual.get('window_exact') != planned['window']
            or ('input_provenance' in actual and actual['input_provenance'] != item['input_provenance'])):
        raise ValueError('F waveform descriptor differs from the fixed complete power case')


def _run(job_path, work, output, *, baseline=False, manager_holder, run_manager=None):
    job_path, work, output = Path(job_path).resolve(strict=True), Path(work).absolute(), Path(output).absolute()
    if output.exists() or work.exists():
        raise ValueError('fresh private PPA work and output paths required')
    job_hash = sha(job_path)
    job = json.loads(job_path.read_text())
    if job.get('format') != 'chip-direct-netlist-typed-cycle-production-ppa-job-v1':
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
    checker = reader.module(job['input_validator'], '_production_typed_input', INPUT_SHA)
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
    linked = score.validate_power_functional_plan(plan, registry, job['expected_functional_case_ids'])
    cases = job['power_cases']
    if (len(cases) != len(planned) or len({row['id'] for row in cases}) != len(cases)
            or {row['id'] for row in cases} != set(planned)):
        raise ValueError('production job omits or duplicates a fixed power case')

    for item in cases:
        actual = reader.doc(item['case_record'])
        validate_case_descriptor(actual, item, planned[item['id']])
        proof = composer.verify_typed_case_input(reader, actual, item['input_provenance'],
            composer.power_binding_ref(actual), job['input_validator'], checker, cfg,
            stimulus_ref=composer.consumed_stimulus_ref(actual))
        if (proof.get('qualified') is not True or proof.get('four_state_input_preserved') is not True
                or proof.get('rows') != reader.doc(actual['power_warmup']['receipt'])['total_rows']
                or actual['original_stimulus']['sha256'] != planned[item['id']]['stimulus_sha256']
                or item['input_provenance']['gold']['sha256'] != linked[item['id']]['oracle_gold_sha256']):
            raise ValueError('fixed complete typed case input/gold does not match independent F registry')

    ad_path = work / 'ad-metrics.json'
    with attach_ad_manager(timing, manager):
        code = timing.measure_direct(ad_config, intake_path, work / 'direct-ad', ad_path)
    if code != 0 or json.loads(ad_path.read_text()).get('status') != 'measured':
        raise RuntimeError('direct AD unavailable; retain its original receipt, no zero/fallback')
    with attach_power_manager(power, cfg, manager):
        measurements = []
        for ordinal, item in enumerate(cases):
            directory = work / ('power-' + str(ordinal))
            directory.mkdir()
            original = reader.doc(item['case_record'])
            validate_case_descriptor(original, item, planned[item['id']])
            # The F producer may use the original plan while a baseline seals its
            # final context. Only this measurement-plan association is added here;
            # original execution, comparator, inputs and waveform refs stay intact.
            actual_case = dict(original, testcase_manifest_sha256=plan_ref['sha256'],
                               source_functional_case_descriptor=item['case_record'])
            case_path = directory / 'case.json'
            dump(case_path, actual_case)
            metric_path = directory / 'native-power.json'
            measured = power.measure_case(power_config, intake_path,
                reader.path(job['functional_binding']), case_path,
                reader.path(job['full_functional_result']), job['expected_functional_case_ids'],
                directory / 'analysis', metric_path, power_plan_path=reader.path(plan_ref))
            if measured.get('status') != 'ok':
                if measured.get('reason') == POWER_UNAVAILABLE_REASON:
                    raise PowerUnavailable('native power unavailable for ' + item['id'] + ': '
                                           + POWER_UNAVAILABLE_REASON + '; no partial aggregate')
                raise RuntimeError('native power unavailable for ' + item['id'] + '; no partial aggregate')
            native_root = directory / 'analysis/native'
            artifacts = measured['activity_consumption']['artifacts']
            measurements.append(dict(id=item['id'], case_record=ref(case_path),
                native_metrics=ref(metric_path), native_manifest=ref(directory / 'analysis/manifest.json'),
                sta_header=ref(directory / 'analysis/header/header.tcl'),
                activity_artifacts={key: ref(native_root / value['path']) for key, value in artifacts.items()},
                input_provenance=item['input_provenance']))

    keys = ('scorer', 'binding_validator', 'power_core', 'input_validator', 'intake',
            'functional_binding', 'full_functional_result', 'functional_workload_evidence',
            'expected_functional_case_ids', 'ad_config', 'ad_engine', 'power_config')
    manifest = {key: job[key] for key in keys}
    if 'registered_functional_result' in job:
        manifest['registered_functional_result'] = job['registered_functional_result']
    manifest.update(format='chip-direct-netlist-typed-cycle-scoring-inputs-v1', power_plan=plan_ref,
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
    except PowerUnavailable as error:
        failure = dict(format='chip-direct-netlist-typed-cycle-production-ppa-error-v1', status='power_unavailable',
            error_type=type(error).__name__, error=str(error), reward=None, functional_score_kept=True)
        target = Path(args.work) / 'failure.json'
        if target.parent.is_dir() and not target.exists():
            dump(target, failure)
        print(json.dumps(failure))
        return 4
    except Exception as error:
        failure = dict(format='chip-direct-netlist-typed-cycle-production-ppa-error-v1', status='infrastructure_error',
            error_type=type(error).__name__, error=str(error), reward=None)
        target = Path(args.work) / 'failure.json'
        if target.parent.is_dir() and not target.exists():
            dump(target, failure)
        print(json.dumps(failure))
        return 3
    print(json.dumps({key: result.get(key) for key in ('status', 'power', 'area', 'delay')}))
    return 0


@contextmanager
def attach_power_manager(power, config, manager):
    """One job-local wrapper; every fresh common module uses the same manager."""
    original = power.load
    common_ref = config['direct_netlist_runtime']['common']
    def load(item, name):
        module = original(item, name)
        if (Path(item['path']).resolve() == Path(common_ref['path']).resolve()
                and item['sha256'] == common_ref['sha256']):
            module.run = manager.run
        return module
    power.load = load
    try:
        yield
    finally:
        power.load = original


@contextmanager
def attach_ad_manager(timing, manager):
    """Only replace execution transport after the pinned AD loader verifies core."""
    original = timing.intake.trusted
    def trusted(config):
        core = original(config)
        if not callable(getattr(core, 'launch', None)):
            raise ValueError('pinned timing core has no bounded launch boundary')
        def launch(argv, cwd, log, limits):
            manager.run(argv, cwd, log, limits)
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
        raise InterruptedError('typed-cycle PPA job received signal ' + str(signum))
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
                format='chip-typed-cycle-job-process-lifecycle-v1', runtime_sha256=RUNTIME_SHA,
                one_manager_per_job=len(managers) == 1, cleanup=cleanup,
                job_returned=returned, new_compilation=False, new_simulation=False))
        if any(item.get('supervisors_remaining') != [] for item in cleanup):
            raise RuntimeError('owned typed-cycle PPA process cleanup incomplete')
    if managers and value.get('status') == 'measured':
        composition = Path(work) / 'composition.json'
        if not composition.is_file():
            raise RuntimeError('measured job has no immutable composition manifest')
        manifest = json.loads(composition.read_text())
        dump(Path(work) / 'completion.json', dict(
            format='chip-direct-netlist-typed-cycle-production-ppa-completion-v1',
            status='measured', job=ref(job_path), implementation=ref(__file__), baseline=baseline,
            metric=ref(output), composition_manifest=ref(composition),
            sealed_power_plan=manifest['power_plan'], process_lifecycle=ref(Path(work) / 'process-lifecycle.json'),
            mapping_executed=False, new_simulation=False, new_compilation=False))
    return value


if __name__ == '__main__':
    raise SystemExit(main())
