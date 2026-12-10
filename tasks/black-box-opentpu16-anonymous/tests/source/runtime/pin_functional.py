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


def simulation_flags(config):
    ref = config['functional_profile']
    path = Path(ref['path'])
    require(sha(path) == ref['sha256'], 'official functional profile changed')
    profile = json.loads(path.read_text())
    require(profile.get('format') == 'standard-cell-functional-profile-v1'
            and profile.get('model_sha256') == config['functional_model']['sha256']
            and profile.get('liberty_sha256') == config['liberty']['sha256']
            and profile.get('defines') == ['TETRAMAX']
            and profile.get('undefined_macros') == ['NTC', 'RECREM']
            and profile.get('specify_enabled') is False
            and profile.get('sdf_annotation') is False
            and profile.get('icarus_flags') == ['-g2012', '-gno-specify', '-DTETRAMAX'],
            'fixed original official functional profile required')
    return profile['icarus_flags']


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
    argv = [str(compiler), '-B', '/opt/ppa-cad/lib/ivl', *simulation_flags(config), '-s', 'pin_replay',
            '-o', str(model), *map(str, inputs)]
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
                   model=dict(artifact(model), argv_path=str(model)))
    save(work / 'compile-receipt.json', receipt)
    profile = {'format': 'chip-whole-pin-icarus-model-profile-v1',
               'compiler_receipt': artifact(work / 'compile-receipt.json'),
               'driver': artifact(HERE / 'pin_replay.v'),
               'interface': artifact(HERE / 'interface.json'),
               'fixed_cell_model': artifact(inputs[1]),
               'functional_profile': config['functional_profile'],
               'model': artifact(model), 'simulator': artifact(simulator),
               'actual_compiler_uid': uid, 'actual_native_compilation': True,
               'initial_input_value': '0', 'initial_settle_ns': 1,
               'row_step_ns': 25, 'sample': 'after_each_row_step',
               'physical_state_initialization': 'official_unknown_until_real_pin_transactions',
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
    setup = case.get('setup')
    if setup is not None:
        width = json.loads((HERE / 'interface.json').read_text())['input_bits']
        digest = hashlib.sha256()
        counts = []
        for entry in (setup, case['stimulus']):
            rows = 0
            with Path(entry['path']).open('rb') as stream:
                for row in stream:
                    require(len(row) == width + 1 and row.endswith(b'\n')
                            and not set(row[:-1]) - set(b'01xz'), 'complete explicit phase row required')
                    digest.update(row); rows += 1
            counts.append(rows)
        require(counts == [case['setup_rows'], case['samples']]
                and sum(counts) == case['driven_rows']
                and digest.hexdigest() == case['complete_driven_input_sha256']
                == case['canonical_stimulus_sha256'], 'complete setup/body drive identity changed')
    if setup is not None:
        require(sha(setup['path']) == setup['sha256'], 'fixed explicit setup changed')
        argv += ['+SETUP=' + str(Path(setup['path']))]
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
              'oracle_gold_sha256': case['gold']['sha256'],
              'setup': setup, 'setup_rows': case.get('setup_rows', 0),
              'driven_rows': case.get('driven_rows', case['samples']),
              'first_observation_time_ns': case.get('first_observation_time_ns', 26)}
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


def compile_power_model(intake_path, config_path, work, manager, uid=1002, timeout=1200, *,
                        functional_model, functional_receipt, fill='0', seed=0):
    work=Path(work);work.mkdir();os.chown(work,uid,uid)
    intake=json.loads(Path(intake_path).read_text());config=json.loads(Path(config_path).read_text())
    require(intake.get('status')=='accepted' and intake.get('mapping_executed') is False,
            'accepted unchanged physical graph required')
    accepted=intake['artifacts']['functional.v'];require(sha(accepted['path'])==accepted['sha256'],
            'accepted functional source changed')
    fm,fr=Path(functional_model),Path(functional_receipt)
    fcomp=json.loads(fr.read_text());require(fcomp.get('format')=='chip-direct-netlist-functional-compile-v1'
            and fcomp['model']['sha256']==sha(fm), 'independent actual F compilation required')
    spec=importlib.util.spec_from_file_location('official_power_initial_rule',POWER_INIT)
    rule=importlib.util.module_from_spec(spec);spec.loader.exec_module(rule)
    view,cells,state=work/'power-functional.v',work/'power-cells.v',work/'power-init.json'
    receipt=rule.write(accepted['path'],config['functional_model']['path'],view,cells,state,fill=fill,seed=seed)
    require(receipt['rule']==rule.RULE and receipt['scoring_rule_view']==(fill=='0')
            and receipt['functional_view_sha256']==accepted['sha256']
            and receipt['power_view_sha256']==sha(view) and receipt['power_cells_sha256']==sha(cells)
            and receipt['official_model_sha256']==config['functional_model']['sha256']
            and receipt['determinized_via_INIT_Q']==0 and receipt['notifier_assignments']==0
            and receipt['udp_initial_values']==receipt['determinized_state_instances'],
            'official P-only clone source/receipt differs from accepted rule')
    for path in [view,cells,state]:path.chmod(0o444)
    result={'power_view':view,'power_cells':cells,'power_initial_state':state}
    spec = importlib.util.spec_from_file_location('_P_external_startup', HERE/'power_startup.py')
    startup = importlib.util.module_from_spec(spec); spec.loader.exec_module(startup)
    driver, startup_receipt = work/'power-pin-replay.v', work/'power-startup.json'
    startup.write(HERE/'pin_replay.v', HERE/'interface.json', HERE/'power-startup-policy.json', driver, startup_receipt)
    startup.verify(HERE/'pin_replay.v', HERE/'interface.json', HERE/'power-startup-policy.json', driver, startup_receipt)
    driver.chmod(0o444); startup_receipt.chmod(0o444)
    inputs=[view,Path(config['functional_model']['path']),driver,cells]
    before=[sha(path) for path in inputs]
    compiler,simulator=Path('/opt/ppa-cad/bin/iverilog'),Path('/opt/ppa-cad/bin/vvp');model=work/'model.vvp'
    argv=[str(compiler),'-B','/opt/ppa-cad/lib/ivl',*simulation_flags(config),'-s','pin_replay',
          '-o',str(model),*map(str,inputs)]
    expected=list(fcomp['argv']);expected[expected.index('-o')+1]=str(model)
    expected[expected.index(fcomp['inputs'][0]['argv_path'])]=str(view);expected.append(str(cells))
    expected[expected.index(str(HERE/'pin_replay.v'))] = str(driver)
    require(argv==expected,'P compile must only replace F view/output, add clone source and verified startup driver')
    actual=manager.run_process(argv,work,timeout,uid=uid,stem='compile')
    require(actual['exit_code']==0 and actual['timed_out'] is False and actual['cleanup_errors']==[]
            and actual['owned_process_tree_reaped'] is True,'actual official P compilation failed')
    after=[sha(path) for path in inputs];require(before==after,'P compiler inputs changed')
    compiled=dict(actual,format='chip-direct-netlist-power-compile-v1',inputs_unchanged=True,
        inputs=[{'path':str(path),'argv_path':str(path),'sha256_before':a,'sha256_after':b}
                for path,a,b in zip(inputs,before,after)],tools=[artifact(compiler),artifact(simulator)],
        runtime_dependencies=[item for item in config['pinned_files'] if item['path'].startswith('/opt/ppa-cad/')],
        model=dict(artifact(model),argv_path=str(model)),power_initial_state=artifact(state),
        power_cells=artifact(cells),functional_model=artifact(fm),functional_compile_receipt=artifact(fr))
    compiled.update(power_startup=artifact(startup_receipt), startup_policy=artifact(HERE/'power-startup-policy.json'), startup_transform=artifact(HERE/'power_startup.py'))
    save(work/'compile-receipt.json',compiled)
    profile={'format':'chip-whole-pin-icarus-model-profile-v1','compiler_receipt':artifact(work/'compile-receipt.json'),
        'driver':artifact(driver),'interface':artifact(HERE/'interface.json'),
        'fixed_cell_model':artifact(inputs[1]),'functional_profile':config['functional_profile'],
        'model':artifact(model),'simulator':artifact(simulator),'actual_compiler_uid':uid,
        'actual_native_compilation':True,'initial_input_value':'0','initial_settle_ns':1,
        'row_step_ns':25,'sample':'after_each_row_step',
        'physical_state_initialization':'power_only_official_udp_initial_state_estimate_'+fill,
        'power_initial_state_rule':rule.RULE,'power_initial_state':artifact(state),
        'power_view':artifact(view),'power_cells':artifact(cells),'functional_view':accepted,
        'functional_compiled_model':artifact(fm),'functional_compile_receipt':artifact(fr),
        'waveform_scope':'pin_replay.model','power_receipt_family_admission':'requires_actual_common_qualification'}
    profile.update(power_startup=artifact(startup_receipt), startup_policy=artifact(HERE/'power-startup-policy.json'), startup_transform=artifact(HERE/'power_startup.py'))
    save(work/'model-profile.json',profile)
    return dict(result,reused_functional_compilation=False,model=model,
                compile_receipt=work/'compile-receipt.json',profile=work/'model-profile.json')
