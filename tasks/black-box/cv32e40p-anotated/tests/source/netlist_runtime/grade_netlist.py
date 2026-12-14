"""Private CV glue: common snapshot/intake, original event F, event P job.

No HDL parser, mapper, cell model, comparator or numerical PPA algorithm lives
here. The complete functional report is committed before optional cost metadata.
After F=1 the power waveforms follow the public power-only INIT x->0 rule
(power_capture); the F model, replays and report are never changed by it.
"""
import concurrent.futures
import hashlib
import importlib.util
import json
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return dict(path=str(Path(path).absolute()), sha256=sha(path))


def document(item):
    if sha(item['path']) != item['sha256']:
        raise ValueError('trusted artifact changed: ' + item['path'])
    return json.loads(Path(item['path']).read_text())


def module(item, name):
    if sha(item['path']) != item['sha256']:
        raise ValueError('trusted implementation changed: ' + item['path'])
    spec = importlib.util.spec_from_file_location(name, item['path'])
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def save(path, data):
    path = Path(path)
    with path.open('x') as stream:
        stream.write(json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + '\n')


def rejected(result_path, ids, reason):
    save(result_path, dict(status='candidate_rejected', score=0.0,
         total=len(ids), passed_cases=0, reason=reason, cleanup_errors=[]))


def functional_integrity(full_path, intake_path):
    """Read actual receipt refs before optional retention/canonical callbacks."""
    found, pending = {}, [ref(full_path), ref(intake_path)]
    def visit(value):
        if isinstance(value, dict):
            if isinstance(value.get('path'), str) and isinstance(value.get('sha256'), str):
                pending.append(value)
            for child in value.values():
                visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)
    while pending:
        item = pending.pop()
        path, want = item['path'], item['sha256']
        if path in found:
            if found[path] != want:
                raise ValueError('conflicting actual functional artifact identity')
            continue
        if sha(path) != want:
            raise ValueError('actual functional artifact changed: ' + path)
        found[path] = want
        if Path(path).suffix == '.json':
            visit(json.loads(Path(path).read_text()))
    return found


def optional_metadata(callback, protected):
    """Additional metadata may fail; changing original hardware/F never may."""
    error = None
    value = None
    try:
        value = callback()
    except Exception as caught:
        error = caught
    for path, want in protected.items():
        if sha(path) != want:
            raise ValueError('optional metadata changed original F artifact: ' + path)
    return value, error


def registered_report(full, full_path, registry, registry_ref, rows, owner):
    """Rows come from the independent canonical consumer over actual inputs."""
    expected = registry['expected_case_ids']
    if set(full['case_results']) != set(expected) or set(rows) != set(expected):
        raise ValueError('incomplete independent functional denominator')
    by_id = {row['functional_case_id']: row for row in registry['cases']}
    cases = []
    for cid in expected:
        row = rows[cid]
        if (set(row) != {'canonical_stimulus_sha256', 'configuration_id'}
                or row['canonical_stimulus_sha256'] != by_id[cid]['canonical_stimulus_sha256']
                or row['configuration_id'] != by_id[cid]['configuration_id']):
            raise ValueError('actual recorded input differs from registry: ' + cid)
        cases.append(dict(full['case_results'][cid], **row))
    result = dict(full)
    result.pop('passed', None)  # Harbor aggregate "passed" is an integer, not bool.
    result.update(status='graded', cases=cases, cleanup_errors=[],
        source_full_functional_result=ref(full_path),
        ppa_functional_workload_evidence_sha256=registry_ref['sha256'],
        ppa_canonical_stimulus_policy_sha256=registry['canonical_stimulus_policy_sha256'],
        ppa_oracle_comparator_sha256=registry['oracle_comparator_sha256'],
        ppa_functional_registry_inputs_checked=len(expected),
        full_lifecycle_exact_admission=False,
        canonical_scope='complete recorded D/R input identity; startup/model semantics separately declared')
    result.update(owner['ppa_fields'])
    return result


POWER_INIT_RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'


class PowerUnavailable(Exception):
    """Candidate power-only replay could not reproduce F; P unavailable, F kept."""


def power_capture(cfg, full, intake_path, run_root, root, case_ids):
    """Public power-only native initial-state estimate: power waveforms come from the determinized view.

    No-op determinization (no x-initialized state cell): the verified F compilation and
    its own captures are reused unchanged. Otherwise the power view is compiled with the
    same compiler, fixed cell model, testbench, plugin and UID, and every fixed power case
    is replayed completely on it with the same capture boundary; each replay must again
    reproduce every oracle-defined output bit or P is unavailable (F is kept)."""
    pj, fcfg = cfg['production_job'], cfg['functional_config']
    rule = module(pj['power_init'], '_power_initial_state_rule')
    accepted = json.loads(Path(intake_path).read_text())
    fview = accepted['artifacts']['functional.v']
    adapter = module(pj['power_adapter'], '_power_render_validator')
    adapter.validate_rendered_state_instances(rule, fview['path'], fcfg['cell_model']['path'],
                                             pj['power_catalog']['path'])
    proot = Path(root) / 'power-capture'
    proot.mkdir(mode=0o755)
    view_path, clone_path, state_path = proot / 'power-functional.v', proot / 'power-cells.v', proot / 'power-init.json'
    receipt = rule.write(fview['path'], fcfg['cell_model']['path'], view_path, clone_path, state_path,
                         catalog_path=pj['power_catalog']['path'])
    if (receipt['rule'] != POWER_INIT_RULE or receipt['scoring_rule_view'] is not True
            or receipt['functional_view_sha256'] != fview['sha256']
            or receipt['power_view_sha256'] != sha(view_path)):
        raise RuntimeError('power-only INIT view differs from its public rule')
    view_path.chmod(0o444)
    clone_path.chmod(0o444)
    state_path.chmod(0o444)
    fbinding_path = Path(run_root) / 'submitted-netlist-functional-binding.json'
    fbinding = json.loads(fbinding_path.read_text())
    # P always has its own external declaration startup, even for combinational candidates.
    reused = False
    binding = dict(format='chip-submitted-netlist-power-binding-v2', mapping_executed=False,
                   intake_receipt=ref(intake_path), functional_binding=ref(fbinding_path),
                   rule_module=pj['power_init'], private_catalog=pj['power_catalog'],
                   power_view=ref(view_path), power_cells=ref(clone_path), power_initial_state=ref(state_path),
                   fixed_cell_model_sha256=fbinding['fixed_cell_model_sha256'],
                   library_sha256=fbinding['library_sha256'], reused_functional_compilation=reused)
    binding_path = proot / 'power-binding.json'
    align = module(fcfg['event_alignment'], '_power_only_event_alignment')
    interface = document(fcfg['interface'])
    corpus = document(fcfg['corpus'])
    cases = {row['name']: row for row in corpus['cases']}
    # Boundary-replayed external storage responses: x -> 0 in the power stimulus only. The recorded
    # D-event transport is binary (x is not representable), so this is checked to be a no-op per case.
    stim = dict(format='chip-power-stimulus-storage-response-determinization-v1',
                external_storage_model='boundary_replayed_responses_x_to_0',
                transport='recorded_binary_D_events_x_not_representable', cases={})
    for cid in case_ids:
        events, _ = align.original_events(Path(fcfg['hidden_root']) / cases[cid]['file'], cases[cid], interface)
        bits = sum(1 for kind, _, values in events if kind == 'D' for value in values if type(value) is not int)
        if bits:
            raise RuntimeError('non-binary recorded storage response cannot be replayed by this transport')
        stim['cases'][cid] = dict(external_storage_determinized_bits=0, power_stimulus_equals_functional_stimulus=True,
                                  functional_stimulus_sha256=document(full['case_executions'][cid])['stimulus']['sha256'])
    binding['power_stimulus'] = stim
    if reused:
        if view_path.read_bytes() != Path(fview['path']).read_bytes() or clone_path.read_bytes():
            raise RuntimeError('no-op power view must equal the accepted F view')
        binding.update(compiled_model=fbinding['compiled_model'], compiler_receipt=fbinding['compiler_receipt'])
        save(binding_path, binding)
        return {cid: dict(power_binding=ref(binding_path), power_execution=full['case_executions'][cid],
                          power_alignment=full['case_alignments'][cid]) for cid in case_ids}
    event = module(fcfg['event_runtime'], '_power_only_event_runtime')
    runtime = module(fcfg['process_runtime'], '_power_only_process_runtime')
    hook = module(fcfg['event_manager'], '_power_only_event_manager')
    manager = runtime.RunManager()
    hook.install_event_manager(event, manager, fcfg['event_runtime'], fcfg['process_runtime'])
    try:
        cells = proot / 'fixed-cells.v'
        cells.write_bytes(Path(fcfg['cell_model']['path']).read_bytes())
        cells.chmod(0o644)
        rdir = proot / 'runtime'
        rdir.mkdir(mode=0o755)
        plugin = rdir / 'named_settle.vpi'
        plugin.write_bytes(Path(fcfg['plugin']['path']).read_bytes())
        plugin.chmod(0o644)
        if sha(cells) != fcfg['cell_model']['sha256'] or sha(plugin) != fcfg['plugin']['sha256']:
            raise RuntimeError('fixed cell model/plugin copy differs')
        try:
            library_profile = document(fcfg['functional_library_profile'])
            flags = library_profile['icarus_flags']
            if flags != ['-g2012', '-gno-specify', '-DTETRAMAX'] or library_profile['model_sha256'] != sha(cells):
                raise RuntimeError('power compiler requires the same official functional profile')
            startup = module(pj['startup_transform'], '_P_external_driver_startup')
            startup_text, _ = startup.derive(fcfg['event_runtime']['path'], fcfg['interface']['path'],
                                             pj['startup_policy']['path'])
            original_testbench = event.testbench
            event.testbench = lambda requested_interface: startup_text if requested_interface == interface else None
            try:
                profile = event.compile_model(view_path, cells, interface, proot / 'compilation',
                    compiler=fcfg['compiler']['path'], vvp=fcfg['vvp']['path'], plugin=ref(plugin),
                    cycle_runtime=fcfg['cycle_runtime'], timeout=fcfg['compile_timeout_sec'], uid=fcfg['compiler_uid'],
                    additional_sources=[clone_path],
                    compile_argv_factory=lambda compiler, tail: [str(compiler), *flags, *tail[1:]])
            finally:
                event.testbench = original_testbench
            startup_receipt = proot / 'power-startup.json'
            startup.record(fcfg['event_runtime']['path'], fcfg['interface']['path'], pj['startup_policy']['path'],
                           proot / 'compilation/event-tb.sv', startup_receipt)
            binding.update(startup_transform=pj['startup_transform'], startup_policy=pj['startup_policy'],
                           power_startup=ref(startup_receipt))
        except RuntimeError:
            raise
        binding.update(compiled_model=profile['model'], compiler_receipt=profile['compile_receipt'])
        save(binding_path, binding)
        (proot / 'cases').mkdir(mode=0o755)
        def replay(cid):
            case = cases[cid]
            source = Path(fcfg['hidden_root']) / case['file']
            events, _ = align.original_events(source, case, interface)
            directory = proot / 'cases' / hashlib.sha256(cid.encode()).hexdigest()[:16]
            try:
                event.run_case(profile, events, directory, timeout=fcfg['case_timeout_sec'],
                               uid=fcfg['compiler_uid'], capture_start_fs=fcfg['power_capture_start_fs'][cid])
            except RuntimeError:
                raise
            execution = ref(directory / 'case-execution.json')
            aligned = align.compare_recorded(execution, interface, source, case,
                comparator_path=fcfg['comparator']['path'], expected_comparator_sha256=fcfg['comparator']['sha256'],
                dependency_sha256=fcfg['comparator_dependencies'], strict=False)
            save(directory / 'alignment.json', aligned)
            if aligned['case_result'].get('passed') is not True:
                raise PowerUnavailable('power-only replay differs from the oracle-defined gold: ' + cid)
            return cid, dict(power_binding=ref(binding_path), power_execution=execution,
                             power_alignment=ref(directory / 'alignment.json'))
        jobs = max(1, min(len(case_ids), int(fcfg['replay_jobs'])))
        with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
            rows = dict(pool.map(replay, case_ids))
        return rows
    finally:
        cleanup = manager.cancel_owned(wait=True)
        if cleanup.get('supervisors_remaining'):
            raise RuntimeError('owned power-capture supervisors remain after cleanup')


def write_job(cfg, full_path, registered_path, intake_path, run_root, registry):
    """Create only a trusted job; the common producer owns AD/P and scoring."""
    full = json.loads(full_path.read_text())
    job = dict(cfg['production_job'])
    job.update(format='chip-direct-netlist-event-production-ppa-job-v1',
        intake=ref(intake_path),
        functional_binding=ref(run_root / 'submitted-netlist-functional-binding.json'),
        full_functional_result=ref(full_path),
        registered_functional_result=ref(registered_path),
        expected_functional_case_ids=registry['expected_case_ids'])
    cases = []
    plan_ref = job['source_power_plan'] if cfg.get('baseline_mode') else job['power_plan']
    plan = document(plan_ref)
    planned = plan['cases']
    if isinstance(planned, dict):
        planned = list(planned.values())
    try:
        power = power_capture(cfg, full, intake_path, run_root, Path(cfg['work_root']),
                              [row['functional_case_id'] for row in planned])
    except PowerUnavailable as error:
        power = None
        job['power_unavailable'] = dict(rule=POWER_INIT_RULE, reason=str(error),
                                        functional_result=ref(full_path))
    for row in planned:
        cid = row['functional_case_id']
        case_template = cfg['power_case_templates'][cid]
        case = dict(document(case_template))
        case.update(execution=full['case_executions'][cid],
                    alignment=full['case_alignments'][cid],
                    testcase_manifest_sha256=plan_ref['sha256'])
        case['replay_driver_sha256'] = case['input_provenance']['event_runtime']['sha256']
        if power is not None:
            case.update(power[cid])
        case_path = run_root / ('power-case-' + hashlib.sha256(cid.encode()).hexdigest()[:16] + '.json')
        save(case_path, case)
        cases.append(dict(id=case['power_case_id'], case_record=ref(case_path),
                          input_provenance=case['input_provenance']))
    job['power_cases'] = cases
    return job


def run(config_path):
    cfg = json.loads(Path(config_path).read_text())
    root = Path(cfg['work_root'])
    root.mkdir(mode=0o755, parents=True, exist_ok=False)
    current_gold = module(cfg['current_gold_guard'], '_cv_current_gold_guard')
    current_config = document(cfg['current_gold_config'])
    current_check_path = root / 'current-gold-check.json'
    current_check = current_gold.check(cfg, current_config, current_check_path)
    result_path = Path(cfg['result_path'])
    # Functional selection is independent of optional canonical/PPA metadata.
    ids = cfg['expected_case_ids']
    if not ids or len(ids) != len(set(ids)):
        raise ValueError('invalid independent functional case selector')
    snapshotter = module(cfg['safe_snapshot'], '_cv_safe_snapshot')
    try:
        snapshot = snapshotter.snapshot_netlist(cfg['submission_root'], root / 'snapshot',
                        reader_uid=1000, timeout_sec=120)
    except snapshotter.CandidateError as error:
        rejected(result_path, ids, str(error))
        return 0
    save(root / 'snapshot.json', snapshot)
    intake = module(cfg['intake_engine'], '_cv_structural_intake')
    intake_path = root / 'intake.json'
    code = intake.intake(cfg['intake_config']['path'],
                         [Path(item['path']) for item in snapshot['files']],
                         root / 'intake', intake_path,
                         source_root=Path(snapshot['source_root']))
    if code == 2:
        rejected(result_path, ids, 'structural netlist rejected; see retained intake receipt')
        return 0
    if code != 0 or json.loads(intake_path.read_text()).get('status') != 'accepted':
        raise RuntimeError('trusted netlist intake failed')
    functional_cfg = dict(cfg['functional_config'], accepted_intake=ref(intake_path), expected_case_ids=ids)
    functional_cfg.pop('functional_registry', None)
    functional_cfg_path = root / 'functional-config.json'
    save(functional_cfg_path, functional_cfg)
    functional = module(cfg['functional_runner'], '_cv_full_original_event_F')
    run_root = root / 'functional'
    functional.run(functional_cfg_path, run_root)
    full_path = run_root / 'functional.json'
    full = json.loads(full_path.read_text())
    if not full['all_original_cases_completed'] or full['errors']:
        raise RuntimeError('trusted full functional replay incomplete; no numeric grade')
    # First commit actual F, independent of optional PPA metadata callbacks.
    base = dict(status='graded', score=full['score'], total=len(ids),
        passed_cases=full['passed_cases'], cases=[full['case_results'][cid] for cid in ids],
        source_full_functional_result=ref(full_path), cleanup_errors=[])
    base = current_gold.attach(base, full, cfg, current_config, current_check, ref(current_check_path))
    if full['score'] < 1:
        save(result_path, base)
        return 0
    protected = functional_integrity(full_path, intake_path)
    metadata_state = {}
    def metadata():
        registry = document(cfg['functional_registry'])
        if registry['expected_case_ids'] != ids:
            raise ValueError('canonical registry differs from independent F selector')
        # Consumer is producer-reviewed for the exact original reference and
        # recorded-event contract. No raw-SHA substitute for canonicalization.
        canonical = module(cfg['canonical_consumer'], '_cv_recorded_input_consumer')
        rows = canonical.bind_actual_inputs(cfg, full)
        owner = json.loads((run_root / 'functional-owner.json').read_text())
        registered = registered_report(full, full_path, registry,
                            cfg['functional_registry'], rows, owner)
        registered_path = root / 'registered-functional.json'
        save(registered_path, registered)
        metadata_state['registry'] = registry
        return registered
    registered, error = optional_metadata(metadata, protected)
    if error is not None:
        base['ppa_unavailable'] = type(error).__name__ + ': ' + str(error)
        save(result_path, base)
        return 0
    base = registered
    base = current_gold.attach(base, full, cfg, current_config, current_check, ref(current_check_path))
    # Final F report first. The job may hash it; that report never hashes the job.
    base['ppa_production_job_path'] = cfg['job_path']
    save(result_path, base)
    try:
        job = write_job(cfg, full_path, Path(result_path), intake_path, run_root, metadata_state['registry'])
        save(cfg['job_path'], job)
    except Exception as error:
        save(root / 'ppa-job-unavailable.json', dict(error=type(error).__name__ + ': ' + str(error),
                                                   original_functional_report=ref(result_path)))
    return 0


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', required=True)
    raise SystemExit(run(parser.parse_args().config))
