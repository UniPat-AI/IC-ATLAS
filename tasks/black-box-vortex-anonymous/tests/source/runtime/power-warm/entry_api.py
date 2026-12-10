"""Original163 F scoring plus independent real-warm P validity.

All numerical functions execute the original1fc source. Only calls that bind
the P plan/metrics use the separately admitted P-only portfolio. The outer
entry's functional report, registry, case count and functional fraction keep
their exact original163 meaning.
"""
import importlib.util
from copy import copy,deepcopy
from pathlib import Path


def entry_api(rebind,scorer_ref,cold_check,reader,*,cold_registry_ref,
              warm_guard_ref,warm_manifest_ref,power_registry_ref):
    """Return a drop-in single-configuration API for the unchanged outer entry.

    References and exact code hashes come from the independently frozen
    private entry settings. This function has no permissive fallback route.
    """
    cold_registry=reader.doc(cold_registry_ref)
    cold_ids=cold_registry['expected_case_ids']
    if len(cold_ids)!=163 or cold_registry['case_count']!=163:
        raise ValueError('original163 functional score denominator required')
    guard_path=reader.path(warm_guard_ref)
    spec=importlib.util.spec_from_file_location('_exact_real_pin_warm_guard',guard_path)
    warm=importlib.util.module_from_spec(spec);spec.loader.exec_module(warm)
    bundle=warm.admit(reader,warm_manifest_ref,cold_registry_ref,cold_check)
    portfolio=reader.doc(power_registry_ref)
    if portfolio!=bundle['portfolio']:
        raise ValueError('P validation registry does not reproduce from exact warm targets')
    power_ids=bundle['expected_power_validation_ids']
    if len(power_ids)!=168 or power_ids[:163]!=cold_ids:
        raise ValueError('P-only startup parents/children differ')
    cold_api=rebind.scoring_api(scorer_ref,cold_check)
    power_api=rebind.scoring_api(scorer_ref,bundle['current_gold_check'])
    api=copy(cold_api)
    def arguments(registry,ids):
        if registry!=cold_registry or ids!=cold_ids:
            raise ValueError('outer functional inputs changed from original163')
        reader.finish()
    def metric_identity(metric):
        if (type(metric)is not dict or metric.get('format')!='chip-ppa-metrics-v2' or
                metric.get('power_validation_registry')!=power_registry_ref or
                metric.get('power_warm_target_manifest')!=warm_manifest_ref or
                metric.get('F_scoring_registry')!=cold_registry_ref or
                metric.get('F_scoring_case_count')!=163 or
                metric.get('power_validation_case_count')!=168):
            raise ValueError('ordinary metric lacks its distinct F163/P-warm bindings')
    def validate_power_functional_plan(plan,functional_workload_evidence,
            expected_functional_case_ids,configuration_id=None):
        arguments(functional_workload_evidence,expected_functional_case_ids)
        return power_api.validate_power_functional_plan(plan,portfolio,power_ids,configuration_id)
    def validate_power_functional_binding(plan,metrics,functional_workload_evidence,
            expected_functional_case_ids,configuration_id=None):
        arguments(functional_workload_evidence,expected_functional_case_ids)
        return power_api.validate_power_functional_binding(plan,metrics,portfolio,power_ids,configuration_id)
    def validate_power_functional_evidence(plan,evidence,functional_workload_evidence,
            expected_functional_case_ids):
        arguments(functional_workload_evidence,expected_functional_case_ids)
        return power_api.validate_power_functional_evidence(plan,evidence,portfolio,power_ids)
    def validate_metrics(metrics,expected_functional_binding,workload_plan,reference=False,
            functional_workload_evidence=None,expected_functional_case_ids=None,configuration_id=None):
        arguments(functional_workload_evidence,expected_functional_case_ids)
        metric_identity(metrics)
        return power_api.validate_metrics(metrics,expected_functional_binding,workload_plan,reference,
            portfolio,power_ids,configuration_id)
    def combine(functional_score,candidate_metrics=None,reference_metrics=None,policy=None,
            expected_functional_binding=None,reference_functional_binding=None,
            workload_plan=None,functional_workload_evidence=None,expected_functional_case_ids=None):
        if functional_score!=1:
            # Exact original partial-F numerical branch; no P/AD is executed.
            return cold_api.combine_score(functional_score=functional_score,policy=policy)
        arguments(functional_workload_evidence,expected_functional_case_ids)
        metric_identity(candidate_metrics);metric_identity(reference_metrics)
        return power_api.combine_score(functional_score,candidate_metrics,reference_metrics,policy,
            expected_functional_binding,reference_functional_binding,workload_plan,portfolio,power_ids)
    api.validate_power_functional_plan=validate_power_functional_plan
    api.validate_power_functional_binding=validate_power_functional_binding
    api.validate_power_functional_evidence=validate_power_functional_evidence
    api.validate_metrics=validate_metrics
    api.combine_score=combine
    api.power_warm_metric_bindings=deepcopy(dict(power_validation_registry=power_registry_ref,
        power_warm_target_manifest=warm_manifest_ref,F_scoring_registry=cold_registry_ref,
        F_scoring_case_count=163,power_validation_case_count=168))
    return api
