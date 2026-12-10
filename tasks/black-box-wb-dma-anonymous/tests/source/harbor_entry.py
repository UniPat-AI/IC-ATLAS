"""Private complete-case validation followed by bound post-synthesis PPA scoring."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import signal
import time
from ppa_scoring import (combine_score, combine_configuration_score, validate_policy,
    validate_configuration_ids, validate_configuration_manifest, canonical_sha256,
    validate_functional_binding, functional_binding_from_report, validate_power_plan,
    validate_metrics, validate_configuration_metrics, validate_power_functional_plan,
    functional_workload_evidence_from_report, ScoreRepresentationError)
from runtime_support import (Interrupted, TransportError, canonical, enable_subreaper,
                             load_json, parse_json, read_bytes, remaining, remove_leaf, run_process,
                             save_json, terminal_stderr, write_bytes, new_file)

ZERO_STATUSES = {'candidate_failure', 'candidate_rejected', 'candidate_resource_excess'}
SUCCESS_STATUSES = {'graded', 'completed'}

class PowerUnavailable(RuntimeError):
    """A required P replay failed; retain F without a numeric reward."""


def validate_config(config, root):
    if type(config) is not dict:
        raise TransportError('private entry must be a JSON object')
    report = canonical(config.get('result_path', ''), root)
    if report.name in {'reward.txt', 'reward.json', 'harbor-entry.json', 'grader.stdout', 'grader.stderr', 'ppa.stdout', 'ppa.stderr'}:
        raise TransportError('result conflicts with transport output')
    command = config.get('argv')
    if type(command) is not list or not command or any(type(x) is not str or not x or '\x00' in x for x in command):
        raise TransportError('invalid private grader argv')
    timeout = config.get('timeout_sec')
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 21600:
        raise TransportError('invalid grader deadline')
    total = config.get('expected_cases')
    ids = config.get('case_ids')
    if type(total) is not int or total < 1 or type(ids) is not list or len(ids) != total or any(type(x) is not str or not x for x in ids) or len(set(ids)) != total:
        raise TransportError('invalid fixed case identities')
    zeros = config.get('zero_statuses', sorted(ZERO_STATUSES))
    if type(zeros) is not list or not zeros or any(type(x) is not str or x not in ZERO_STATUSES for x in zeros):
        raise TransportError('invalid candidate zero status policy')
    for key in ('score_key', 'case_name_key', 'case_pass_key'):
        if key in config and (type(config[key]) is not str or not config[key]):
            raise TransportError('invalid verdict key')
    validate_ppa_config(config.get('ppa'), root, report)
    return report


def validate_ppa_config(ppa, root, functional_report):
    if type(ppa) is not dict:
        raise TransportError('missing private PPA configuration')
    validate_policy(ppa.get('policy'))
    command = ppa.get('argv')
    if type(command) is not list or not command or any(type(x) is not str or not x or '\x00' in x for x in command):
        raise TransportError('invalid private PPA argv')
    timeout = ppa.get('timeout_sec')
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or not 0 < timeout <= 21600:
        raise TransportError('invalid PPA deadline')
    multi = 'expected_config_ids' in ppa
    if multi:
        validate_configuration_ids(ppa['expected_config_ids'])
    keys = ('reference_binding_path','functional_workload_evidence_path', 'workload_plans_path' if multi else 'workload_plan_path')
    if multi:
        keys += ('functional_manifest_path', 'reference_manifest_path')
    for key in keys:
        path = canonical(ppa.get(key, ''))
        if key in ('reference_binding_path','reference_manifest_path') and path.is_relative_to(root):
            raise TransportError('trusted reference binding/manifest must be a private input')
    report = canonical(ppa.get('result_path', ''), root)
    reserved = {'reward.txt', 'reward.json', 'harbor-entry.json', 'grader.stdout',
                'grader.stderr', 'ppa.stdout', 'ppa.stderr'}
    if report == functional_report or report.name in reserved:
        raise TransportError('PPA report conflicts with transport output')
    reference = canonical(ppa.get('reference_path', ''))
    if reference == report or reference == functional_report or reference.is_relative_to(root):
        raise TransportError('PPA reference must be a separate private input')


def _source(record, role, path, deadline):
    path = canonical(path)
    raw = read_bytes(path, 8*1024*1024, deadline)
    record.setdefault('scoring_source_paths', {})[role] = str(path)
    record.setdefault('scoring_source_sha256', {})[role] = hashlib.sha256(raw).hexdigest()
    value = parse_json(raw)
    canonical_sha256(value)  # Reject nonfinite JSON numbers before audit serialization.
    return value


def _audit(record, inputs):
    digest = canonical_sha256(inputs)
    record['scoring_inputs'] = json.loads(json.dumps(inputs,allow_nan=False))
    record['scoring_inputs_sha256'] = digest


def measure_and_score(functional_result, config, root, record, overall):
    ppa = config['ppa']
    report = canonical(ppa['result_path'], root)
    try:
        report.lstat()
    except FileNotFoundError:
        pass
    else:
        raise TransportError('stale P/A/D report')
    deadline = min(time.monotonic() + ppa['timeout_sec'], overall - 4)
    inputs = {'functional_score':1.0, 'policy':ppa['policy']}
    _audit(record, inputs)
    multi = 'expected_config_ids' in ppa
    inputs['expected_functional_case_ids'] = config['case_ids']
    registry = _source(record,'functional_workload_evidence',ppa['functional_workload_evidence_path'],deadline)
    functional_workload_evidence_from_report(functional_result,registry,config['case_ids'],
        record['scoring_source_sha256']['functional_workload_evidence'],
        config.get('case_name_key','name'),config.get('case_pass_key','passed'),
        ppa.get('expected_config_ids'))
    inputs['functional_workload_evidence'] = registry
    _audit(record,inputs)
    if multi:
        from ppa_aggregate import validate_manifest
        ids = ppa['expected_config_ids']
        inputs.update(expected_design_sha256=functional_result.get('ppa_design_sha256'),
                      expected_config_ids=ids,
                      expected_functional_bindings=functional_result.get('ppa_functional_bindings'))
        _audit(record, inputs)
        for name in ('functional', 'reference'):
            role = name + '_manifest'
            path = canonical(ppa[role + '_path'])
            data = _source(record, role, path, deadline)
            validate_configuration_manifest(data, ids,
                functional_result.get('ppa_design_sha256') if name == 'functional' else None)
            checked, _, _ = validate_manifest(path, ids)
            if checked != data:
                raise TransportError('configuration manifest changed during validation')
            inputs[role] = data
            _audit(record, inputs)
        inputs['reference_functional_bindings'] = _source(record, 'reference_functional_bindings', ppa['reference_binding_path'], deadline)
        inputs['workload_plans'] = _source(record, 'workload_plans', ppa['workload_plans_path'], deadline)
        for field in ('expected_functional_bindings','reference_functional_bindings','workload_plans'):
            mapping = inputs[field]
            if type(mapping) is not dict or set(mapping) != set(ids):
                raise TransportError('complete fixed configuration ' + field + ' is required')
        for config_id in ids:
            for kind,field in (('functional','expected_functional_bindings'),('reference','reference_functional_bindings')):
                binding = validate_functional_binding(inputs[field][config_id])
                rows = {r['id']:r for r in inputs[kind+'_manifest']['configurations']}
                if binding['design_sha256'] != rows[config_id]['design_sha256']:
                    raise TransportError('functional configuration binding differs from manifest')
            validate_power_plan(inputs['workload_plans'][config_id])
            validate_power_functional_plan(inputs['workload_plans'][config_id],registry,config['case_ids'],config_id)
    else:
        inputs['expected_functional_binding'] = functional_binding_from_report(functional_result)
        _audit(record, inputs)
        inputs['reference_functional_binding'] = _source(record, 'reference_functional_binding', ppa['reference_binding_path'], deadline)
        validate_functional_binding(inputs['reference_functional_binding'])
        inputs['workload_plan'] = _source(record, 'workload_plan', ppa['workload_plan_path'], deadline)
        validate_power_plan(inputs['workload_plan'])
        validate_power_functional_plan(inputs['workload_plan'],registry,config['case_ids'])
    inputs['reference_metrics'] = _source(record, 'reference_metrics', ppa['reference_path'], deadline)
    _audit(record, inputs)
    # A missing/unsupported reference power measurement cannot start a useful
    # candidate run. Use the common pure validator for baseline preflight too.
    if multi:
        validate_configuration_metrics(inputs['reference_metrics'],inputs['reference_manifest'],
            ids,inputs['reference_functional_bindings'],inputs['workload_plans'],reference=True,
            functional_workload_evidence=registry,expected_functional_case_ids=config['case_ids'])
    else:
        validate_metrics(inputs['reference_metrics'], inputs['reference_functional_binding'],
                         inputs['workload_plan'], reference=True,
                         functional_workload_evidence=registry,expected_functional_case_ids=config['case_ids'])
    execution, interrupted = run_process(ppa['argv'], root / 'ppa.stdout',
                                         root / 'ppa.stderr', deadline,
                                         cleanup_deadline=min(deadline+2,overall-2))
    record['ppa_execution'] = execution
    record['cleanup_errors'].extend(execution['cleanup_errors'])
    if interrupted:
        raise interrupted
    if execution.get('error') or execution['timed_out'] or execution['actual_exit_code'] != 0:
        # Preserve an actual failed measurement report for audit if it exists.
        if report.exists():
            try:
                inputs['candidate_metrics'] = _source(record,'candidate_metrics',report,deadline+1)
                _audit(record,inputs)
            except Exception as error:
                record['failed_ppa_report_error'] = repr(error)
        raise TransportError('trusted P/A/D execution failed')
    if execution['cleanup_errors']:
        raise TransportError('owned P/A/D group cleanup failed')
    for name in ('ppa.stdout','ppa.stderr'):
        record[name+'_sha256'] = hashlib.sha256(read_bytes(root/name,8*1024*1024,deadline)).hexdigest()
    inputs['candidate_metrics'] = _source(record,'candidate_metrics',report,deadline)
    _audit(record,inputs)
    remaining(deadline)
    if multi:
        for name in ('functional','reference'):
            metric_name = 'candidate_metrics' if name == 'functional' else 'reference_metrics'
            if inputs[metric_name].get('design_manifest_sha256') != record['scoring_source_sha256'][name+'_manifest']:
                raise TransportError('configuration metrics manifest file binding differs')
        return combine_configuration_score(**inputs)
    return combine_score(**inputs)


def validate_aggregates(result, total, passed):
    for key, expected in (('total', total), ('total_cases', total),
                          ('passed', passed), ('passed_cases', passed)):
        if key in result and (type(result[key]) is not int or result[key] != expected):
            raise TransportError('inconsistent or malformed aggregate: ' + key)


def evaluate(result, config):
    if type(result) is not dict:
        raise TransportError('grader result must be an object')
    for key in ('harness_error', 'infrastructure_failure', 'tool_signal',
                'loader_failure', 'timed_out'):
        if key in result and type(result[key]) is not bool:
            raise TransportError('malformed trusted grader flag: '+key)
        if result.get(key):
            raise TransportError('trusted grader failure field: '+key)
    for key in ('error', 'infrastructure_error'):
        if key in result and result[key] is not None and type(result[key]) is not str:
            raise TransportError('malformed trusted grader error field: '+key)
        if result.get(key):
            raise TransportError('trusted grader failure field: '+key)
    if 'cleanup_errors' in result:
        if type(result['cleanup_errors']) is not list or result['cleanup_errors']:
            raise TransportError('invalid or failed trusted grader cleanup')
    if 'external_signal' in result:
        if result['external_signal'] is not None:
            raise TransportError('invalid or signaled trusted grader execution')
    status = result.get('status')
    if type(status) is not str or status not in ZERO_STATUSES | SUCCESS_STATUSES:
        raise TransportError('trusted-error or unrecognized grader status')
    score = result.get(config.get('score_key', 'score'))
    if type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1:
        raise TransportError('no finite numeric grade')
    cases = result.get('cases')
    if cases is None:
        if score != 0 or status not in config.get('zero_statuses', ZERO_STATUSES):
            raise TransportError('missing complete case results')
        validate_aggregates(result, config['expected_cases'], 0)
        return 0.0
    total = config['expected_cases']
    namekey = config.get('case_name_key', 'name')
    passkey = config.get('case_pass_key', 'passed')
    if type(cases) is not list or len(cases) != total or any(type(c) is not dict for c in cases):
        raise TransportError('case denominator mismatch')
    names = [c.get(namekey) for c in cases]
    if any(type(n) is not str or not n for n in names) or len(set(names)) != total or set(names) != set(config['case_ids']):
        raise TransportError('duplicate/missing/unexpected case identity')
    if any(type(c.get(passkey)) is not bool for c in cases):
        raise TransportError('invalid whole-case verdict')
    if any('evaluated' in c and (type(c['evaluated']) is not bool or
                                ((c[passkey] or status in SUCCESS_STATUSES) and not c['evaluated'])) for c in cases):
        raise TransportError('unevaluated or malformed successful case')
    passed = sum(c[passkey] for c in cases)
    validate_aggregates(result, total, passed)
    fraction = passed / total
    if abs(score - fraction) > 0.000001:
        raise TransportError('score differs from fixed complete-case fraction')
    if status in ZERO_STATUSES and fraction != 0:
        raise TransportError('candidate rejection status conflicts with passing cases')
    return fraction


ENTRY_AUDIT_MAX_BYTES = 64 * 1024 * 1024


def save_entry_audit(path,record,deadline=None,*,max_bytes=ENTRY_AUDIT_MAX_BYTES):
    """Complete compact private audit with an explicit bound, never truncated.

    Only harbor-entry.json gets this limit. Other transport output limits and
    score/context bytes stay unchanged. An incomplete owned file is removed.
    """
    path = Path(path)
    if path.name != 'harbor-entry.json':
        raise TransportError('private audit writer requires harbor-entry.json')
    if type(max_bytes) is not int or not 0 < max_bytes <= ENTRY_AUDIT_MAX_BYTES:
        raise TransportError('invalid private entry audit byte limit')
    handle = None
    created = False
    total = 0
    try:
        handle = new_file(path,deadline)
        created = True
        encoder = json.JSONEncoder(allow_nan=False,separators=(',',':'))
        def emit(fragment):
            nonlocal total
            if deadline is not None:
                remaining(deadline)
            raw = fragment.encode('utf-8')
            if total + len(raw) > max_bytes:
                raise TransportError('private entry audit exceeds byte limit ' + str(max_bytes))
            offset = 0
            while offset < len(raw):
                if deadline is not None:
                    remaining(deadline)
                count = handle.write(raw[offset:offset+65536])
                if type(count) is not int or count <= 0:
                    raise TransportError('private entry audit write made no progress')
                offset += count
            total += len(raw)
        for fragment in encoder.iterencode(record):
            emit(fragment)
        emit('\n')
        handle.close()
        handle = None
        return total
    except BaseException:
        try:
            if handle is not None:
                handle.close()
        finally:
            if created:
                remove_leaf(path)
        raise


def classify_native_undeclared_failure(execution, root, report, config, deadline):
    """Recognize only a trusted healthy native frontend's undeclared-net rejection.

    Preserve every original exit/log. Resource, internal, timeout and cleanup
    failures remain infrastructure failures and never gain a numeric reward.
    """
    if (execution.get('actual_exit_code') != 1 or execution.get('timed_out')
            or execution.get('launch_errno') is not None or execution.get('error')
            or execution.get('external_signal') or execution.get('cleanup_errors')):
        return None
    if config.get('argv') != ['python3', '/opt/chip/verify_netlist.py'] or report.exists():
        return None
    intake = root / 'netlist-intake.json'
    log = root / 'netlist-intake' / 'yosys.log'
    if not intake.is_file() or not log.is_file():
        return None
    native = load_json(intake, deadline=deadline)
    if (native.get('status') != 'infrastructure_error'
            or native.get('error_type') != 'MeasurementError'
            or native.get('error') != 'tool failed (1), see yosys.log'):
        return None
    diagnostic = read_bytes(log, 8 * 1024 * 1024, deadline).decode('utf-8', errors='replace')
    import re
    if re.search(r'bad_alloc|out of memory|Assertion[^\n]*failed|Assert[^\n]*failed|internal error|allocation failed|segmentation fault', diagnostic, re.I):
        return None
    # The submitted filenames are assigned by the trusted snapshot/intake.
    pattern = (r'(?m)^' + re.escape(str(root / 'netlist-intake' / 'submitted'))
               + r'/[0-9]+\.v:[0-9]+:\s*ERROR:\s*'
               + r"(Identifier [^\n]+ is implicitly declared and `default_nettype is set to none\.)$")
    errors = re.findall(pattern, diagnostic)
    if not errors:
        return None
    witness = {'format': 'chip-native-undeclared-rejection-v1',
               'native_error': errors[-1], 'native_tool_exit_code': 1,
               'intake_sha256': hashlib.sha256(read_bytes(intake, deadline=deadline)).hexdigest(),
               'native_log_sha256': hashlib.sha256(read_bytes(log, 8 * 1024 * 1024, deadline)).hexdigest(),
               'original_infrastructure_label_preserved': True,
               'scope': 'Healthy fixed Yosys frontend rejected an undeclared net; no simulation or physical measurement was performed.'}
    save_json(report, {'status': 'candidate_rejected', 'score': 0.0, 'passed': 0,
                      'total': config['expected_cases'], 'reason': errors[-1],
                      'mapping_executed': False, 'candidate_rejection_evidence': witness}, deadline)
    return witness


def main(config_path, log_root=Path('/logs/verifier')):
    started = time.monotonic()
    overall = started + 9.0
    record = {'format': 'chip-packaging-entry-ppa-power-unbounded-product-v5', 'started_at': time.time(),
              'actual_grader_exit_code': None, 'score': None, 'reward': None,
              'functional_score': None, 'optimization_score': None,
              'numeric_reward_emitted': False, 'cleanup_errors': [],
              'external_signal': None, 'launch_errno': None, 'timed_out': False}
    previous = {}
    root = Path(log_root)
    score = None
    def interrupt(signum, frame):
        raise Interrupted(signum)
    try:
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous[signum] = signal.signal(signum, interrupt)
        canonical(root)
        root.mkdir(parents=True, exist_ok=True)
        enable_subreaper()
        for name in ('reward.txt', 'reward.json'):
            remove_leaf(root / name)
        config = _source(record,'entry_config',Path(config_path),started+5)
        report = validate_config(config, root)
        record['scoring_api'] = 'combine_configuration_score' if 'expected_config_ids' in config['ppa'] else 'combine_score'
        grading_deadline = started + config['timeout_sec']
        overall = grading_deadline + config['ppa']['timeout_sec'] + 8.0
        record['timeout_sec'] = config['timeout_sec']
        record['overall_timeout_sec'] = config['timeout_sec'] + config['ppa']['timeout_sec'] + 8.0
        try:
            report.lstat()
        except FileNotFoundError:
            pass
        else:
            raise TransportError('stale grader report')
        execution, interrupted = run_process(config['argv'], root / 'grader.stdout',
                                             root / 'grader.stderr', grading_deadline,
                                             cleanup_deadline=grading_deadline + 2)
        record['grader_execution'] = execution
        record['actual_grader_exit_code'] = execution['actual_exit_code']
        record['launch_errno'] = execution['launch_errno']
        record['timed_out'] = execution['timed_out']
        record['cleanup_errors'].extend(execution['cleanup_errors'])
        if interrupted:
            raise interrupted
        rejection = classify_native_undeclared_failure(execution, root, report, config, grading_deadline)
        if rejection is not None:
            record['candidate_failure_classification'] = rejection
        if rejection is None and (execution.get('error') or execution['timed_out'] or execution['actual_exit_code'] != 0):
            raise TransportError('trusted grader execution failed')
        if execution['cleanup_errors']:
            raise TransportError('owned grader group cleanup failed')
        for name in ('grader.stdout','grader.stderr'):
            record[name+'_sha256']=hashlib.sha256(read_bytes(root/name,8*1024*1024,grading_deadline)).hexdigest()
        raw = read_bytes(report, 4 * 1024 * 1024, grading_deadline)
        record['report_sha256'] = hashlib.sha256(raw).hexdigest()
        record.setdefault('scoring_source_sha256',{})['functional_report'] = record['report_sha256']
        record.setdefault('scoring_source_paths',{})['functional_report'] = str(report)
        result = parse_json(raw)
        remaining(grading_deadline)
        # Validate the ORIGINAL backend functional score against every fixed case
        # before any PPA process runs; never replace the backend score to pass validation.
        functional_score = evaluate(result, config)
        record['functional_score'] = functional_score
        if functional_score == 1:
            unavailable=result.get('power_capture_unavailable')
            if unavailable is not None:
                if type(unavailable)is not dict or unavailable.get('status')!='unavailable' or not isinstance(unavailable.get('reason'),str):
                    raise TransportError('invalid trusted power-unavailable report')
                record['power_unavailable']=unavailable
                raise PowerUnavailable(unavailable['reason'])
            record['ppa_status'] = 'pending'
            scoring = measure_and_score(result, config, root, record, overall)
        else:
            inputs = {'functional_score':functional_score, 'policy':config['ppa']['policy']}
            if 'expected_config_ids' in config['ppa']:
                inputs['expected_config_ids'] = config['ppa']['expected_config_ids']
                _audit(record,inputs)
                scoring = combine_configuration_score(**inputs)
            else:
                _audit(record,inputs)
                scoring = combine_score(**inputs)
        record['scoring'] = scoring
        for key in ('optimization_score', 'functional_component', 'optimization_component', 'ppa_status'):
            record[key] = scoring[key]
        score = scoring['reward']
    except Interrupted as error:
        record['external_signal'] = error.signum
        record['error'] = str(error)
        if record['functional_score'] == 1:
            record['ppa_status'] = 'error'
    except PowerUnavailable as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
        record['ppa_status'] = 'unavailable'
    except ScoreRepresentationError as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
        record['ppa_status'] = 'score_not_representable'
        record['score_diagnostic'] = error.diagnostic
    except Exception as error:
        record['error'] = type(error).__name__ + ': ' + str(error)
        if record['functional_score'] == 1:
            record['ppa_status'] = 'error'
    finally:
        if 'scoring_inputs' in record:
            _audit(record,record['scoring_inputs'])
        for signum in previous:
            signal.signal(signum, signal.SIG_IGN)
        for name in ('reward.txt', 'reward.json'):
            try:
                remove_leaf(root / name)
            except Exception as error:
                record['cleanup_errors'].append(name + ': ' + repr(error))
        if record['cleanup_errors'] or 'error' in record or record['external_signal'] is not None:
            score = None
        try:
            if score is not None:
                write_bytes(root / 'reward.txt', (str(score) + '\n').encode(), overall)
                record['score'] = score
                record['reward'] = score
                record['numeric_reward_emitted'] = True
            record['finished_at'] = time.time()
            raw_exit = record['actual_grader_exit_code']
            code = 0 if record['numeric_reward_emitted'] else 128 + record['external_signal'] if record['external_signal'] else raw_exit if type(raw_exit) is int and 0 < raw_exit < 126 else 1
            record['actual_test_cli_exit'] = code
            save_entry_audit(root / 'harbor-entry.json', record, overall)
        except Exception as error:
            record['score'] = None
            record['reward'] = None
            record['numeric_reward_emitted'] = False
            record['terminal_io_error'] = repr(error)
            code = 1
            for name in ('reward.txt', 'reward.json'):
                try:
                    remove_leaf(root / name)
                except Exception as cleanup:
                    record['cleanup_errors'].append(name + ': ' + repr(cleanup))
            record['actual_test_cli_exit']=code
            terminal_stderr(record)
        for signum, handler in previous.items():
            signal.signal(signum, handler)
    return code


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    raise SystemExit(main(parser.parse_args().config))
