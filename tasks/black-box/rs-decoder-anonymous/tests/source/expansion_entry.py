"""Shared entry transport for the explicit native expanded-F reference schema."""
import hashlib
from pathlib import Path
import time

import functional_expansion as api
from runtime_support import TransportError, canonical, read_bytes, remaining


def mode(ppa):
    if 'functional_expansion_reference' not in ppa:
        return False
    if ppa['functional_expansion_reference'] is not True:
        raise TransportError('explicit functional expansion mode must be true')
    if 'expected_config_ids' in ppa:
        raise TransportError('native functional expansion supports one hardware configuration')
    value = ppa.get('candidate_power_config_path')
    if type(value) is not str or not value or not Path(value).is_absolute():
        raise TransportError('functional expansion needs an absolute candidate P config')
    return True


def measure(functional_result, config, root, record, overall, *, source, audit, runner):
    ppa = config['ppa']
    report = canonical(ppa['result_path'], root)
    if report.exists() or report.is_symlink():
        raise TransportError('stale candidate PPA report')
    deadline = min(time.monotonic() + ppa['timeout_sec'], overall - 4)
    inputs = dict(functional_score=1.0, policy=ppa['policy'], expected_functional_case_ids=config['case_ids'])
    registry = source(record, 'functional_workload_evidence', ppa['functional_workload_evidence_path'], deadline)
    api.core.functional_workload_evidence_from_report(functional_result, registry, config['case_ids'],
        record['scoring_source_sha256']['functional_workload_evidence'],
        config.get('case_name_key', 'name'), config.get('case_pass_key', 'passed'))
    inputs['functional_workload_evidence'] = registry
    inputs['expected_functional_binding'] = api.core.functional_binding_from_report(functional_result)
    inputs['reference_functional_binding'] = source(record, 'reference_functional_binding', ppa['reference_binding_path'], deadline)
    inputs['workload_plan'] = source(record, 'workload_plan', ppa['workload_plan_path'], deadline)
    inputs['candidate_power_config'] = source(record, 'candidate_power_config', ppa['candidate_power_config_path'], deadline)
    inputs['candidate_power_config_sha256'] = record['scoring_source_sha256']['candidate_power_config']
    inputs['reference_metrics'] = source(record, 'reference_metrics', ppa['reference_path'], deadline)
    audit(record, inputs)
    record['functional_expansion_preflight'] = api.validate_reference(inputs['reference_metrics'],
        target_workload_plan=inputs['workload_plan'], target_registry=registry,
        target_binding=inputs['reference_functional_binding'], expected_case_ids=config['case_ids'],
        target_power_config=inputs['candidate_power_config'],
        target_power_config_sha256=inputs['candidate_power_config_sha256'])
    execution, interrupted = runner(ppa['argv'], root / 'ppa.stdout', root / 'ppa.stderr', deadline,
        cleanup_deadline=min(deadline + 2, overall - 2))
    record['ppa_execution'] = execution
    record['cleanup_errors'].extend(execution['cleanup_errors'])
    if interrupted:
        raise interrupted
    if execution.get('error') or execution['timed_out'] or execution['actual_exit_code'] != 0:
        if report.exists():
            try:
                inputs['candidate_metrics'] = source(record, 'candidate_metrics', report, deadline + 1)
                audit(record, inputs)
            except Exception as error:
                record['failed_ppa_report_error'] = repr(error)
        raise TransportError('trusted candidate PPA execution failed')
    if execution['cleanup_errors']:
        raise TransportError('owned candidate PPA group cleanup failed')
    for name in ('ppa.stdout', 'ppa.stderr'):
        record[name + '_sha256'] = hashlib.sha256(read_bytes(root / name, 8*1024*1024, deadline)).hexdigest()
    inputs['candidate_metrics'] = source(record, 'candidate_metrics', report, deadline)
    inputs['source_artifacts'] = {role: dict(role=role, path=path,
        sha256=record['scoring_source_sha256'][role])
        for role, path in record['scoring_source_paths'].items() if role != 'entry_config'}
    audit(record, inputs)
    remaining(deadline)
    return api.combine_score(**inputs)
