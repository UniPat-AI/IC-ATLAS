"""P-only compilation using unchanged functional runtime helpers and driver."""
from pathlib import Path
import importlib.util
import json
import os
HERE=Path(__file__).resolve().parent
_spec=importlib.util.spec_from_file_location('_unchanged_whole_pin_functional_helpers',HERE/'pin_functional.py')
_functional=importlib.util.module_from_spec(_spec);_spec.loader.exec_module(_functional)
for _name in ('sha','require','artifact','save','simulation_flags'):
    globals()[_name]=getattr(_functional,_name)
POWER_INIT=HERE/'power_init/power_init.py'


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
    spec=importlib.util.spec_from_file_location('_power_input_startup',HERE/'power_startup.py')
    startup=importlib.util.module_from_spec(spec);spec.loader.exec_module(startup)
    driver,startup_receipt=work/'power-driver.v',work/'power-startup.json'
    startup.write(HERE/'pin_replay.v',HERE/'power-startup-inputs.json',HERE/'power-startup-policy.json',driver,startup_receipt)
    driver.chmod(0o444);startup_receipt.chmod(0o444)
    result={'power_view':view,'power_cells':cells,'power_initial_state':state,
            'power_driver':driver,'power_startup':startup_receipt}
    inputs=[view,Path(config['functional_model']['path']),driver,cells]
    before=[sha(path) for path in inputs]
    compiler,simulator=Path('/opt/ppa-cad/bin/iverilog'),Path('/opt/ppa-cad/bin/vvp');model=work/'model.vvp'
    argv=[str(compiler),'-B','/opt/ppa-cad/lib/ivl',*simulation_flags(config),'-s','pin_replay',
          '-o',str(model),*map(str,inputs)]
    expected=list(fcomp['argv']);expected[expected.index('-o')+1]=str(model)
    expected[expected.index(fcomp['inputs'][0]['argv_path'])]=str(view)
    expected[expected.index(fcomp['inputs'][2]['argv_path'])]=str(driver);expected.append(str(cells))
    require(argv==expected,'P compile must only replace the F view/output and startup driver and add exactly the clone source')
    actual=manager.run_process(argv,work,timeout,uid=uid,stem='compile')
    require(actual['exit_code']==0 and actual['timed_out'] is False and actual['cleanup_errors']==[]
            and actual['owned_process_tree_reaped'] is True,'actual official P compilation failed')
    after=[sha(path) for path in inputs];require(before==after,'P compiler inputs changed')
    compiled=dict(actual,format='chip-direct-netlist-power-compile-v1',inputs_unchanged=True,
        inputs=[{'path':str(path),'argv_path':str(path),'sha256_before':a,'sha256_after':b}
                for path,a,b in zip(inputs,before,after)],tools=[artifact(compiler),artifact(simulator)],
        runtime_dependencies=[item for item in config['pinned_files'] if item['path'].startswith('/opt/ppa-cad/')],
        model=dict(artifact(model),argv_path=str(model)),power_initial_state=artifact(state),
        power_cells=artifact(cells),power_startup=artifact(startup_receipt),functional_model=artifact(fm),functional_compile_receipt=artifact(fr))
    save(work/'compile-receipt.json',compiled)
    profile={'format':'chip-whole-pin-icarus-model-profile-v1','compiler_receipt':artifact(work/'compile-receipt.json'),
        'driver':artifact(driver),'functional_driver':artifact(HERE/'pin_replay.v'),
        'power_startup':artifact(startup_receipt),'interface':artifact(HERE/'interface.json'),
        'fixed_cell_model':artifact(inputs[1]),'functional_profile':config['functional_profile'],
        'model':artifact(model),'simulator':artifact(simulator),'actual_compiler_uid':uid,
        'actual_native_compilation':True,'initial_input_value':'0','initial_settle_ns':1,
        'row_step_ns':25,'sample':'after_each_row_step',
        'physical_state_initialization':'power_only_official_udp_initial_state_estimate_'+fill,
        'power_initial_state_rule':rule.RULE,'power_initial_state':artifact(state),
        'power_view':artifact(view),'power_cells':artifact(cells),'functional_view':accepted,
        'functional_compiled_model':artifact(fm),'functional_compile_receipt':artifact(fr),
        'waveform_scope':'pin_replay.model','power_receipt_family_admission':'requires_actual_common_qualification'}
    save(work/'model-profile.json',profile)
    return dict(result,reused_functional_compilation=False,model=model,
                compile_receipt=work/'compile-receipt.json',profile=work/'model-profile.json')
