"""Private production PPA stage for an already F-graded submitted netlist.

The trusted F grader writes the job after writing its immutable full result.
This stage never reads an agent-provided measurement, synthesizes a circuit,
compiles a simulator, or replays a case. Fixed power cases must already retain
their own waveforms: from the exact F model when the public power-only INIT x->0
rule changes nothing, otherwise from the F grader's separate power-only
compilation of the same accepted netlist. Numeric work is direct AD and the
qualified native power core; the unchanged product-v5 composer validates it.
Power unavailable (power-only replay differs from gold, or X/Z inside a window)
keeps F and emits no PPA metric; it is not an infrastructure error.
"""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path

COMPOSER_SHA = '6524c6087543a98ac34113c3c448f367a0952c07f7c8f0fac655cfbed2801296'
INPUT_SHA = 'da2483a8dfd9b7f0ba2b2397a1a4270c2e85750877ec74d60068f061e5b2e379'
PLAN_SHA = '43715feecc2542a217e2d26fcd6e4721d7c638fa444aa4ef2cd1bdd89cc9c58f'
POWER_SHA = 'c473e4c377c6bd9b626e966d840769bf8002c5d440f55ac4e302266a57f93877'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'


class PowerUnavailable(Exception):
    """P cannot be measured for this F-passing candidate; F is kept, no reward."""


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
    if item['sha256'] != COMPOSER_SHA or sha(path) != COMPOSER_SHA:
        raise ValueError('qualified event composer r2 required')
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


def run(job_path, work, output, *, baseline=False):
    job_path, work, output = Path(job_path).resolve(strict=True), Path(work).absolute(), Path(output).absolute()
    if output.exists() or work.exists():
        raise ValueError('fresh private PPA work and output paths required')
    job_hash = sha(job_path)
    job = json.loads(job_path.read_text())
    if job.get('format') != 'chip-direct-netlist-event-production-ppa-job-v1':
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

    if job.get('power_unavailable') is not None:
        raise PowerUnavailable(job['power_unavailable']['reason'])
    if job['input_validator']['sha256'] != INPUT_SHA:
        raise ValueError('qualified event input validator v2 required')
    reader.path(job['input_validator'])
    score = reader.module(job['scorer'], '_production_product_v5', SCORER_SHA)
    binding = reader.doc(job['functional_binding'])
    if full.get('binding_sha256') != job['functional_binding']['sha256']:
        raise ValueError('F result belongs to another compiled netlist')
    intake_path = reader.path(job['intake'])
    reader.path(binding['compiler_receipt'])
    ad_config = reader.path(job['ad_config'])
    power_config = reader.path(job['power_config'])
    timing = reader.module(job['ad_engine'], '_production_direct_ad')
    power = reader.module(job['power_adapter'], '_production_native_power', POWER_SHA)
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
    code = timing.measure_direct(ad_config, intake_path, work / 'direct-ad', ad_path)
    if code != 0 or json.loads(ad_path.read_text()).get('status') != 'measured':
        raise RuntimeError('direct AD unavailable; retain its original receipt, no zero/fallback')
    def measure_one(pair):
        ordinal, item = pair
        directory = work / ('power-' + str(ordinal))
        directory.mkdir()
        original = reader.doc(item['case_record'])
        if (original.get('format') != 'chip-direct-netlist-event-power-case-v1'
                or original.get('input_provenance') != item['input_provenance']
                or original.get('power_case_id') != item['id']
                or original.get('functional_case_id') != planned[item['id']]['functional_case_id']
                or original.get('window_exact') != planned[item['id']]['window']):
            raise ValueError('F waveform descriptor differs from the fixed complete power case')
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
            reason = str(measured.get('reason'))
            if reason == 'own VCD does not cover every mapped pin with known values':
                raise PowerUnavailable('native power unavailable for ' + item['id'] + ': '
                                       + reason + '; no partial aggregate')
            raise RuntimeError('native power unavailable for ' + item['id'] + ': '
                               + reason + '; no partial aggregate')
        native_root = directory / 'analysis/native'
        artifacts = measured['activity_consumption']['artifacts']
        return dict(id=item['id'], case_record=ref(case_path),
            native_metrics=ref(metric_path), native_manifest=ref(directory / 'analysis/manifest.json'),
            sta_header=ref(directory / 'analysis/header/header.tcl'),
            activity_artifacts={key: ref(native_root / value['path']) for key, value in artifacts.items()},
            input_provenance=item['input_provenance'])

    import concurrent.futures
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(3, len(cases))) as pool:
        measurements = list(pool.map(measure_one, enumerate(cases)))
    keys = ('scorer', 'binding_validator', 'power_core', 'input_validator', 'intake',
            'functional_binding', 'full_functional_result', 'functional_workload_evidence',
            'expected_functional_case_ids', 'ad_config', 'ad_engine', 'power_config')
    manifest = {key: job[key] for key in keys}
    if 'registered_functional_result' in job:
        manifest['registered_functional_result'] = job['registered_functional_result']
    manifest.update(format='chip-direct-netlist-scoring-inputs-v1', power_plan=plan_ref,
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
    dump(work / 'completion.json', dict(format='chip-direct-netlist-event-production-ppa-completion-v1',
        status='measured', job=ref(job_path), implementation=ref(__file__), baseline=baseline,
        metric=ref(output), composition_manifest=ref(manifest_path), sealed_power_plan=plan_ref,
        mapping_executed=False, new_simulation=False, new_compilation=False))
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
        failure = dict(format='chip-direct-netlist-event-production-ppa-error-v1', status='power_unavailable',
            error_type=type(error).__name__, error=str(error), reward=None,
            functional_result_kept=True, rule='chip-power-only-official-udp-initial-state-estimate-v1')
        target = Path(args.work) / 'failure.json'
        if target.parent.is_dir() and not target.exists():
            dump(target, failure)
        print(json.dumps(failure))
        return 4
    except Exception as error:
        failure = dict(format='chip-direct-netlist-event-production-ppa-error-v1', status='infrastructure_error',
            error_type=type(error).__name__, error=str(error), reward=None)
        target = Path(args.work) / 'failure.json'
        if target.parent.is_dir() and not target.exists():
            dump(target, failure)
        print(json.dumps(failure))
        return 3
    print(json.dumps({key: result.get(key) for key in ('status', 'power', 'area', 'delay')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
