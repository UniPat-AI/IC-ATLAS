"""Private direct-netlist complete-case functional producer and PPA job writer.

After F=1 the power waveforms follow the public power-only INIT x->0 rule
(power_capture); the F model, replays and report are never changed by it.
"""
import argparse

def _container_memory_bytes(fallback):
    """Container memory limit (cgroup v2 / v1), set by the harness from task.toml; sealed value only as fallback."""
    for _path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            _value = open(_path).read().strip()
        except OSError:
            continue
        if _value.isdigit() and 0 < int(_value) < (1 << 60):
            return int(_value)
    return fallback

from concurrent.futures import ThreadPoolExecutor, as_completed
from decimal import Decimal
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import sys
import threading
import time

from resource_observer import observe_children


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': str(path), 'sha256': sha(path)}


def save(path, value):
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')
    temporary.replace(path)


def checked(item):
    path = Path(item['path'])
    if not path.is_absolute() or sha(path) != item['sha256']:
        raise RuntimeError('trusted grader dependency changed: ' + str(path))
    return path


def module(item, name):
    path = checked(item)
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def whole_windows(plan):
    windows = {}
    for row in plan['cases']:
        unit = Decimal(str(row['window']['time_unit_s'])) / Decimal('1e-15')
        a, b = (Decimal(row['window'][key]) * unit for key in ('start_tick', 'end_tick'))
        if a != a.to_integral_value() or b != b.to_integral_value():
            raise RuntimeError('fixed power window requires unrounded femtosecond boundaries')
        cid = row['functional_case_id']
        if cid in windows and windows[cid] != (int(a), int(b)):
            raise RuntimeError('one functional capture cannot cover inconsistent fixed windows')
        windows[cid] = (int(a), int(b))
    return windows


def failed_case(case, reason):
    return {'name': case['name'], 'passed': False, 'evaluated': False,
            'samples': 0, 'candidate_execution_error': reason}


POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'


class PowerUnavailable(Exception):
    """Candidate power-only replay could not reproduce F; P unavailable, F kept."""


def power_capture(config, full, output, interface, corpus, registry, plan):
    """Separate official UDP P0 view; complete original events and comparisons remain."""
    rule = module(config['power_init'], '_power_initial_state_rule')
    accepted = json.loads((output / 'intake.json').read_text())
    fview = accepted['artifacts']['functional.v']
    proot = output / 'power-capture'
    proot.mkdir(mode=0o755)
    view_path, state_path = proot / 'power-functional.v', proot / 'power-init.json'
    clone_path = proot / 'power-cells.v'
    receipt = rule.write(fview['path'], checked(config['cell_model']), view_path, clone_path, state_path,
        fill='0', seed=20261107, catalog_path=checked(config['power_catalog']))
    if (receipt['rule'] != POWER_INIT_RULE or receipt['scoring_rule_view'] is not True
            or receipt['functional_view_sha256'] != fview['sha256']
            or receipt['power_view_sha256'] != sha(view_path)):
        raise RuntimeError('power-only INIT view differs from its public rule')
    view_path.chmod(0o444)
    state_path.chmod(0o444)
    clone_path.chmod(0o444)
    fbinding_path = output / 'functional-binding.json'
    fbinding = json.loads(fbinding_path.read_text())
    reused = False  # P has its own authenticated compile identity, including empty-clone views.
    binding = {'format': 'chip-submitted-netlist-power-binding-v1', 'mapping_executed': False,
               'intake_receipt': ref(output / 'intake.json'), 'functional_binding': ref(fbinding_path),
               'rule_module': config['power_init'], 'power_view': ref(view_path),
               'power_initial_state': ref(state_path), 'power_cells': ref(clone_path),
               'private_catalog': config['power_catalog'],
               'fixed_cell_model_sha256': fbinding['fixed_cell_model_sha256'],
               'library_sha256': fbinding['library_sha256'], 'reused_functional_compilation': reused}
    startup = module(config['power_startup'], '_power_only_input_startup')
    inventory = json.loads(checked(config['power_startup_inventory']).read_text())
    checked(config['power_startup_policy'])
    case_groups = {}
    capture = whole_windows(plan)
    case_ids = list(dict.fromkeys(row['functional_case_id'] for row in plan['cases']))
    alignment = module(config['event_alignment'], '_power_only_event_alignment')
    by_id = {case['name']: case for case in corpus['cases']}
    # Boundary-replayed external storage responses: x -> 0 in the power stimulus only. The recorded
    # D-event transport is binary (x is not representable), so this is checked to be a no-op per case.
    stim = {'format': 'chip-power-stimulus-storage-response-determinization-v1',
            'external_storage_model': 'boundary_replayed_responses_unchanged',
            'transport': 'recorded_binary_D_events_x_not_representable', 'cases': {}}
    for cid in case_ids:
        events, _ = alignment.original_events(Path(config['hidden_root']) / by_id[cid]['file'], by_id[cid], interface)
        case_groups[cid] = startup.select(interface, events, cid, inventory)['id']
        bits = sum(1 for kind, _, values in events if kind == 'D' for value in values if type(value) is not int)
        if bits:
            raise RuntimeError('non-binary recorded storage response cannot be replayed by this transport')
        fexec = json.loads(checked(full['case_artifacts'][cid]['execution']).read_text())
        stim['cases'][cid] = {'external_storage_determinized_bits': 0, 'power_stimulus_equals_functional_stimulus': True,
                              'functional_stimulus_sha256': fexec['stimulus']['sha256']}
    binding['power_stimulus'] = stim
    event = module(config['event_runtime'], '_power_only_event_replay')
    profiles, bindings = {}, {}
    for group in sorted(set(case_groups.values())):
        profile = observe_children(lambda: startup.compile_model(
                event,config['event_runtime'],config['power_startup_inventory'],config['power_startup_policy'],group,
                view_path, checked(config['cell_model']), interface, proot / ('compilation-' + group[:16]),
                compiler=checked(config['compiler']), vvp=checked(config['vvp']), plugin=config['plugin'],
                cycle_runtime=config['cycle_runtime'], timeout=config['compile_timeout_sec'], uid=1002, extra_power_cells=clone_path),
                'power-compile-' + group[:16], proot)
        binding_path = proot / ('power-binding-' + group[:16] + '.json')
        save(binding_path,dict(binding,compiled_model=profile['model'],compiler_receipt=profile['compile_receipt'],
                              power_startup=profile['power_startup'],power_startup_transform=config['power_startup']))
        profiles[group],bindings[group]=profile,binding_path
    (proot / 'cases').mkdir(mode=0o755)

    def replay(cid):
        case = by_id[cid]
        source = Path(config['hidden_root']) / case['file']
        events, _ = alignment.original_events(source, case, interface)
        group = startup.select(interface, events, cid, inventory)['id']
        profile, binding_path = profiles[group], bindings[group]
        a, b = capture[cid]
        work = proot / 'cases' / ('case-' + hashlib.sha256(cid.encode()).hexdigest()[:16])
        event.run_case(profile, events, work, timeout=config['case_timeout_sec'], uid=1002,
                       capture_start_fs=a, finish_time_fs=max(b, events[-1][1]))
        compared = alignment.compare_recorded(ref(work / 'case-execution.json'), interface,
            source, case, comparator_path=checked(config['comparator']),
            expected_comparator_sha256=registry['oracle_comparator_sha256'],
            dependency_sha256=config['comparator_dependencies'], strict=False)
        save(work / 'alignment.json', compared)
        if compared['case_result'].get('passed') is not True:
            raise PowerUnavailable('power-only replay differs from the oracle-defined gold: ' + cid)
        return cid, {'power_binding': ref(binding_path), 'power_execution': ref(work / 'case-execution.json'),
                     'power_alignment': ref(work / 'alignment.json')}

    jobs = max(1, min(len(case_ids), int(full['actual_case_jobs'])))
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        return dict(pool.map(replay, case_ids))


def write_power_job(config, full, report, output, interface, corpus, registry, plan):
    """Called only AFTER the final functional report bytes have been written."""
    template = json.loads(checked(config['power_job_template']).read_text())
    if template.get('format') != 'chip-direct-netlist-event-production-ppa-job-v1':
        raise RuntimeError('qualified private event PPA job template required')
    by_id = {case['name']: case for case in corpus['cases']}
    descriptors = output / 'power-case-descriptors'
    descriptors.mkdir(exist_ok=False)
    try:
        power = power_capture(config, full, output, interface, corpus, registry, plan)
        power_unavailable = None
    except PowerUnavailable as error:
        power = None
        power_unavailable = {'rule': POWER_INIT_RULE, 'reason': str(error), 'functional_result': ref(report)}
    items = []
    for planned in plan['cases']:
        cid = planned['functional_case_id']
        original = by_id[cid]
        original_path = descriptors / (cid + '.original.json')
        save(original_path, original)
        artifacts = full['case_artifacts'][cid]
        execution = json.loads(checked(artifacts['execution']).read_text())
        provenance = {'interface': config['interface'],
            'gold': ref(Path(config['hidden_root']) / original['file']),
            'original_case': ref(original_path), 'event_runtime': config['event_runtime'],
            'event_alignment': config['event_alignment'], 'comparator': config['comparator'],
            'dependency_sha256': config['comparator_dependencies']}
        path = descriptors / (planned['id'] + '.json')
        case = {'format': 'chip-direct-netlist-event-power-case-v1',
            'power_case_id': planned['id'], 'functional_case_id': cid,
            'execution': artifacts['execution'], 'alignment': artifacts['alignment'],
            'scope': execution['vcd']['scope'], 'window_exact': planned['window'],
            'original_stimulus': config['original_power_stimuli'][planned['id']],
            'testcase_manifest_sha256': config['power_plan']['sha256'],
            'replay_driver_sha256': config['event_runtime']['sha256'],
            'input_provenance': provenance}
        if power is not None:
            case.update(power[cid])
        save(path, case)
        items.append({'id': planned['id'], 'case_record': ref(path), 'input_provenance': provenance})
    template.update(intake=ref(output / 'intake.json'),
        functional_binding=ref(output / 'functional-binding.json'),
        full_functional_result=ref(report),
        expected_functional_case_ids=registry['expected_case_ids'],
        functional_workload_evidence=config['registry'], power_cases=items)
    if power_unavailable is not None:
        template['power_unavailable'] = power_unavailable
    save(output / 'ppa-job.json', template)


def grade(config, submission, output, report):
    started = time.monotonic()
    registry_path = checked(config['registry'])
    registry = json.loads(registry_path.read_text())
    corpus = json.loads(checked(config['corpus']).read_text())
    interface = json.loads(checked(config['interface']).read_text())
    expected = registry['expected_case_ids']
    current = config['current_gold']
    current_gold = module(current['module'], '_common_current_verified_netlist_gold')
    gold_check = current_gold.validate_current(
        producer_path=checked(current['producer']), gold_root=config['hidden_root'],
        historical_registry_path=registry_path, expected_case_ids=expected,
        expected_producer_binding=current['expected_producer_binding'])
    # Exact byte/knownness equality permits immutable historical PPA contexts.
    current_gold.validate_same_gold_registry(gold_check, registry_path)
    save(output / 'current-gold-check.json', gold_check)
    current_cases = {row['case_id']: row for row in gold_check['cases']}
    cases = corpus['cases']
    if (not expected or len(expected) != len(set(expected))
            or len(cases) != len(expected) or {case['name'] for case in cases} != set(expected)):
        raise RuntimeError('independent complete original functional identities required')
    for item in config['trusted_files']:
        checked(item)
    snapshotter = module(config['safe_snapshot'], '_common_safe_netlist_snapshot')
    intake = module(config['intake'], '_common_fixed_library_netlist_intake')
    try:
        snapshot = snapshotter.snapshot_netlist(submission, output / 'snapshot',
            reader_uid=1000, timeout_sec=120, limits=config.get('snapshot_limits'))
    except snapshotter.CandidateError as error:
        return {'status': 'candidate_rejected', 'score': 0.0, 'passed': 0,
                'total': len(expected), 'reason': str(error)}
    save(output / 'snapshot.json', snapshot)
    code = intake.intake(checked(config['ad_config']),
        [Path(item['path']) for item in snapshot['files']], output / 'intake',
        output / 'intake.json', source_root=Path(snapshot['source_root']))
    accepted = json.loads((output / 'intake.json').read_text())
    if code == 2 and accepted['status'] == 'candidate_rejected':
        return {'status': 'candidate_rejected', 'score': 0.0, 'passed': 0,
                'total': len(expected), 'reason': accepted['error']}
    if code != 0 or accepted['status'] != 'accepted' or accepted['mapping_executed'] is not False:
        raise RuntimeError('trusted structural intake failed; retain original receipt')
    event = module(config['event_runtime'], '_common_original_event_replay')
    alignment = module(config['event_alignment'], '_common_original_event_alignment')
    binder = module(config['functional_binding'], '_common_actual_compile_binding')
    os.chmod(output / 'intake', 0o755)
    profile = observe_children(lambda: event.compile_model(
        accepted['artifacts']['functional.v']['path'], checked(config['cell_model']), interface,
        output / 'compilation', compiler=checked(config['compiler']), vvp=checked(config['vvp']),
        plugin=config['plugin'], cycle_runtime=config['cycle_runtime'],
        timeout=config['compile_timeout_sec'], uid=1002), 'compile', output)
    bound = binder.bind(output / 'intake.json', output / 'compilation/functional-compile-receipt.json',
                        output / 'functional-binding.json')
    plan = json.loads(checked(config['power_plan']).read_text())
    capture = whole_windows(plan)
    cases = sorted(cases, key=lambda row: row['drives'] + row['samples'], reverse=True)
    results, artifacts = {}, {}
    lock = threading.Lock()
    deadline = started + config['functional_timeout_sec'] - config['cleanup_reserve_sec']

    def one(case):
        cid = case['name']
        work = output / 'cases' / ('case-' + hashlib.sha256(cid.encode()).hexdigest()[:16])
        work.parent.mkdir(exist_ok=True)
        left = deadline - time.monotonic()
        result = None
        if left <= 0:
            raise RuntimeError('trusted complete-verifier functional wall budget exhausted')
        else:
            source = Path(config['hidden_root']) / case['file']
            events, counts = alignment.original_events(source, case, interface)
            a, b = capture.get(cid, (None, None))
            try:
                execution = event.run_case(profile, events, work,
                    timeout=min(config['case_timeout_sec'], left), uid=1002,
                    capture_start_fs=a, finish_time_fs=max(b, events[-1][1]) if b is not None else None)
            except RuntimeError:
                execution_path = work / 'case-execution.json'
                execution = json.loads(execution_path.read_text()) if execution_path.is_file() else {}
                if execution.get('timed_out') is True and execution.get('cleanup_errors') == []:
                    raise RuntimeError('trusted individual replay wall budget exhausted: ' + cid)
                else:
                    raise
            if result is None:
                compared = alignment.compare_recorded(ref(work / 'case-execution.json'), interface,
                    source, case, comparator_path=checked(config['comparator']),
                    expected_comparator_sha256=registry['oracle_comparator_sha256'],
                    dependency_sha256=config['comparator_dependencies'], strict=False)
                save(work / 'alignment.json', compared)
                result = compared['case_result']
                if result['samples'] != case['samples']:
                    raise RuntimeError('trusted whole-case sample coverage changed')
                with lock:
                    artifacts[cid] = {'execution': ref(work / 'case-execution.json'),
                        'alignment': ref(work / 'alignment.json'), 'observed': execution['output'],
                        'vcd': execution.get('vcd'), 'original_source': ref(source),
                        'fixed_power_case': cid in capture}
        with lock:
            result['current_reference'] = current_cases[cid]['gold']
            result['defined_bits'] = current_cases[cid]['defined_bits']
            results[cid] = result
            save(output / 'progress.json', {'complete': len(results), 'total': len(expected),
                'passed': sum(row['passed'] for row in results.values()), 'last_case': cid})

    observe_children(lambda: one(cases[0]), 'longest-case', output)
    sample = json.loads((output / 'longest-case-RSS.json').read_text())
    compile_sample = json.loads((output / 'compile-RSS.json').read_text())
    per_case = max((row['max_observed_kernel_HWM_bytes'] for row in sample['processes']), default=0)
    compile_rss = compile_sample['maximum_observed_child_tree_RSS_bytes']
    if per_case > 0 and compile_rss > 0:
        available = _container_memory_bytes(config['memory_bytes']) / config['memory_headroom_factor'] - compile_rss
        jobs = min(config['functional_workers'], len(cases), math.floor(available / per_case))
        if jobs < 1:
            return {'status': 'candidate_resource_excess', 'score': 0.0, 'passed': 0,
                    'total': len(expected), 'reason': 'actual process RSS exceeds declared memory envelope'}
        fallback = False
    else:
        # A small candidate can finish between samples. This grants no measured
        # parallel-RSS claim; its complete cases continue conservatively in serial.
        jobs, fallback = 1, True
    save(output / 'actual-concurrency.json', {'actual_jobs': jobs,
        'actual_case_kernel_HWM_bytes': per_case, 'actual_compile_tree_RSS_bytes': compile_rss,
        'memory_bytes': _container_memory_bytes(config['memory_bytes']), 'memory_headroom_factor': config['memory_headroom_factor'],
        'configured_max_workers': config['functional_workers'],
        'serial_because_process_finished_before_RSS_sample': fallback})
    with ThreadPoolExecutor(max_workers=jobs) as pool:
        futures = [pool.submit(one, case) for case in cases[1:]]
        for future in as_completed(futures):
            future.result()
    for item in config['trusted_files']:
        checked(item)
    if set(results) != set(expected):
        raise RuntimeError('trusted functional result denominator incomplete')
    passed = sum(row['passed'] for row in results.values())
    full = {'format': 'chip-direct-netlist-full-functional-v1', 'status': 'graded',
        'score': passed / len(expected), 'passed': passed, 'total': len(expected),
        'all_cases_passed': passed == len(expected), 'case_results': results,
        'cases': [results[cid] for cid in expected], 'case_artifacts': artifacts,
        'binding_sha256': bound['binding_sha256'], 'binding_path': bound['binding_path'],
        'ppa_input_path': accepted['artifacts']['hardware.json']['path'],
        'ppa_typed_binding_path': bound['binding_path'],
        'ppa_functional_workload_evidence_sha256': sha(registry_path),
        'quantity_policy': 'report_only', 'inputs_unchanged': True,
        'actual_compiled_model': profile['model'], 'actual_compile_receipt': profile['compile_receipt'],
        'actual_event_profile': config['event_runtime'], 'actual_alignment_profile': config['event_alignment'],
        'actual_task_driver_sha256': sha(Path(__file__)), 'original_functional_registry': config['registry'],
        'all_original_D_R_events_and_same_tick_order_preserved': True,
        'DUT_startup_zero_VPI_used': False, 'original_F_ids_changed': False, 'output_qualification_applied': True,
        'actual_case_jobs': jobs, 'elapsed_seconds': time.monotonic() - started,
        'ppa_job_path': str(output / 'ppa-job.json'), **bound['ppa_fields']}
    full = current_gold.validate_report_targets(full, gold_check)
    save(report, full)
    if passed == len(expected):
        write_power_job(config, full, report, output, interface, corpus, registry, plan)
    return full


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True, type=Path)
    parser.add_argument('--submission', default=Path('/app/submission'), type=Path)
    parser.add_argument('--output', default=Path('/logs/verifier/full-primary'), type=Path)
    args = parser.parse_args()
    started = time.monotonic()
    args.output.mkdir(parents=True, exist_ok=True)
    if any(args.output.iterdir()):
        raise RuntimeError('fresh empty private functional output required')
    report = args.output / 'result.json'
    try:
        config = json.loads(args.config.read_text())
        result = grade(config, args.submission, args.output, report)
    except Exception as error:
        saved = json.loads(report.read_text()) if report.is_file() else None
        if (isinstance(saved, dict) and saved.get('format') == 'chip-direct-netlist-full-functional-v1'
                and saved.get('status') == 'graded' and saved.get('score') == 1):
            # F is final before P-job construction. Preserve those exact bytes
            # and let the shared PPA entry report a missing/invalid job as an
            # infrastructure failure with F=1 retained and no numeric reward.
            save(args.output / 'post-F-PPA-job-error.json', {
                'status': 'unavailable', 'functional_report': ref(report),
                'error': type(error).__name__ + ': ' + str(error),
                'functional_report_rewritten': False})
            result = saved
        else:
            result = {'status': 'infrastructure_error', 'score': None,
                      'error': type(error).__name__ + ': ' + str(error)}
    result['elapsed_seconds'] = time.monotonic() - started
    # Keep the whole-F report's bytes fixed after the PPA job binds them.
    if not report.exists():
        save(report, result)
    print(json.dumps({key: value for key, value in result.items()
                      if key not in ('cases', 'case_results', 'case_artifacts')}))
    return 0 if result['status'] in ('graded', 'candidate_rejected', 'candidate_resource_excess') else 3


if __name__ == '__main__':
    raise SystemExit(main())
