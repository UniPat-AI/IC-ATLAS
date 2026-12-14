"""Wire completed same-submission F evidence to the shared AD/P producers.

No measurement algorithm, workload selection, or score calculation is local.
The complete phase and each native child use the pinned common host guard.
Power waveforms use a separate, bound P-only initial-state view of the same
accepted physical graph, native cells and explicit input events; a waveform
that cannot be measured keeps F and gives
no final reward (status power_unavailable, not an infrastructure error).
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, '/opt/circuit_verifier')
from netlist_verify import checked, dump, load, sha

CONFIG = Path('/opt/circuit_private/power-stage.json')
ROOT = Path('/logs/verifier')


def ref(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': sha(path)}


def produce(config):
    work = ROOT / 'power-primary'
    work.mkdir(parents=True, exist_ok=False)
    composition = load(config['runtime_composition'], '_production_power_runtime_composition')
    manager = composition.create_manager(config['bounded_runtime'], config['runtime_policy'])
    try:
        builder = load(config['job_builder'], '_production_power_inputs')
        job_ref = builder.build(checked(config['job_inputs']), ROOT / 'full-primary/result.json', work / 'inputs',
                                run_manager=manager)
        job = json.loads(checked(job_ref).read_text())
        timing = load(job['ad_engine'], '_production_shared_timing')
        power = load(job['power_adapter'], '_production_shared_power')
        composer = load(job['composer'], '_production_shared_composer')
        intake = checked(job['intake'])
        ad_path = work / 'ad-metrics.json'
        reuse = load(config['ad_reuse_validator'], '_exact_physical_AD_reuse')
        reused, reason = reuse.materialize(checked(job['ad_config']), intake, config['ad_reuse_cache'], ad_path,
            timing=timing, engine_path=checked(job['ad_engine']))
        dump(work / 'ad-reuse-decision.json', dict(reused=reused, reason=reason,
            new_synthesis_or_STA_executed=not reused))
        if not reused:
            code = timing.measure_direct(checked(job['ad_config']), intake, work / 'ad', ad_path)
            if code != 0 or json.loads(ad_path.read_text()).get('status') != 'measured':
                raise RuntimeError('shared direct AD failed; see its original metric and logs')
        measurements = []
        for ordinal, item in enumerate(job['power_cases']):
            directory = work / ('power-' + str(ordinal))
            directory.mkdir()
            metric_path = directory / 'native-power.json'
            measured = power.measure_case(
                checked(job['power_config']), intake, checked(job['functional_binding']),
                checked(item['case_record']), checked(job['full_functional_result']),
                job['expected_functional_case_ids'], directory / 'analysis', metric_path,
                power_plan_path=checked(job['power_plan']), run_manager=manager,
                power_binding_path=checked(job['power_binding']))
            if measured.get('status') != 'ok':
                reason = str(measured.get('reason'))
                if 'with known values' in reason:
                    # X/Z (or missing activity) remains in the actual pin-driven window.
                    raise PowerUnavailable('native power unavailable for ' + item['id'] + ': ' + reason)
                raise RuntimeError('shared native power failed for ' + item['id'] + ': ' + reason)
            native = directory / 'analysis/native'
            measurements.append(dict(
                id=item['id'], case_record=item['case_record'], native_metrics=ref(metric_path),
                native_manifest=ref(directory / 'analysis/manifest.json'),
                sta_header=ref(directory / 'analysis/header/header.tcl'),
                activity_artifacts={key: ref(native / value['path'])
                                    for key, value in measured['activity_consumption']['artifacts'].items()},
                input_provenance=item['input_provenance']))
        sensitivity = load(config['initial_state_sensitivity'], '_native_window_sensitivity')
        sensitivity_ref = sensitivity.produce(config, ROOT / 'full-primary/result.json', checked(job_ref),
            measurements, work / 'sensitivity', run_manager=manager)
        keys = ('scorer', 'binding_validator', 'power_core', 'input_validator', 'intake',
                'functional_binding', 'full_functional_result', 'functional_workload_evidence',
                'expected_functional_case_ids', 'ad_config', 'ad_engine', 'power_config', 'power_plan',
                'comparison_transport', 'power_binding')
        manifest = {key: job[key] for key in keys}
        manifest.update(format='chip-direct-netlist-scoring-inputs-v1',
                        ad_metrics=ref(ad_path), power_cases=measurements,
                        sensitivity_checker=config['initial_state_sensitivity'],
                        initial_state_sensitivity=sensitivity_ref,
                        ad_reuse_validator=config['ad_reuse_validator'],
                        ad_reuse_cache=config['ad_reuse_cache'])
        manifest_path = work / 'composition.json'
        dump(manifest_path, manifest)
        output = ROOT / 'ppa-metrics.json'
        result = composer.compose(manifest_path, output, reference=False)
        dump(work / 'completion.json', dict(
            format='chip-verigpu-production-power-completion-v1', job=job_ref,
            metric=ref(output), composition_manifest=ref(manifest_path),
            source=ref(__file__), mapping_executed=False,
            new_simulation=not job['power_capture']['noop'], new_compilation=not job['power_capture']['noop'],
            power_capture=job['power_capture'], status=result['status']))
        print(json.dumps({key: result.get(key) for key in ('status', 'power', 'area', 'delay')}), flush=True)
    finally:
        manager.cancel_owned(wait=True)
    return 0


class PowerUnavailable(RuntimeError):
    """Power is unavailable for this submission under the public rule; F is kept."""


def main():
    config = json.loads(CONFIG.read_text())
    if sys.argv[1:] == ['--guarded-power']:
        try:
            return produce(config)
        except BaseException as error:
            unavailable = type(error).__name__ == 'PowerUnavailable'
            failure = dict(format='chip-verigpu-production-power-error-v1',
                           status='power_unavailable' if unavailable else 'infrastructure_error',
                           reward=None, functional_score_kept=unavailable,
                           error_type=type(error).__name__, error=str(error))
            dump(ROOT / 'power-failure.json', failure)
            raise
    if sys.argv[1:]:
        raise ValueError('unsupported private power-stage argv')
    guard = load(config['runtime_policy'], '_production_whole_power_guard')
    guard.run([sys.executable, '-I', '-B', str(Path(__file__).resolve()), '--guarded-power'],
              ROOT, ROOT / 'power-whole-stage.log', config['limits'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
