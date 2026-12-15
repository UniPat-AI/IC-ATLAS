"""Transfer a completed private same-manager F/P stage after read-only revalidation.

The outer entry owns the final score. This component emits no numeric score and
never starts EDA, compilation or simulation. A failed cached P stage stays failed.
"""
import argparse
import json
from pathlib import Path
import tempfile

import official_native as production

PRODUCTION_SHA = '3bed13d59bcee3bd191624e739d26ca961af61293ceb9f95f26a4d54e7dd6225'


def require(value, message):
    if not value:
        raise ValueError(message)


def _same(left, right):
    return (Path(left['path']).resolve(), left['sha256']) == (
        Path(right['path']).resolve(), right['sha256'])


def transfer(descriptor_path, output_path):
    """Validate the trusted stage descriptor and copy exact verified metric bytes."""
    descriptor_path = Path(descriptor_path).resolve(strict=True)
    output = Path(output_path).absolute()
    require(not output.exists(), 'native final P metric path required')
    require(production.sha(production.__file__) == PRODUCTION_SHA,
            'unqualified cached production implementation')
    descriptor = json.loads(descriptor_path.read_text())
    require(descriptor.get('format') == 'chip-native-tb-cached-stage-v1',
            'trusted cached stage descriptor required')
    if descriptor.get('status') == 'failed':
        # Reference preflight can fail before a production job exists. This is
        # always a non-successful P result; retain the original error directly.
        failure_ref = descriptor['failure']
        failure_path = Path(failure_ref['path'])
        require(failure_path.is_absolute() and production.sha(failure_path) == failure_ref['sha256'],
                'cached failure artifact changed')
        failure = json.loads(failure_path.read_text())
        require(failure.get('status') == 'infrastructure_error' and failure.get('reward') is None,
                'cached failure has malformed status')
        raise RuntimeError('cached P stage failed: ' + json.dumps(failure, sort_keys=True))
    job_ref = descriptor['job']
    job_path = Path(job_ref['path']).resolve(strict=True)
    require(production.sha(job_path) == job_ref['sha256'], 'cached P job changed')
    job = json.loads(job_path.read_text())
    require(job.get('format') == 'chip-native-tb-netlist-production-ppa-job-v1',
            'native production job required')
    composer = production.load_composer(job['composer'])
    reader = composer.Reader()
    reader.path(production.ref(descriptor_path))
    reader.path(job_ref)
    require(descriptor.get('status') == 'measured', 'cached stage is not complete')
    completion = reader.doc(descriptor['completion'])
    require(completion.get('format') == 'chip-native-tb-netlist-production-ppa-completion-v1',
            'native production completion required')
    require(completion.get('status') == 'measured' and _same(completion['job'], job_ref),
            'completion belongs to another job or is not measured')
    require(type(completion.get('baseline')) is bool, 'completion baseline flag is not boolean')
    implementation = completion['implementation']
    reader.path(implementation)
    require(implementation['sha256'] == PRODUCTION_SHA, 'unqualified cached production source')
    require(all(completion.get(key) is False for key in
                ('mapping_executed', 'new_simulation', 'new_compilation')),
            'cached completion changed the production scope')
    lifecycle = reader.doc(completion['process_lifecycle'])
    require(lifecycle.get('format') == 'chip-native-tb-job-process-lifecycle-v1'
            and lifecycle.get('one_manager_per_job') is True
            and lifecycle.get('job_returned') is True
            and lifecycle.get('new_simulation') is False
            and lifecycle.get('new_compilation') is False,
            'same-manager production lifecycle is incomplete')
    cleanup = lifecycle.get('cleanup')
    require(type(cleanup) is list and len(cleanup) == 1
            and cleanup[0].get('supervisors_remaining') == [], 'cached P cleanup is incomplete')
    config = reader.doc(job['power_config'])
    require(lifecycle.get('runtime_sha256') in getattr(production, 'RUNTIME_SHAS', {getattr(production, 'RUNTIME_SHA', None)})
            and lifecycle['runtime_sha256'] == config['direct_netlist_runtime']['bounded_runtime']['sha256'],
            'cached P runtime differs from its measured configuration')
    manifest_ref = completion['composition_manifest']
    manifest = reader.doc(manifest_ref)
    require(_same(completion['sealed_power_plan'], manifest['power_plan']),
            'completion and manifest use different power plans')
    for key in ('full_functional_result', 'functional_binding',
                'functional_workload_evidence', 'intake', 'power_config', 'ad_config',
                'scorer', 'input_validator', 'power_adapter'):
        require(_same(job[key], manifest[key]), 'cached manifest differs from job: ' + key)
    require(job['expected_functional_case_ids'] == manifest['expected_functional_case_ids'],
            'cached manifest changes the F denominator')
    if completion.get('baseline') is not True:
        require(_same(job['power_plan'], manifest['power_plan']), 'candidate power plan changed')
    metric_ref = completion['metric']
    metric = reader.doc(metric_ref)
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix='.cached-composition-') as temporary:
        reproduced = Path(temporary) / 'metric.json'
        composer.compose(reader.path(manifest_ref), reproduced, reference=completion.get('baseline') is True)
        require(production.sha(reproduced) == metric_ref['sha256'],
                'cached metric does not reproduce byte-for-byte from original evidence')
    reader.unchanged()
    raw = reader.path(metric_ref).read_bytes()
    with output.open('xb') as stream:
        stream.write(raw)
    return metric


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--descriptor', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    try:
        result = transfer(args.descriptor, args.output)
    except Exception as error:
        print(json.dumps(dict(status='infrastructure_error', reward=None,
            error_type=type(error).__name__, error=str(error))))
        return 3
    print(json.dumps({key: result.get(key) for key in ('status', 'power', 'area', 'delay')}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
