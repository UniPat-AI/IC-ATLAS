"""Private production PPA stage for an already F-graded submitted netlist.

The trusted F grader writes the job after writing its immutable full result.
This whole-pin delay25 stage never reads an agent-provided measurement, synthesizes a circuit,
compiles a simulator, or replays a case. Fixed power cases must already retain
same-model whole-pin waveforms with independent source/role proof. Numeric work is direct AD and the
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

COMPOSER_SHA = '65950b230916dca9fe919e9d5626313a95caaef0009d6b0e27e21d1d48309521'
RUNTIME_SHA = 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd'
PLAN_SHA = '43715feecc2542a217e2d26fcd6e4721d7c638fa444aa4ef2cd1bdd89cc9c58f'
POWER_SHA = '30c55e1a4856e8a7930feca01c5568b5bd25321adfa5ed0b1e17d5e2594eb1b2'
SCHEDULER_SHA = 'fa8a06978161a04a389c2817b9bd791b9fea7a5bebd7a405881045b66b5788c4'
BUDGET_SHA = '8771e43efeab73accbe9974f0b2c4e5fa5e511eb09d9430533ef169b4e167061'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'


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
    """The actual producer uses an ordered cases list, never case_results."""
    rows = full.get('cases')
    if (type(expected) is not list or len(expected) != 163 or len(set(expected)) != 163 or
            full.get('format') != 'chip-direct-netlist-full-functional-v1' or
            full.get('status') != 'graded' or type(rows) is not list or
            [row.get('name') for row in rows] != expected or
            any(type(row.get('passed')) is not bool or row.get('evaluated') is not True for row in rows)):
        raise ValueError('actual complete ordinary163 case-list report required')
    fraction = sum(row['passed'] for row in rows) / len(expected)
    if (type(full.get('total')) is not int or full['total'] != 163 or
            type(full.get('passed')) is not int or full['passed'] != sum(row['passed'] for row in rows) or
            type(full.get('score')) not in (int, float) or full['score'] != fraction):
        raise ValueError('actual ordinary complete F counts disagree')
    return fraction


def _run(job_path, work, output, *, baseline=False, manager_holder, run_manager=None):
    if baseline is not False:
        raise ValueError('Vortex baseline uses actual ordinary163 F, never a controlled source portfolio')
    job_path, work, output = Path(job_path).resolve(strict=True), Path(work).absolute(), Path(output).absolute()
    if output.exists() or work.exists():
        raise ValueError('fresh private PPA work and output paths required')
    job_hash = sha(job_path)
    job = json.loads(job_path.read_text())
    if job.get('format') != 'chip-whole-pin-delay25-production-ppa-job-v1':
        raise ValueError('trusted whole-pin delay25 production job required')
    composer = load_composer(job['composer'])
    reader = composer.Reader()
    reader.path(ref(job_path))
    full = reader.doc(job['full_functional_result'])
    fraction = functional_fraction(full, job['expected_functional_case_ids'])
    work.mkdir(parents=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    if fraction is not None and fraction < 1:
        result = dict(format='chip-ppa-metrics-v2', status='skipped', power_status='skipped',
            functional_score=fraction, power=None, area=None, delay=None,
            reason='F<1: no AD or power measurement executed', mapping_executed=False)
        reader.unchanged()
        dump(output, result)
        return result
    binding = reader.doc(job['functional_binding'])
    intake_path = reader.path(job['intake'])
    intake = reader.doc(job['intake'])
    reader.path(binding['compiler_receipt'])
    ad_config = reader.path(job['ad_config'])
    power_config = reader.path(job['power_config'])
    timing = reader.module(job['ad_engine'], '_whole_pin_direct_ad', composer.DIRECT_AD_SHA)
    power = reader.module(job['power_adapter'], '_whole_pin_native_power', POWER_SHA)
    cfg = reader.doc(job['power_config'])
    score = power._current_score(cfg['direct_netlist_runtime'], job['scorer'],
                                 reader.doc(job['current_gold_guard']))
    runtime_ref = cfg['direct_netlist_runtime']['bounded_runtime']
    if run_manager is None:
        runtime = reader.module(runtime_ref, '_whole_pin_bounded_runtime', RUNTIME_SHA)
        manager = runtime.RunManager()
    else:
        if runtime_ref['sha256'] != RUNTIME_SHA:
            raise ValueError('qualified shared bounded runtime required')
        validate_run_manager(run_manager, expected_path=reader.path(runtime_ref))
        manager = run_manager
    if not manager_holder:
        manager_holder.append(manager)
    elif manager_holder != [manager]:
        raise ValueError('one shared manager is required for the whole grade')
    if baseline:
        sealer = reader.module(job['plan_sealer'], '_whole_pin_plan_sealer', PLAN_SHA)
        sealed = sealer.seal_direct_plan(reader.path(job['source_power_plan']), power_config,
                work / 'power-plan.sealed.json', scorer_path=reader.path(job['scorer']))
        plan_ref = {'path': sealed['path'], 'sha256': sealed['sha256']}
    else:
        plan_ref = job['power_plan']
    plan = reader.doc(plan_ref)
    planned, _ = score.validate_power_plan(plan)
    helpers = reader.module(job['baseline_helpers'], '_whole_pin_ad_helpers', composer.BASELINE_SHA)
    _, _, registry, fields = composer._full_functional(helpers, reader, job, binding,
        job['functional_binding'], score, reference=baseline)
    score.validate_power_functional_plan(plan, registry, job['expected_functional_case_ids'])
    cases = job['power_cases']
    if (len(cases) != len(planned) or len({row['id'] for row in cases}) != len(cases) or
            {row['id'] for row in cases} != set(planned)):
        raise ValueError('complete unique fixed power cases required')
    # Run the complete installed source/role reader before either AD or native P.
    for item in cases:
        power.verify_case(power_config, intake_path, reader.path(job['functional_binding']),
            reader.path(item['case_record']), reader.path(job['full_functional_result']),
            job['expected_functional_case_ids'], power_plan_path=reader.path(plan_ref), reference=baseline)
    if 'ad_metrics' in job:
        ad_path = reader.path(job['ad_metrics'])
    else:
        ad_path = work / 'ad-metrics.json'
        with attach_ad_manager(timing, manager):
            code = timing.measure_direct(ad_config, intake_path, work / 'direct-ad', ad_path)
        if code != 0 or json.loads(ad_path.read_text()).get('status') != 'measured':
            raise RuntimeError('direct AD unavailable; original receipt retained, no fallback')
    # Exact original helper validates fresh or explicitly retained immutable AD.
    ad_manifest = dict(job, ad_metrics=ref(ad_path))
    helpers._ad_owner(reader, ad_manifest, intake, binding, fields, plan, score)
    if type(job.get('numeric_workers')) is not int or job['numeric_workers'] != 32:
        raise ValueError('requested32 resource-aware numeric schedule required')
    budget_module = reader.module(job['parallel_budget_engine'], '_production_parent_budget', BUDGET_SHA)
    budget_policy = reader.doc(job['parallel_budget_policy'])
    scheduler = reader.module(job['numeric_scheduler'], '_production_numeric_scheduler', SCHEDULER_SHA)
    case_paths = [reader.path(item['case_record']) for item in cases]
    bound_f_path = reader.path(job['functional_binding'])
    full_f_path = reader.path(job['full_functional_result'])
    plan_path = reader.path(plan_ref)
    def measure_one(ordinal, item):
        directory = work / ('power-' + str(ordinal))
        directory.mkdir()
        case_path = case_paths[ordinal]
        metric_path = directory / 'native-power.json'
        measured = power.measure_case(power_config, intake_path,
            bound_f_path, case_path,
            full_f_path, job['expected_functional_case_ids'],
            directory / 'analysis', metric_path, power_plan_path=plan_path,
            run_manager=manager, reference=baseline)
        if measured.get('status') != 'ok':
            raise RuntimeError('native power unavailable for ' + item['id'] + '; no partial aggregate')
        native_root = directory / 'analysis/native'
        artifacts = measured['activity_consumption']['artifacts']
        return dict(id=item['id'], case_record=item['case_record'],
            native_metrics=ref(metric_path), native_manifest=ref(directory / 'analysis/manifest.json'),
            sta_header=ref(directory / 'analysis/header/header.tcl'),
            activity_artifacts={key: ref(native_root / value['path']) for key, value in artifacts.items()})
    with budget_module.StageBudget(budget_policy, 'numeric', job['numeric_workers'], len(cases),
            work / 'numeric-capacity.json', lambda: manager.cancel_owned(wait=False)) as capacity:
        def bounded_measure(ordinal, item):
            with capacity.window(ordinal, item):
                return measure_one(ordinal, item)
        measurements = scheduler.run_windows(cases, bounded_measure, max_workers=capacity.workers,
            cancel_owned=lambda: manager.cancel_owned(wait=False),
            progress_path=work/'numeric-window-progress.json')
    keys = ('baseline_helpers', 'power_adapter', 'scorer', 'binding_validator', 'power_core',
            'input_validator', 'intake', 'functional_binding', 'full_functional_result',
            'functional_workload_evidence', 'expected_functional_case_ids', 'ad_config',
            'ad_engine', 'power_config', 'current_gold_guard')
    manifest = {key: job[key] for key in keys}
    manifest.update(format='chip-whole-pin-delay25-netlist-scoring-inputs-v1', power_plan=plan_ref,
                    ad_metrics=ref(ad_path), power_cases=measurements)
    manifest_path = work / 'composition.json'
    dump(manifest_path, manifest)
    result = composer.compose(manifest_path, output, reference=baseline)
    if baseline:
        fields = {'format': 'chip-ppa-functional-binding-v2'}
        fields.update({key: result[key] for key in score.FUNCTIONAL_HASH_FIELDS + ('hardware_graph_format',)})
        dump(work / 'reference-functional-binding.json', fields)
        # This is original numerical self-normalization with a nominal F=1,
        # never a claim that the source portfolio executed ordinary full F.
        normalized = score.combine_score(1, result, result, policy=job.get('policy'),
            expected_functional_binding=fields, reference_functional_binding=fields,
            workload_plan=plan, functional_workload_evidence=registry,
            expected_functional_case_ids=job['expected_functional_case_ids'])
        if normalized['reward'] != 1:
            raise RuntimeError('actual reference baseline did not normalize to one')
        normalized.update(source_ordinary_functional_F=None,
                          source_qualification=job['full_functional_result'],
                          purpose='Numerical reference self-normalization only; not ordinary full F.')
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
