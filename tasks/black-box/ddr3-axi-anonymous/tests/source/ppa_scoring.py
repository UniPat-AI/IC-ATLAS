"""Pure fixed-workload P/A/D scoring. No HDL, EDA, process or file access.

Only trusted measured evidence is accepted. This module never supplies missing
power, activity defaults, functional evidence or candidate-selected windows.
"""
import hashlib
import json
import math
import re


class ScoringError(ValueError):
    pass


class ScoreRepresentationError(ScoringError):
    """Valid measurements whose reciprocal has no finite numeric score."""
    def __init__(self,code,log_cost_ratio=None,log_optimization_score=None):
        self.diagnostic = {'code':code,'log_cost_ratio':log_cost_ratio,
                           'log_optimization_score':log_optimization_score}
        super().__init__(code)


def canonical_sha256(value):
    try:
        raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    except (TypeError, ValueError) as error:
        raise ScoringError('noncanonical evidence: ' + str(error)) from error
    return hashlib.sha256(raw).hexdigest()


def _number(value, name, positive=False):
    if type(value) not in (int, float):
        raise ScoringError(name + ' must be a finite number')
    try:
        finite = math.isfinite(value)
    except OverflowError:
        finite = False
    if not finite or (value <= 0 if positive else value < 0):
        raise ScoringError(name + ' must be finite and ' + ('positive' if positive else 'nonnegative'))
    return value


def _sha256(value, name):
    if type(value) is not str or re.fullmatch('[0-9a-f]{64}', value) is None:
        raise ScoringError('invalid ' + name)
    return value


def _identifier(value, name):
    if type(value) is not str or not value.strip():
        raise ScoringError('missing ' + name)
    return value


def _fixed_ids(values, name, limit=10000):
    if type(values) not in (list, tuple) or not 1 <= len(values) <= limit:
        raise ScoringError('invalid trusted ' + name + ' set')
    if any(type(x) is not str or not x or len(x) > 256 for x in values):
        raise ScoringError('invalid trusted ' + name)
    if len(set(values)) != len(values):
        raise ScoringError('repeated trusted ' + name)
    return sorted(values)


def validate_policy(policy):
    required = {'format','cost_metrics','cost_normalization','optimization_mapping','functional_weight','optimization_weight'}
    if type(policy) is not dict or set(policy) != required or policy.get('format') != 'chip-ppa-policy-v4':
        raise ScoringError('product relative scoring requires exact chip-ppa-policy-v4')
    if policy.get('cost_metrics') != ['power','area','delay']:
        raise ScoringError('all three P/A/D cost metrics are mandatory')
    if policy.get('cost_normalization') != 'product':
        raise ScoringError('normalized P/A/D cost must be a direct product')
    if policy.get('optimization_mapping') != 'unbounded_reciprocal_cost':
        raise ScoringError('only unbounded reciprocal cost is supported')
    for key in ('functional_weight','optimization_weight'):
        if type(policy.get(key)) not in (int,float) or policy[key] != .5:
            raise ScoringError('functional and relative weights must each be .5')
    return policy['optimization_mapping']


FUNCTIONAL_HASH_FIELDS = ('design_sha256', 'hardware_graph_sha256',
    'functional_sim_sha256', 'hardware_sim_binding_sha256',
    'functional_compile_receipt_sha256', 'functional_model_sha256')


AD_HASH_FIELDS = ('mapped_netlist_sha256','mapped_json_sha256','ad_metric_sha256',
    'ad_context_id','ad_library_sha256','ad_constraints_sha256',
    'ad_config_sha256','ad_engine_sha256')
POWER_OWNER_FIELDS = FUNCTIONAL_HASH_FIELDS + ('hardware_graph_format',) + AD_HASH_FIELDS + ('ad_measurement_id',)


def validate_functional_binding(binding):
    if type(binding) is not dict or binding.get('format') != 'chip-ppa-functional-binding-v2':
        raise ScoringError('trusted typed graph / functional simulation binding is required')
    for key in FUNCTIONAL_HASH_FIELDS:
        _sha256(binding.get(key), 'functional ' + key)
    if binding['design_sha256'] != binding['hardware_graph_sha256']:
        raise ScoringError('design input must equal the native hardware graph')
    if binding.get('hardware_graph_format') not in ('rtlil', 'json'):
        raise ScoringError('functional PPA input must be typed native hardware graph')
    return binding


def functional_binding_from_report(report):
    """Extract the exact trusted compiler chain; no design is re-synthesized here."""
    if type(report) is not dict:
        raise ScoringError('functional report must be an object')
    binding = {'format': 'chip-ppa-functional-binding-v2'}
    for key in FUNCTIONAL_HASH_FIELDS:
        binding[key] = report.get('ppa_' + key)
    # Existing trusted report uses ppa_design_sha256 for both graph aliases.
    if binding['hardware_graph_sha256'] is None:
        binding['hardware_graph_sha256'] = binding['design_sha256']
    binding['hardware_graph_format'] = report.get('ppa_hardware_graph_format')
    return validate_functional_binding(binding)


def window_identity(window):
    if type(window) is not dict or set(window) != {'start_tick', 'end_tick', 'time_unit_s'}:
        raise ScoringError('fixed power window must declare start/end ticks and seconds per tick')
    start, end = window['start_tick'], window['end_tick']
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ScoringError('invalid fixed power measurement interval')
    unit = _number(window['time_unit_s'], 'window time_unit_s', True)
    try:
        duration = _number((end-start)*unit, 'window duration', True)
    except OverflowError as error:
        raise ScoringError('power window duration overflow') from error
    return canonical_sha256(window), duration


def validate_power_plan(plan):
    if type(plan) is not dict or plan.get('format') != 'chip-ppa-power-plan-v1':
        raise ScoringError('trusted fixed workload power plan is required')
    for key in ('power_context_id', 'library_sha256', 'constraints_sha256'):
        _sha256(plan.get(key), 'power plan ' + key)
    ids = _fixed_ids(plan.get('expected_case_ids'), 'power case ID')
    rows = plan.get('cases')
    if type(rows) is not list or len(rows) != len(ids):
        raise ScoringError('power plan must include every fixed case')
    by_id = {}
    for row in rows:
        if type(row) is not dict or type(row.get('id')) is not str or row['id'] not in ids or row['id'] in by_id:
            raise ScoringError('power plan has unknown, duplicate or missing case')
        _sha256(row.get('stimulus_sha256'), 'planned stimulus SHA256')
        window_identity(row.get('window'))
        by_id[row['id']] = row
    return by_id, canonical_sha256(plan)


def validate_functional_workload_evidence(evidence,expected_functional_case_ids,
                                           expected_configuration_ids=None):
    """Independent final-F registry, never synthesized from a power plan.

    The entry verifies its raw-file SHA against the trusted functional report.
    IDs describe the complete global F denominator, including multi-config cases.
    """
    expected = _fixed_ids(expected_functional_case_ids,'functional case ID')
    if type(evidence) is not dict or evidence.get('format') != 'chip-ppa-functional-workload-evidence-v1':
        raise ScoringError('independent final functional workload evidence is required')
    if evidence.get('oracle_origin') not in ('reference_rtl','verified_oracle_netlist'):
        raise ScoringError('power gold must originate from the independently qualified oracle')
    origin_key='oracle_netlist_sha256' if evidence.get('oracle_origin')=='verified_oracle_netlist' else 'oracle_rtl_sha256'
    for key in (origin_key,'canonical_stimulus_policy_sha256','oracle_comparator_sha256'):
        _sha256(evidence.get(key),'functional workload ' + key)
    if _fixed_ids(evidence.get('expected_case_ids'),'functional evidence case ID') != expected:
        raise ScoringError('functional evidence differs from the complete fixed F denominator')
    if type(evidence.get('case_count')) is not int or evidence['case_count'] != len(expected):
        raise ScoringError('functional evidence denominator mismatch')
    configurations = validate_configuration_ids(evidence.get('expected_configuration_ids'))
    if expected_configuration_ids is not None and configurations != validate_configuration_ids(expected_configuration_ids):
        raise ScoringError('functional evidence differs from fixed configuration set')
    retired = evidence.get('retired_case_ids')
    if type(retired) is not list or any(type(x) is not str or not x for x in retired) or len(set(retired)) != len(retired):
        raise ScoringError('trusted retired functional case IDs are required')
    if set(retired) & set(expected):
        raise ScoringError('retired functional case cannot enter the active F denominator')
    rows = evidence.get('cases')
    if type(rows) is not list or len(rows) != len(expected):
        raise ScoringError('complete functional case registry is required')
    by_id,configuration_seen,canonical_seen = {},set(),set()
    for row in rows:
        if type(row) is not dict or type(row.get('functional_case_id')) is not str or row['functional_case_id'] not in expected or row['functional_case_id'] in by_id:
            raise ScoringError('functional registry has missing, duplicate or unknown case ID')
        config_id = row.get('configuration_id')
        if type(config_id) is not str or config_id not in configurations:
            raise ScoringError('functional case configuration differs from fixed set')
        configuration_seen.add(config_id)
        for key in ('canonical_stimulus_sha256','oracle_gold_sha256'):
            _sha256(row.get(key),'functional case ' + key)
        canonical_key = (config_id,row['canonical_stimulus_sha256'])
        if canonical_key in canonical_seen:
            raise ScoringError('active functional cases must have unique canonical input per configuration')
        canonical_seen.add(canonical_key)
        if type(row.get('samples')) is not int or row['samples'] <= 0:
            raise ScoringError('functional case must declare its complete sample count')
        if type(row.get('oracle_defined_bits')) is not int or row['oracle_defined_bits'] < 0:
            raise ScoringError('invalid oracle-defined bit count')
        if row.get('case_kind') not in ('original','startup_prefixed'):
            raise ScoringError('trusted functional case provenance is required')
        if row['case_kind'] == 'original' and row.get('startup_prefix') is not None:
            raise ScoringError('original functional case cannot claim a hidden startup prefix')
        by_id[row['functional_case_id']] = row
    if configuration_seen != set(configurations):
        raise ScoringError('each fixed configuration must have an F-graded case')
    for row in rows:
        if row['case_kind'] != 'startup_prefixed':
            continue
        prefix = row.get('startup_prefix')
        if type(prefix) is not dict or type(prefix.get('parent_functional_case_id')) is not str:
            raise ScoringError('startup prefix must retain its original functional parent')
        parent = by_id.get(prefix['parent_functional_case_id'])
        if parent is None or parent['case_kind'] != 'original' or parent['configuration_id'] != row['configuration_id']:
            raise ScoringError('startup original parent must remain active in the same configuration')
        _sha256(prefix.get('prefix_canonical_sha256'),'frontdoor startup prefix SHA256')
        if type(prefix.get('prefix_event_count')) is not int or prefix['prefix_event_count'] <= 0:
            raise ScoringError('startup prefix must contain actual frontdoor input events')
    return by_id,configurations


def functional_workload_evidence_from_report(report,evidence,expected_functional_case_ids,
        source_sha256,case_name_key='name',case_pass_key='passed',expected_configuration_ids=None):
    """Bind independently loaded registry bytes to the actual trusted F report."""
    if type(report) is not dict or report.get('ppa_functional_workload_evidence_sha256') != _sha256(source_sha256,'functional evidence source SHA256'):
        raise ScoringError('functional report does not bind the independent final registry file')
    rows,_ = validate_functional_workload_evidence(evidence,expected_functional_case_ids,
                                                  expected_configuration_ids)
    cases = report.get('cases')
    if type(cases) is not list or len(cases) != len(rows):
        raise ScoringError('functional report must evaluate the entire registry denominator')
    names = []
    for row in cases:
        if type(row) is not dict or type(row.get(case_name_key)) is not str or row.get(case_pass_key) is not True:
            raise ScoringError('power workload requires actual passing whole functional cases')
        if 'evaluated' in row and row['evaluated'] is not True:
            raise ScoringError('unevaluated functional case cannot qualify for power')
        names.append(row[case_name_key])
    if len(set(names)) != len(rows) or set(names) != set(rows):
        raise ScoringError('functional result IDs differ from the independent final registry')
    return evidence


def validate_real_power_preparation(row,fcase,evidence):
    """An explicit supplemental P run retains the complete F parent and denominator."""
    prep=row.get('preparation')
    if prep is None:return None
    if type(prep)is not dict or prep.get('format')!='chip-real-pin-power-preparation-v1':
        raise ScoringError('qualified real-input preparation is required')
    if prep.get('rule')!='public-pin-reset-writes-v1' or prep.get('functional_case_id')!=fcase['functional_case_id']:
        raise ScoringError('prepared power run differs from its original F parent')
    prefix=prep.get('prefix_samples')
    if type(prefix)is not int or prefix<0 or prep.get('samples')!=fcase['samples']+prefix:
        raise ScoringError('prepared run must retain every original sample after its explicit prefix')
    if type(prep.get('defined_bits'))is not int or prep['defined_bits']<fcase['oracle_defined_bits']:
        raise ScoringError('prepared complete target lost original defined output bits')
    for key in ('raw_stimulus_sha256','oracle_gold_sha256','prefix_stimulus_sha256','parent_raw_stimulus_sha256','source_qualification_sha256','qualification_sha256'):
        _sha256(prep.get(key),'prepared power '+key)
    if prep['qualification_sha256']!=evidence['oracle_comparator_sha256'] or prep.get('source_defined_subset_checked')is not True:
        raise ScoringError('prepared target is not qualified under the unchanged source/gate comparison')
    if prep.get('parent_known_values_retained')is not True or prep.get('parent_host_input_suffix_exact')is not True:
        raise ScoringError('prepared run must retain original host inputs and all original known comparisons')
    if prep.get('initial_state_override')is not False or prep.get('external_storage_override')is not False:
        raise ScoringError('power preparation must use real public input operations')
    if row['stimulus_sha256']!=prep['raw_stimulus_sha256']:
        raise ScoringError('complete prepared stimulus is not bound to the power measurement')
    if prefix==0 and (prep['samples']!=fcase['samples']or prep['oracle_gold_sha256']!=fcase['oracle_gold_sha256']):
        raise ScoringError('unprefixed power case differs from its original functional target')
    parent_window=prep.get('parent_window_ns');window=prep.get('window_ns')
    if (type(parent_window)is not list or len(parent_window)!=2 or type(window)is not list or len(window)!=2
            or window!=[x+prefix*10 for x in parent_window]
            or row['window']!={'start_tick':window[0],'end_tick':window[1],'time_unit_s':1e-9}):
        raise ScoringError('prepared window must retain its original length and exact cycle offset')
    return prep


def validate_power_functional_plan(plan,functional_workload_evidence,
        expected_functional_case_ids,configuration_id=None):
    """Preflight complete power inputs against independently F-graded inputs."""
    planned,_ = validate_power_plan(plan)
    functional,configurations = validate_functional_workload_evidence(
        functional_workload_evidence,expected_functional_case_ids)
    if configuration_id is None:
        configuration_id = plan.get('configuration_id')
    if configuration_id not in configurations or plan.get('configuration_id') != configuration_id:
        raise ScoringError('power plan configuration differs from F registry')
    if plan.get('functional_workload_sha256') != canonical_sha256(functional_workload_evidence):
        raise ScoringError('power plan does not bind the independent final F registry')
    seen = set()
    for row in planned.values():
        fid = row.get('functional_case_id')
        if type(fid) is not str or fid not in functional:
            raise ScoringError('power case must bind an active case in the fixed F denominator')
        window_sha256,_ = window_identity(row['window'])
        window_key = (fid,window_sha256)
        if window_key in seen:
            raise ScoringError('duplicate power window for the same functional case')
        seen.add(window_key)
        fcase = functional[fid]
        if fcase['configuration_id'] != configuration_id:
            raise ScoringError('power case belongs to another functional configuration')
        if row.get('canonical_stimulus_sha256') != fcase['canonical_stimulus_sha256']:
            raise ScoringError('power input differs from complete canonical F case input')
        if row.get('oracle_gold_sha256') != fcase['oracle_gold_sha256']:
            raise ScoringError('power case oracle gold differs from independently F-graded gold')
        if fcase['oracle_defined_bits'] <= 0:
            raise ScoringError('power workload must have oracle-defined output bits to validate')
        validate_real_power_preparation(row,fcase,functional_workload_evidence)
    return {power_id:functional[row['functional_case_id']] for power_id,row in planned.items()}


def validate_power_functional_binding(plan,metrics,functional_workload_evidence,
        expected_functional_case_ids,configuration_id=None):
    if type(metrics) is not dict:
        raise ScoringError('actual own-mapped power metrics are required')
    _sha256(metrics.get('mapped_netlist_sha256'),'actual own-mapped power graph SHA256')
    linked = validate_power_functional_plan(plan,functional_workload_evidence,
        expected_functional_case_ids,configuration_id)
    planned,_ = validate_power_plan(plan)
    evidence = metrics.get('power_evidence') if type(metrics) is dict else None
    cases = evidence.get('cases') if type(evidence) is dict else None
    if type(cases) is not list or len(cases) != len(planned):
        raise ScoringError('actual power output evidence must cover every F-linked input')
    seen = set()
    for row in cases:
        if type(row) is not dict or type(row.get('id')) is not str or row['id'] not in planned or row['id'] in seen:
            raise ScoringError('invalid actual power output case identity')
        seen.add(row['id'])
        fcase = linked[row['id']]
        _sha256(row.get('vcd_sha256'),'actual power VCD SHA256')
        receipt = row.get('oracle_output_validation')
        if type(receipt) is not dict or receipt.get('format') != 'chip-ppa-power-oracle-validation-v1' or receipt.get('kind') != 'oracle_reference_defined':
            raise ScoringError('actual mapped-gate output must be checked against oracle RTL gold')
        for key in ('full_case_completed','passed','cycle_exact'):
            if receipt.get(key) is not True:
                raise ScoringError('power run did not fully pass cycle-exact oracle output validation')
        if receipt.get('functional_case_id') != fcase['functional_case_id'] or receipt.get('canonical_stimulus_sha256') != fcase['canonical_stimulus_sha256']:
            raise ScoringError('power output validation ran another functional case/input')
        if receipt.get('reference_sha256') != fcase['oracle_gold_sha256']:
            raise ScoringError('candidate-own or other gold cannot qualify power activity')
        for key in ('samples','oracle_defined_bits'):
            if type(receipt.get(key)) is not int or receipt[key] != fcase[key]:
                raise ScoringError('power validation did not compare the complete oracle-defined case')
        if receipt.get('canonical_stimulus_policy_sha256') != functional_workload_evidence['canonical_stimulus_policy_sha256']:
            raise ScoringError('power input canonicalization policy differs from trusted F input policy')
        if receipt.get('comparator_sha256') != functional_workload_evidence['oracle_comparator_sha256']:
            raise ScoringError('power output comparator differs from trusted F comparator')
        for key in ('output_trace_sha256','driver_request_sha256','replay_sha256'):
            _sha256(receipt.get(key),'actual power oracle validation ' + key)
        if receipt.get('vcd_sha256') != row.get('vcd_sha256') or receipt.get('mapped_netlist_sha256') != metrics.get('mapped_netlist_sha256'):
            raise ScoringError('oracle validation must cover the same own-mapped run as power VCD')
        prep=planned[row['id']].get('preparation')
        if prep is not None:
            full=row.get('prepared_output_validation')
            if type(full)is not dict or full.get('format')!='chip-real-pin-prepared-power-output-validation-v1':
                raise ScoringError('complete warmup plus parent output validation is required')
            for key in ('passed','full_case_completed','cycle_exact'):
                if full.get(key)is not True:raise ScoringError('prepared power run did not fully pass oracle comparison')
            wanted={'samples':prep['samples'],'oracle_defined_bits':prep['defined_bits'],'stimulus_sha256':prep['raw_stimulus_sha256'],'executed_power_stimulus_sha256':planned[row['id']]['power_stimulus_sha256'],'reference_sha256':prep['oracle_gold_sha256'],'prefix_samples':prep['prefix_samples'],'output_trace_sha256':receipt['output_trace_sha256'],'vcd_sha256':row['vcd_sha256'],'mapped_netlist_sha256':metrics['mapped_netlist_sha256']}
            if any(full.get(k)!=v for k,v in wanted.items()) or receipt.get('output_sample_offset')!=prep['prefix_samples']:
                raise ScoringError('prepared full-run target, warmup or original suffix offset differs')
    return True


def validate_power_functional_evidence(plan,evidence,functional_workload_evidence,
                                       expected_functional_case_ids):
    """Framework post-run adapter; consumes own-mapped evidence, no numeric fork."""
    if type(evidence) is not dict:
        raise ScoringError('actual power evidence is required')
    validate_power_functional_binding(plan,
        {'power_evidence':evidence,'mapped_netlist_sha256':evidence.get('mapped_netlist_sha256')},
        functional_workload_evidence,expected_functional_case_ids)
    return None


def _close(actual, expected, name):
    # This is serialization/float arithmetic tolerance, never functional tolerance.
    # No absolute floor: tiny durations/energies cannot silently compare to zero.
    if not math.isclose(actual, expected, rel_tol=1e-9, abs_tol=0.0):
        raise ScoringError(name + ' differs from complete fixed-workload evidence')


def _validate_power(metrics, plan):
    planned, workload = validate_power_plan(plan)
    if metrics.get('power_status') != 'measured' or metrics.get('power_quality') != 'actual_mapped_gate_vcd':
        raise ScoringError('power must be measured from this design mapped-gate VCD')
    if metrics.get('power_unit') != 'W':
        raise ScoringError('power must use watts')
    for key in ('power_context_id', 'library_sha256', 'constraints_sha256'):
        if metrics.get(key) != plan[key]:
            raise ScoringError('power metric differs from fixed plan ' + key)
    if metrics['ad_library_sha256'] != plan['library_sha256'] or metrics['ad_constraints_sha256'] != plan['constraints_sha256']:
        raise ScoringError('power and A/D must use the same actual library and constraint object')
    if metrics.get('workload_sha256') != workload:
        raise ScoringError('power workload plan binding differs')
    summary = reduce_power_evidence(plan, metrics.get('power_evidence'), metrics)
    declared = metrics.get('power_measurement_ids')
    if type(declared) is not list or any(type(x) is not str for x in declared) or sorted(declared) != sorted(summary['measurement_ids']):
        raise ScoringError('power measurement ID declaration differs from complete evidence')
    _close(metrics['power'], summary['power_w'], 'power')
    return summary


def workload_identity(plan):
    """Digest of the validated plan only, excluding private runner/wrapper paths."""
    return validate_power_plan(plan)[1]


def reduce_power_evidence(plan, evidence, owner):
    """Shared actual-energy reducer for private/public measurement frameworks.

    owner is the measured graph/AD/functional metadata dictionary. Evidence must
    repeat that complete chain, plus case-specific VCD and fixed-plan bindings.
    It returns power in watts; it never invents activity or an absent case.
    """
    planned, workload = validate_power_plan(plan)
    if type(owner) is not dict:
        raise ScoringError('measured graph owner metadata is required')
    validate_functional_binding(dict(owner, format='chip-ppa-functional-binding-v2'))
    for key in AD_HASH_FIELDS:
        _sha256(owner.get(key),'power owner ' + key)
    _identifier(owner.get('ad_measurement_id'),'power owner AD measurement ID')
    if type(evidence) is not dict or evidence.get('format') != 'chip-ppa-power-evidence-v1':
        raise ScoringError('complete actual power evidence is required')
    if evidence.get('default_activity_used') is not False:
        raise ScoringError('default/synthetic activity cannot be scored')
    for key in POWER_OWNER_FIELDS:
        if evidence.get(key) != owner[key]:
            raise ScoringError('power evidence does not bind its own ' + key)
    rows = evidence.get('cases')
    if type(rows) is not list or len(rows) != len(planned):
        raise ScoringError('power evidence must include every planned case')
    seen, measurement_ids, energies, durations = set(), [], [], []
    for row in rows:
        if type(row) is not dict or type(row.get('id')) is not str or row['id'] not in planned or row['id'] in seen:
            raise ScoringError('power evidence has missing, duplicate or unknown case')
        seen.add(row['id'])
        expected = planned[row['id']]
        window_sha, duration = window_identity(expected['window'])
        if row.get('stimulus_sha256') != expected['stimulus_sha256'] or row.get('window_sha256') != window_sha:
            raise ScoringError('power case stimulus/window differs from fixed plan')
        for key in ('mapped_netlist_sha256', 'ad_metric_sha256'):
            if row.get(key) != owner[key]:
                raise ScoringError('case VCD does not bind this measured graph')
        _sha256(row.get('vcd_sha256'), 'actual case VCD SHA256')
        measurement_ids.append(_identifier(row.get('measurement_id'), 'case power measurement ID'))
        actual_duration = _number(row.get('duration_s'), 'case measured duration', True)
        _close(actual_duration, duration, 'case duration')
        energies.append(_number(row.get('energy_j'), 'case energy'))
        durations.append(actual_duration)
    if len(set(measurement_ids)) != len(measurement_ids):
        raise ScoringError('power measurement IDs must be unique per case')
    try:
        energy, duration = math.fsum(energies), math.fsum(durations)
    except OverflowError as error:
        raise ScoringError('power workload aggregate overflow') from error
    _number(energy, 'total measured energy');_number(duration, 'total measured duration', True)
    power = _number(energy/duration, 'complete workload measured power')
    if energy > 0 and power == 0:
        raise ScoringError('positive workload power is below representable numeric range')
    return {'energy_j':energy, 'duration_s':duration, 'case_count':len(planned),
            'power_w':power, 'workload_sha256':workload, 'measurement_ids':measurement_ids}


def validate_metrics(metrics, expected_functional_binding, workload_plan, reference=False,
        functional_workload_evidence=None,expected_functional_case_ids=None,configuration_id=None):
    binding = validate_functional_binding(expected_functional_binding)
    if type(metrics) is not dict or metrics.get('format') != 'chip-ppa-metrics-v2':
        raise ScoringError('complete power-scored metric v2 is required; AD-only is not accepted')
    for key, value in (('status','measured'),('stage','post_synthesis'),
                       ('area_unit','um^2'),('delay_unit','ns')):
        if metrics.get(key) != value:
            raise ScoringError('invalid PPA metric ' + key)
    for key in FUNCTIONAL_HASH_FIELDS + ('hardware_graph_format',):
        if metrics.get(key) != binding[key]:
            raise ScoringError('metric differs from trusted functional ' + key)
    for key in AD_HASH_FIELDS + ('context_id',):
        _sha256(metrics.get(key), 'metric ' + key)
    if metrics['context_id'] != metrics['ad_context_id']:
        raise ScoringError('A/D measurement context aliases differ')
    for key in ('measurement_id','ad_measurement_id'):
        _identifier(metrics.get(key), key)
    for key in ('power','area','delay'):
        _number(metrics.get(key), key, positive=reference)
    validate_power_functional_binding(workload_plan,metrics,functional_workload_evidence,
                                     expected_functional_case_ids,configuration_id)
    summary = _validate_power(metrics, workload_plan)
    return summary


def _ratio(candidate, reference):
    values = ('power','area','delay')
    if any(candidate[key] == 0 for key in values):
        return 0.0, None
    product = math.prod(candidate[key]/reference[key] for key in values)
    if math.isfinite(product) and product > 0:
        # The cost is the direct normalized product; logs cover extremes.
        cost = product
        return cost, math.log(cost)
    log_cost = math.fsum(math.log(candidate[key])-math.log(reference[key]) for key in values)
    maximum = math.log(float.fromhex('0x1.fffffffffffffp1023'))
    return (math.exp(log_cost) if log_cost <= maximum else None), log_cost


def _optimization(cost,log_cost):
    """S=1/C, without clipping, caps or floors. Preserve log evidence."""
    if log_cost is None:
        if cost == 0:
            raise ScoreRepresentationError('zero_cost_unbounded')
        raise ScoreRepresentationError('missing_cost_representation')
    log_score = -log_cost
    if log_score > math.log(float.fromhex('0x1.fffffffffffffp1023')):
        raise ScoreRepresentationError('reciprocal_overflow',log_cost,log_score)
    try:
        score = 1.0/cost if cost is not None and cost > 0 else math.exp(log_score)
    except OverflowError as error:
        raise ScoreRepresentationError('reciprocal_overflow',log_cost,log_score) from error
    if not math.isfinite(score):
        raise ScoreRepresentationError('reciprocal_overflow',log_cost,log_score)
    return score,log_score,score == 0


def _base_result(f, policy, fmt):
    _number(f,'functional_score')
    if f > 1:
        raise ScoringError('functional_score outside [0,1]')
    mapping = validate_policy(policy)
    return {'format':fmt,'functional_score':f,'functional_component':0.5*f,
            'optimization_score':0.0,'optimization_component':0.0,'reward':0.5*f,
            'ppa_status':'skipped_functional_incomplete','optimization_mapping':mapping,
            'cost_normalization':'product',
            'log_optimization_score':None,'optimization_score_underflow':False}


def _finish_relative_result(result,cost,log_cost):
    optimization,log_score,underflow = _optimization(cost,log_cost)
    result.update(optimization_score=optimization,optimization_component=.5*optimization,
                  log_optimization_score=log_score,optimization_score_underflow=underflow,
                  reward=result['functional_component']+.5*optimization,ppa_status='measured')
    return result


def score_numeric_product(functional_score,candidate_values=None,reference_values=None,policy=None):
    """Common numbers-only API; does NOT establish hardware/typed qualification.

    Historical sidecars may preserve their own actual evidence and call this
    exact math without manufacturing official metric-v2 or oracle receipts.
    """
    result = _base_result(functional_score,policy,'chip-ppa-numeric-product-score-v1')
    result.update(evidence_scope='numeric_only_no_hardware_qualification',
                  cost_ratio=None,log_cost_ratio=None)
    if functional_score != 1:
        return result
    for values,reference in ((candidate_values,False),(reference_values,True)):
        if type(values) is not dict:
            raise ScoringError('numeric product values must be an object')
        for key in ('power','area','delay'):
            _number(values.get(key),'numeric '+key,positive=reference)
    cost,log_cost = _ratio(candidate_values,reference_values)
    result.update(cost_ratio=cost,log_cost_ratio=log_cost)
    return _finish_relative_result(result,cost,log_cost)


def _combine_full_pair(candidate_metrics,reference_metrics,policy,
        expected_functional_binding,reference_functional_binding,workload_plan,
        functional_workload_evidence,expected_functional_case_ids,configuration_id,score_relative=True):
    result = _base_result(1,policy,'chip-ppa-score-v4')
    candidate_power = validate_metrics(candidate_metrics,expected_functional_binding,workload_plan,
        functional_workload_evidence=functional_workload_evidence,
        expected_functional_case_ids=expected_functional_case_ids,configuration_id=configuration_id)
    reference_power = validate_metrics(reference_metrics,reference_functional_binding,workload_plan,reference=True,
        functional_workload_evidence=functional_workload_evidence,
        expected_functional_case_ids=expected_functional_case_ids,configuration_id=configuration_id)
    if candidate_metrics['ad_context_id'] != reference_metrics['ad_context_id']:
        raise ScoringError('candidate/reference A/D contexts differ')
    cost,log_cost = _ratio(candidate_metrics,reference_metrics)
    if not score_relative:
        return {'format':'chip-ppa-configuration-cost-v4','ppa_status':'measured',
                'cost_ratio':cost,'log_cost_ratio':log_cost,
                'candidate_metrics':candidate_metrics,'reference_metrics':reference_metrics,
                'candidate_power_summary':candidate_power,'reference_power_summary':reference_power}
    result = score_numeric_product(1,candidate_metrics,reference_metrics,policy)
    result.pop('evidence_scope')
    result.update(format='chip-ppa-score-v4',candidate_metrics=candidate_metrics,
                  reference_metrics=reference_metrics,candidate_power_summary=candidate_power,
                  reference_power_summary=reference_power)
    return result


def combine_score(functional_score,candidate_metrics=None,reference_metrics=None,
        policy=None,expected_functional_binding=None,reference_functional_binding=None,
        workload_plan=None,functional_workload_evidence=None,expected_functional_case_ids=None):
    result = _base_result(functional_score,policy,'chip-ppa-score-v4')
    result.update(cost_ratio=None,log_cost_ratio=None)
    if functional_score != 1:
        return result
    _,configurations = validate_functional_workload_evidence(
        functional_workload_evidence,expected_functional_case_ids)
    if len(configurations) != 1:
        raise ScoringError('single scoring cannot drop F-graded configurations')
    return _combine_full_pair(candidate_metrics,reference_metrics,policy,
        expected_functional_binding,reference_functional_binding,workload_plan,
        functional_workload_evidence,expected_functional_case_ids,configurations[0])


def validate_configuration_ids(ids):
    expected = _fixed_ids(ids,'configuration ID',100)
    if any(re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',x) is None for x in expected):
        raise ScoringError('invalid trusted configuration ID')
    return expected


def configuration_identity(rows):
    records = sorted(({'id':r['id'],'design_sha256':r['design_sha256'],'weight':1} for r in rows),key=lambda r:r['id'])
    return canonical_sha256(records)


def _configuration_rows(container, expected, name):
    if type(container) is not dict or validate_configuration_ids(container.get('expected_config_ids')) != expected:
        raise ScoringError(name + ' declaration differs from fixed configuration set')
    rows = container.get('configurations')
    if type(rows) is not list or len(rows) != len(expected):
        raise ScoringError(name + ' must include every configuration')
    by_id = {}
    for row in rows:
        if type(row) is not dict or type(row.get('id')) is not str or row['id'] not in expected or row['id'] in by_id:
            raise ScoringError(name + ' has missing, duplicate or unknown configuration')
        if type(row.get('weight')) is not int or row['weight'] != 1:
            raise ScoringError(name + ' weights must be fixed at integer one')
        _sha256(row.get('design_sha256'),'configuration graph SHA256')
        by_id[row['id']] = row
    return by_id


def validate_configuration_manifest(manifest, expected_config_ids, expected_design_sha256=None):
    expected = validate_configuration_ids(expected_config_ids)
    if type(manifest) is not dict or manifest.get('format') != 'chip-ppa-design-manifest-v1' or manifest.get('aggregation') != 'equal_weight_mean_ratios':
        raise ScoringError('complete fixed configuration manifest is required')
    rows = _configuration_rows(manifest,expected,'manifest')
    for row in rows.values():
        _identifier(row.get('netlist_path'),'configuration native graph path')
    identity = configuration_identity(rows.values())
    if manifest.get('aggregate_design_sha256') != identity:
        raise ScoringError('manifest aggregate identity differs')
    if expected_design_sha256 is not None and identity != _sha256(expected_design_sha256,'functional aggregate SHA256'):
        raise ScoringError('manifest differs from functional aggregate')
    return rows,identity


def _configuration_bundle(bundle,expected,rows,identity):
    if type(bundle) is not dict or bundle.get('format') != 'chip-ppa-configuration-metrics-v2' or bundle.get('status') != 'measured':
        raise ScoringError('complete three-metric configuration bundle is required')
    if bundle.get('aggregation') != 'equal_weight_mean_ratios' or bundle.get('design_sha256') != identity:
        raise ScoringError('configuration aggregation/binding differs')
    _sha256(bundle.get('design_manifest_sha256'),'configuration manifest file SHA256')
    if type(bundle.get('configuration_count')) is not int or bundle['configuration_count'] != len(expected):
        raise ScoringError('configuration metric denominator mismatch')
    if any(bundle.get(k) is not None for k in ('power','area','delay')):
        raise ScoringError('no aggregate physical P/A/D scalar may be claimed')
    measured = _configuration_rows(bundle,expected,'metrics bundle')
    for key,row in measured.items():
        if type(row.get('exit_code')) is not int or row['exit_code'] != 0:
            raise ScoringError('configuration measurement failed')
        if row['design_sha256'] != rows[key]['design_sha256']:
            raise ScoringError('configuration metric wrapper graph differs')
    return measured


def validate_configuration_metrics(bundle,manifest,expected_config_ids,
        functional_bindings,workload_plans,reference=False,
        functional_workload_evidence=None,expected_functional_case_ids=None):
    ids = validate_configuration_ids(expected_config_ids)
    rows,identity = validate_configuration_manifest(manifest,ids)
    measured = _configuration_bundle(bundle,ids,rows,identity)
    validate_functional_workload_evidence(functional_workload_evidence,expected_functional_case_ids,ids)
    for mapping,name in ((functional_bindings,'functional bindings'),(workload_plans,'workload plans')):
        if type(mapping) is not dict or any(type(k) is not str for k in mapping) or sorted(mapping) != ids:
            raise ScoringError('complete exact configuration ' + name + ' are required')
    for config_id in ids:
        binding = validate_functional_binding(functional_bindings[config_id])
        if binding['design_sha256'] != rows[config_id]['design_sha256']:
            raise ScoringError('configuration functional graph differs from manifest')
        validate_metrics(measured[config_id].get('metrics'),binding,
                         workload_plans[config_id],reference=reference,
                         functional_workload_evidence=functional_workload_evidence,
                         expected_functional_case_ids=expected_functional_case_ids,configuration_id=config_id)
    return measured


def combine_configuration_score(functional_score,candidate_metrics=None,reference_metrics=None,
        policy=None,expected_design_sha256=None,expected_config_ids=None,
        functional_manifest=None,reference_manifest=None,
        expected_functional_bindings=None,reference_functional_bindings=None,workload_plans=None,
        functional_workload_evidence=None,expected_functional_case_ids=None):
    result = _base_result(functional_score,policy,'chip-ppa-configuration-score-v4')
    ids = validate_configuration_ids(expected_config_ids)
    result.update(aggregation='equal_weight_mean_ratios',configuration_count=len(ids),
                  expected_config_ids=ids,aggregate_cost_ratio=None,
                  aggregate_log_cost_ratio=None,configurations=[])
    if functional_score != 1:
        return result
    _sha256(expected_design_sha256,'functional aggregate binding')
    validate_functional_workload_evidence(functional_workload_evidence,expected_functional_case_ids,ids)
    cm,ci = validate_configuration_manifest(functional_manifest,ids,expected_design_sha256)
    rm,ri = validate_configuration_manifest(reference_manifest,ids)
    cb = _configuration_bundle(candidate_metrics,ids,cm,ci)
    rb = _configuration_bundle(reference_metrics,ids,rm,ri)
    for mapping,name in ((expected_functional_bindings,'candidate functional bindings'),
                         (reference_functional_bindings,'reference functional bindings'),
                         (workload_plans,'fixed workload plans')):
        if type(mapping) is not dict or any(type(k) is not str for k in mapping) or sorted(mapping) != ids:
            raise ScoringError('complete exact configuration ' + name + ' are required')
    scored,logs = [],[]
    for key in ids:
        candidate_binding = validate_functional_binding(expected_functional_bindings[key])
        reference_binding = validate_functional_binding(reference_functional_bindings[key])
        if candidate_binding['design_sha256'] != cm[key]['design_sha256'] or reference_binding['design_sha256'] != rm[key]['design_sha256']:
            raise ScoringError('configuration functional native graph differs from manifest')
        one = _combine_full_pair(cb[key].get('metrics'),rb[key].get('metrics'),policy,
                  candidate_binding,reference_binding,workload_plans[key],
                  functional_workload_evidence,expected_functional_case_ids,key,score_relative=False)
        scored.append(dict(one,id=key,weight=1,normalized_weight=1.0/len(ids)))
        if one['log_cost_ratio'] is not None:
            logs.append(one['log_cost_ratio']-math.log(len(ids)))
    cost = None
    if all(row['cost_ratio'] is not None for row in scored):
        try:cost = math.fsum(row['cost_ratio']/len(ids) for row in scored)
        except OverflowError:pass
    # Preserve positive subnormal/underflowed costs in log space; true zero
    # is distinct from a positive reciprocal that exceeds numeric range.
    if cost == 0 and logs:
        cost = None
    if cost is not None:
        log_cost = math.log(cost) if cost > 0 else None
    elif not logs:
        cost,log_cost = 0.0,None
    else:
        largest = max(logs)
        log_cost = largest+math.log(math.fsum(math.exp(x-largest) for x in logs))
        cost = math.exp(log_cost) if log_cost <= math.log(float.fromhex('0x1.fffffffffffffp1023')) else None
    _finish_relative_result(result,cost,log_cost)
    result.update(aggregate_cost_ratio=cost,aggregate_log_cost_ratio=log_cost,
                  configurations=scored,candidate_design_sha256=ci,reference_design_sha256=ri)
    return result
