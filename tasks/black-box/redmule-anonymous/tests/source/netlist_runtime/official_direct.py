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

COMPOSER_SHA = 'afb7fab35a2e42d3fb369ec821bffb111325d8b06100af9cf597b7eb65207e9c'
INPUT_SHA = '8d2d87fffdd0ebc50b512c9e64364155fa1f5456659a3c55a2fbdf7164f08bc7'
PLAN_SHA = '43715feecc2542a217e2d26fcd6e4721d7c638fa444aa4ef2cd1bdd89cc9c58f'
POWER_SHA = 'af4ce6a8f9e52fa9d6ccb20ba829eea190e77c6722c7fad4cd2f6283481849d0'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
CASE_METADATA_SHA = '3b5ca345a3cda89056b8d1f3875cbefc2fe01394aea7401f052b7b3cc9a4c262'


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



def attach_retained_case_annotations(reader, bridge, input_checker, original, full,
                                     full_ref, binding_ref, directory):
    """Derive metadata only; retain the actual original comparison/report refs."""
    fid = original['functional_case_id']
    alignment = reader.doc(original['alignment'])
    final_row = full['case_results'][fid]
    if bridge.canonical(alignment.get('case_result')) == bridge.canonical(final_row):
        return {}, None
    source = full['case_artifacts'][fid]['alignment']
    if reader.path(source) != reader.path(original['alignment']):
        raise ValueError('metadata attachment must retain the actual full-F alignment')
    proof = input_checker.verify_event_input(original['execution'], binding_ref,
                                             original['input_provenance'])
    if (proof.get('qualified') is not True or proof.get('functional_case_id') != fid
            or proof.get('samples') != alignment.get('samples')):
        raise ValueError('independent complete-case proof differs before metadata attachment')
    gold = original['input_provenance']['gold']
    reader.path(gold)
    derived, attachment = bridge.attach_case_metadata(
        alignment, final_row, case_id=fid, gold=gold,
        defined_bits=proof['oracle_defined_bits'], source_alignment=original['alignment'],
        source_full_functional_result=full_ref)
    if attachment is None:
        raise ValueError('expected an explicit exact two-field attachment')
    alignment_path = directory / 'alignment-metadata.json'
    attachment_path = directory / 'case-metadata-attachment.json'
    dump(alignment_path, derived)
    dump(attachment_path, attachment)
    derived_ref = ref(alignment_path)
    updated = dict(alignment=derived_ref, source_original_alignment=original['alignment'],
                   case_metadata_attachment=ref(attachment_path))
    # A no-op power view shares the exact F alignment. Metadata attachment must
    # keep both references on the same derived document, retaining the ancestor.
    if original.get('power_alignment') == original['alignment']:
        updated['power_alignment'] = derived_ref
    return updated, ref(attachment_path)


def validate_retained_ad(reader, composer, job, binding, plan_ref, plan, score, work):
    """Reuse only a measured AD receipt passing the unchanged full owner validator."""
    retained = job['retained_ad_metrics']
    ad_path = reader.path(retained)
    manifest = {key: job[key] for key in (
        'intake', 'functional_binding', 'full_functional_result',
        'functional_workload_evidence', 'expected_functional_case_ids', 'ad_config', 'ad_engine')}
    if 'registered_functional_result' in job:
        manifest['registered_functional_result'] = job['registered_functional_result']
    manifest.update(power_plan=plan_ref, ad_metrics=retained)
    _, _, _, fields = composer._full_functional(
        reader, manifest, binding, job['functional_binding'], score)
    raw, owner = composer._ad_owner(reader, manifest, reader.doc(job['intake']),
                                    binding, fields, plan, score)
    receipt = work / 'retained-ad-validation.json'
    dump(receipt, dict(format='chip-exact-retained-ad-owner-validation-v1',
        retained_actual_AD=retained, source_actual_full_functional_result=job['full_functional_result'],
        source_actual_compiled_binding=job['functional_binding'], validation_composer=job['composer'],
        unchanged_validators=['_full_functional', '_ad_owner'], owner=owner,
        measurement_id=raw['measurement_id'], context_id=raw['context_id'], new_AD_measurement=False))
    return ad_path, ref(receipt)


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
    input_checker = reader.module(job['input_validator'], '_production_original_event_input_checker', INPUT_SHA)
    bridge_ref = {'path': str(Path(__file__).with_name('canonical_case_metadata.py')), 'sha256': CASE_METADATA_SHA}
    bridge = reader.module(bridge_ref, '_production_exact_case_metadata', CASE_METADATA_SHA)
    score = reader.module(job['scorer'], '_production_product_v5', SCORER_SHA)
    # A missing or stale policy is a trusted configuration error. Validate it
    # before launching any AD or power analysis, including candidate runs.
    score.validate_policy(job.get('policy'))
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

    ad_validation = None
    if 'retained_ad_metrics' in job:
        if baseline:
            raise ValueError('retained candidate AD cannot create or retag a baseline')
        ad_path, ad_validation = validate_retained_ad(
            reader, composer, job, binding, plan_ref, plan, score, work)
    else:
        ad_path = work / 'ad-metrics.json'
        code = timing.measure_direct(ad_config, intake_path, work / 'direct-ad', ad_path)
        if code != 0 or json.loads(ad_path.read_text()).get('status') != 'measured':
            raise RuntimeError('direct AD unavailable; retain its original receipt, no zero/fallback')
    measurements, metadata_attachments = [], []
    for ordinal, item in enumerate(cases):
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
        # An exact annotation attachment gets a new alignment ref and retains
        # its original alignment ref; neither original report is edited.
        metadata_fields, attachment_ref = attach_retained_case_annotations(
            reader, bridge, input_checker, original, full,
            job['full_functional_result'], job['functional_binding'], directory)
        if attachment_ref is not None:
            metadata_attachments.append(attachment_ref)
        actual_case = dict(original, testcase_manifest_sha256=plan_ref['sha256'],
                           source_functional_case_descriptor=item['case_record'], **metadata_fields)
        case_path = directory / 'case.json'
        dump(case_path, actual_case)
        metric_path = directory / 'native-power.json'
        measured = power.measure_case(power_config, intake_path,
            reader.path(job['functional_binding']), case_path,
            reader.path(job['full_functional_result']), job['expected_functional_case_ids'],
            directory / 'analysis', metric_path, power_plan_path=reader.path(plan_ref))
        if measured.get('status') != 'ok':
            detail = str(measured.get('reason'))
            if measured.get('coverage', {}).get('unknown_pins'):
                raise PowerUnavailable('remaining X/Z power activity for ' + item['id'] + ': ' + detail)
            raise RuntimeError('trusted native power measurement failed for ' + item['id'] + ': ' + detail)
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
        mapping_executed=False, new_simulation=False, new_compilation=False,
        retained_ad_validation=ad_validation, case_metadata_attachments=metadata_attachments))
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
