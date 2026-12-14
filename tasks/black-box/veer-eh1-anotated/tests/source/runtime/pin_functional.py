"""Private native compilation and fixed whole-pin replay, using the qualified shared runtime.

compile_power_model builds the separate power-capture model (public power-only INIT x->0 rule)."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('whole_pin_comparison', HERE / 'pin_compare.py')
comparison = importlib.util.module_from_spec(spec)
spec.loader.exec_module(comparison)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def artifact(path):
    return {'path': str(Path(path).absolute()), 'sha256': sha(path)}


def save(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def load_target():
    spec = importlib.util.spec_from_file_location('_official_mapped_native_target', HERE/'icarus_target/icarus_target_profile.py')
    target = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(target)
    return target


def compile_model(intake_path, config_path, work, manager, uid=1002, timeout=600):
    work = Path(work)
    work.mkdir()
    os.chown(work, uid, uid)
    intake = json.loads(Path(intake_path).read_text())
    config = json.loads(Path(config_path).read_text())
    require(intake.get('status') == 'accepted' and intake.get('mapping_executed') is False,
            'accepted unchanged netlist graph required')
    accepted = intake['artifacts']['functional.v']
    require(sha(accepted['path']) == accepted['sha256'], 'accepted functional view changed')
    functional = work / 'functional.v'
    shutil.copyfile(accepted['path'], functional)
    functional.chmod(0o444)
    inputs = [functional, Path(config['functional_model']['path']), HERE / 'pin_replay.v']
    before = [sha(path) for path in inputs]
    compiler, simulator = Path('/opt/ppa-cad/bin/iverilog'), Path('/opt/ppa-cad/bin/vvp')
    model = work / 'model.vvp'
    target = load_target()
    argv = target.compile_argv(compiler, ['-g2012', '-gno-specify', '-DTETRAMAX', '-s', 'pin_replay',
            '-o', str(model), *map(str, inputs)])
    actual = manager.run_process(argv, work, timeout, uid=uid, stem='compile')
    require(actual['exit_code'] == 0 and actual['timed_out'] is False and
            actual['cleanup_errors'] == [] and actual['owned_process_tree_reaped'] is True,
            'trusted whole-pin model compilation failed')
    after = [sha(path) for path in inputs]
    require(before == after and sha(functional) == accepted['sha256'],
            'actual compiler input identity changed')
    receipt = dict(actual, format='chip-direct-netlist-functional-compile-v1',
                   inputs_unchanged=True,
                   inputs=[{'path': str(path), 'argv_path': str(path),
                            'sha256_before': a, 'sha256_after': b}
                           for path, a, b in zip(inputs, before, after)],
                   tools=[artifact(compiler), artifact(simulator)],
                   runtime_dependencies=[item for item in config['pinned_files']
                                         if item['path'].startswith('/opt/ppa-cad/')],
                   model=dict(artifact(model), argv_path=str(model)),
                   functional_profile=artifact(HERE/'fixed-cells/simulation.json'),
                   target_profile=target.context_fields(compiler),
                   compiler_profile_dependencies=[artifact(HERE/'icarus_target'/n) for n in ('icarus_target_profile.py','profile.json','vvp.conf')])
    save(work / 'compile-receipt.json', receipt)
    profile = {'format': 'chip-whole-pin-icarus-model-profile-v1',
               'compiler_receipt': artifact(work / 'compile-receipt.json'),
               'driver': artifact(HERE / 'pin_replay.v'),
               'interface': artifact(HERE / 'interface.json'),
               'fixed_cell_model': artifact(inputs[1]),
               'model': artifact(model), 'simulator': artifact(simulator),
               'actual_compiler_uid': uid, 'actual_native_compilation': True,
               'initial_input_value': '0', 'initial_settle_ns': 1,
               'row_step_ns': 25, 'sample': 'after_each_row_step',
               'physical_state_initialization': 'unknown_until_real_pin_events',
               'functional_profile': artifact(HERE/'fixed-cells/simulation.json'),
               'target_profile': target.context_fields(compiler),
               'waveform_scope': 'pin_replay.model',
               'power_receipt_family_admission': 'requires_separate_actual_common_qualification'}
    save(work / 'model-profile.json', profile)
    return model, work / 'compile-receipt.json'


def replay_case(case, model, compilation, work, manager, timeout=300, uid=1002,
                capture=None):
    work = Path(work)
    work.mkdir()
    os.chown(work, uid, uid)
    stimulus, gold = Path(case['stimulus']['path']), Path(case['gold']['path'])
    require(sha(stimulus) == case['stimulus']['sha256'] and
            sha(gold) == case['gold']['sha256'], 'fixed private case changed')
    output = work / 'observed.bits'
    argv = ['/opt/ppa-cad/bin/vvp', str(model), '+INPUT=' + str(stimulus),
            '+OUTPUT=' + str(output)]
    if capture is not None:
        start, end = capture
        require(type(start) is int and type(end) is int and 0 <= start < end,
                'fixed integer waveform capture window required')
        argv += ['+WAVE=' + str(work / 'wave.vcd'), '+CAPTURE_START=' + str(start),
                 '+CAPTURE_END=' + str(end)]
    actual = manager.run_process(argv, work, timeout, uid=uid, stem='native')
    require(actual['cleanup_errors'] == [] and actual['owned_process_tree_reaped'] is True,
            'native model cleanup failed')
    require(sha(stimulus) == case['stimulus']['sha256'] and sha(gold) == case['gold']['sha256'],
            'private case changed during native execution')
    common = {'name': case['name'], 'evaluated': True,
              'configuration_id': 'default', 'stimulus': artifact(stimulus),
              'reference': artifact(gold), 'compiled_model': artifact(model),
              'compile_receipt': artifact(compilation),
              'driver': artifact(HERE / 'pin_replay.v'),
              'comparator': artifact(HERE / 'pin_compare.py'), 'actual_execution': actual,
              'canonical_stimulus_sha256': case['canonical_stimulus_sha256'],
              'oracle_gold_sha256': case['gold']['sha256']}
    if actual['timed_out']:
        # This new family has not been admitted to a typed per-case budget classifier.
        # An elapsed timeout flag alone cannot establish a functional verdict.
        raise RuntimeError('native model exceeded its bounded execution time; no functional verdict')
    else:
        require(actual['exit_code'] == 0, 'trusted native model exited unsuccessfully')
        interface = json.loads((HERE / 'interface.json').read_text())
        compared = comparison.compare_files(gold, output, case['samples'], interface['ports'])
        require(compared['defined_bits'] == case['oracle_defined_bits'],
                'reference-defined output bit count changed')
        result = dict(common, **compared, evaluation_status='complete_trace_compared',
                      observed=artifact(output))
        if capture is not None:
            result.update(waveform=artifact(work / 'wave.vcd'),
                          capture_start_ns=capture[0], capture_end_ns=capture[1])
    save(work / 'case-result.json', result)
    return result


POWER_INIT = HERE / 'power_init' / 'power_init.py'


def compile_power_model(intake_path, config_path, work, manager, uid=1002, timeout=600, *,
                        functional_model, functional_receipt, fill='0', seed=20261107):
    """Compile a separately authenticated official UDP P estimate; F is unchanged."""
    work = Path(work)
    work.mkdir()
    os.chown(work, uid, uid)
    intake = json.loads(Path(intake_path).read_text())
    config = json.loads(Path(config_path).read_text())
    require(intake.get('status') == 'accepted' and intake.get('mapping_executed') is False,
            'accepted unchanged netlist graph required')
    accepted = intake['artifacts']['functional.v']
    require(sha(accepted['path']) == accepted['sha256'], 'accepted functional view changed')
    spec = importlib.util.spec_from_file_location('official_udp_power_initial_state_rule', POWER_INIT)
    rule = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rule)
    require(sha(POWER_INIT) == '0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8',
            'frozen private official P helper changed')
    view, cells, state = work/'power-functional.v', work/'power-cells.v', work/'power-init.json'
    receipt = rule.write(accepted['path'], config['functional_model']['path'], view, cells, state,
                         fill=fill, seed=seed, catalog_path=config['model_contract']['path'])
    require(receipt == rule.verify(accepted['path'], config['functional_model']['path'], view, cells, state,
                                  fill=fill, seed=seed, catalog_path=config['model_contract']['path']),
            'independent P view/clone verification failed')
    for p in (view,cells,state): p.chmod(0o444)
    functional_receipt = Path(functional_receipt)
    fcompile = json.loads(functional_receipt.read_text())
    require(fcompile['format'] == 'chip-direct-netlist-functional-compile-v1' and
            fcompile['model']['sha256'] == sha(functional_model) and
            any(x['sha256_before'] == accepted['sha256'] for x in fcompile['inputs']),
            'actual F compilation lineage required')
    spec = importlib.util.spec_from_file_location('_P_external_startup', HERE/'power_startup.py')
    startup = importlib.util.module_from_spec(spec); spec.loader.exec_module(startup)
    driver, startup_receipt = work/'power-pin-replay.v', work/'power-startup.json'
    startup.write(HERE/'pin_replay.v', HERE/'interface.json', HERE/'power-startup-policy.json', driver, startup_receipt)
    startup.verify(HERE/'pin_replay.v', HERE/'interface.json', HERE/'power-startup-policy.json', driver, startup_receipt)
    driver.chmod(0o444); startup_receipt.chmod(0o444)
    inputs = [view, Path(config['functional_model']['path']), cells, driver]
    before = [sha(path) for path in inputs]
    compiler, simulator = Path('/opt/ppa-cad/bin/iverilog'), Path('/opt/ppa-cad/bin/vvp')
    target = load_target()
    model = work/'model.vvp'
    argv = target.compile_argv(compiler, ['-g2012','-gno-specify','-DTETRAMAX','-s','pin_replay',
            '-o',str(model),*map(str,inputs)])
    actual = manager.run_process(argv,work,timeout,uid=uid,stem='compile')
    require(actual['exit_code'] == 0 and actual['timed_out'] is False and
            actual['cleanup_errors'] == [] and actual['owned_process_tree_reaped'] is True,
            'trusted official P model compilation failed')
    after = [sha(path) for path in inputs]
    require(before == after and sha(accepted['path']) == accepted['sha256'],
            'actual P inputs or accepted F view changed')
    # Full ordered F argv projection: only F view, output and one extra clone source differ.
    expected = list(fcompile['argv'])
    fi = next(x for x in fcompile['inputs'] if x['sha256_before'] == accepted['sha256'])
    expected[expected.index(fi['argv_path'])] = str(view)
    expected[expected.index('-o')+1] = str(model)
    expected.insert(expected.index(str(HERE/'pin_replay.v')),str(cells))
    expected[expected.index(str(HERE/'pin_replay.v'))] = str(driver)
    require(expected == argv, 'P compilation differs beyond accepted view/output/clone/verified startup driver')
    compiled = dict(actual,format='chip-direct-netlist-power-compile-v1',inputs_unchanged=True,
        inputs=[{'path':str(path),'argv_path':str(path),'sha256_before':a,'sha256_after':b}
                for path,a,b in zip(inputs,before,after)],tools=[artifact(compiler),artifact(simulator)],
        runtime_dependencies=[item for item in config['pinned_files'] if item['path'].startswith('/opt/ppa-cad/')],
        compiler_profile_dependencies=[artifact(HERE/'icarus_target'/n) for n in ('icarus_target_profile.py','profile.json','vvp.conf')],
        model=dict(artifact(model),argv_path=str(model)),functional_profile=artifact(HERE/'fixed-cells/simulation.json'),
        target_profile=target.context_fields(compiler),power_initial_state=artifact(state),power_cells=artifact(cells),
        functional_compile_receipt=artifact(functional_receipt),functional_model=artifact(functional_model))
    compiled.update(power_startup=artifact(startup_receipt), startup_policy=artifact(HERE/'power-startup-policy.json'), startup_transform=artifact(HERE/'power_startup.py'))
    save(work/'compile-receipt.json',compiled)
    profile={'format':'chip-whole-pin-icarus-model-profile-v1',
        'compiler_receipt':artifact(work/'compile-receipt.json'),'driver':artifact(driver),
        'interface':artifact(HERE/'interface.json'),'fixed_cell_model':artifact(inputs[1]),
        'model':artifact(model),'simulator':artifact(simulator),'actual_compiler_uid':uid,
        'actual_native_compilation':True,'initial_input_value':'0','initial_settle_ns':1,
        'row_step_ns':25,'sample':'after_each_row_step',
        'physical_state_initialization':'power_only_official_udp_initial_estimate',
        'functional_profile':artifact(HERE/'fixed-cells/simulation.json'),
        'target_profile':target.context_fields(compiler),'power_initial_state_rule':rule.RULE,
        'power_initial_state':artifact(state),'power_view':artifact(view),'power_cells':artifact(cells),
        'private_catalog':artifact(config['model_contract']['path']),
        'functional_view':{'path':accepted['path'],'sha256':accepted['sha256']},
        'functional_compile_receipt':artifact(functional_receipt),'functional_model':artifact(functional_model),
        'waveform_scope':'pin_replay.model','power_receipt_family_admission':'requires_actual_task_qualification'}
    profile.update(power_startup=artifact(startup_receipt), startup_policy=artifact(HERE/'power-startup-policy.json'), startup_transform=artifact(HERE/'power_startup.py'))
    save(work/'model-profile.json',profile)
    return dict(power_view=view,power_cells=cells,power_initial_state=state,
                reused_functional_compilation=False,model=model,
                compile_receipt=work/'compile-receipt.json',profile=work/'model-profile.json')
