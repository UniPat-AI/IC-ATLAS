"""P-only declaration initialization from each original time-zero first D.

The functional event generator and runtime remain unchanged.  P source is
derived from its exact generated testbench and compiled with the same options.
"""
from pathlib import Path
import hashlib
import json

RULE = 'chip-power-event-declaration-startup-v1'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def canonical(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def select(interface, events, case_id, inventory):
    first=events[0]
    if first[0]!='D' or first[1]!=0 or len(first[2])!=len(interface['inputs']):
        raise ValueError('P startup can only promote a complete original time-zero D')
    values=dict(zip(interface['inputs'],first[2]))
    selected=[x for x in inventory['profiles'] if case_id in x['case_ids']]
    if len(selected)!=1 or selected[0]['initial_values']!=values or selected[0]['id']!=canonical(values):
        raise ValueError('original first D differs from its explicit P startup inventory')
    return selected[0]


def derive_text(source, interface, inventory, profile_id):
    if inventory['format']!='chip-power-event-input-inventory-v1' or hashlib.sha256(source.encode()).hexdigest()!=inventory['source_testbench_sha256']:
        raise ValueError('original event testbench differs from explicit P startup source')
    profiles=[x for x in inventory['profiles'] if x['id']==profile_id]
    if len(profiles)!=1:raise ValueError('one explicit P startup profile required')
    values=profiles[0]['initial_values']
    if set(values)!=set(interface['inputs']) or canonical(values)!=profile_id:
        raise ValueError('complete original P input vector required')
    result=source;reverse=[]
    for name,width in interface['inputs'].items():
        value=values[name]
        if type(value)is not int or not 0<=value<2**width:raise ValueError('original binary input required')
        old=f'reg [{width-1}:0] {name};'
        new=old[:-1]+f" = {width}'d{value};"
        if source.count(old+'\n')!=1:raise ValueError('original input declaration is not unique')
        result=result.replace(old+'\n',new+'\n',1);reverse.append((new,old))
    restored=result
    for new,old in reverse:restored=restored.replace(new+'\n',old+'\n',1)
    if restored!=source:raise ValueError('P startup transform edited original event behavior')
    return result


def compile_model(event, event_ref, inventory_ref, policy_ref, profile_id,
                  functional_netlist, cell_model, interface, work, *, compiler, vvp,
                  plugin, cycle_runtime, timeout=180, uid=None, extra_power_cells=None):
    """Actual P compilation; the F compiler's flags, source order and tools persist."""
    event.schema(interface);base=event.runtime(cycle_runtime)
    for ref in (event_ref,inventory_ref,policy_ref):
        if sha(ref['path'])!=ref['sha256']:raise ValueError('P startup dependency changed')
    inventory=json.loads(Path(inventory_ref['path']).read_text())
    if event_ref['sha256']!=inventory['event_runtime_sha256']:
        raise ValueError('P startup must derive from the frozen F event generator')
    source=derive_text(event.testbench(interface),interface,inventory,profile_id)
    work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:base.os.chown(work,uid,uid)
    tb=work/'event-tb.sv';tb.write_text(source);tb.chmod(0o644)
    startup=dict(format=RULE,event_runtime=event_ref,inventory=inventory_ref,policy=policy_ref,
        transform=dict(path=str(Path(__file__).resolve()),sha256=sha(__file__)),profile_id=profile_id,
        source_testbench_sha256=inventory['source_testbench_sha256'],
        power_driver=dict(path=str(tb),sha256=sha(tb)),
        procedural_bytes_preserved=True,all_original_events_and_absolute_times_preserved=True,
        initial_first_D_tick_fs=0,added_clock_cycles=0,internal_state_touched=False)
    startup_path=work/'power-startup.json';base.dump(startup_path,startup)
    sources=[Path(functional_netlist).resolve(),Path(cell_model).resolve(),tb]
    if extra_power_cells is not None:sources.append(Path(extra_power_cells).resolve(strict=True))
    before={str(p):base.sha(p) for p in sources}
    compiler,vvp=Path(compiler).resolve(),Path(vvp).resolve();output=work/'submitted.vvp'
    authority_path=Path(event.__file__).resolve().parent.parent/'model/functional-profile.json'
    authority_sha='ee4a10978cf034b4137d6b4782abf2fac513b626536923286919c5421cf42b4f'
    if base.sha(authority_path)!=authority_sha:raise ValueError('fixed official functional profile changed')
    authority=json.loads(authority_path.read_text());flags=authority['icarus_flags']
    if (flags!=['-g2012','-gno-specify','-DTETRAMAX'] or authority['defines']!=['TETRAMAX']
            or authority['must_be_undefined']!=['NTC','RECREM'] or authority['specify_enabled']is not False
            or authority['sdf_annotation']is not False):raise ValueError('official compiler options changed')
    authority_ref=dict(path=str(authority_path),sha256=authority_sha)
    argv=[str(compiler),*flags,'-s','cp_netlist_events','-o',str(output),*map(str,sources)]
    if base.sha(plugin['path'])!=plugin['sha256']:raise ValueError('named-settle plugin changed')
    receipt=base.run_process(argv,work,timeout,uid=uid,stem='functional-compile')
    receipt.update(format='chip-direct-netlist-functional-compile-v1',
        inputs=[dict(path=str(p),argv_path=str(p),sha256_before=before[str(p)],sha256_after=base.sha(p))for p in sources],
        tools=[dict(path=str(p),sha256=base.sha(p))for p in (compiler,vvp)],
        inputs_unchanged=all(base.sha(p)==before[str(p)]for p in sources),
        runtime_dependencies=[dict(plugin),authority_ref],official_functional_profile=authority_ref,
        official_model_authority_sha256=authority['model_sha256'],power_startup=dict(path=str(startup_path),sha256=sha(startup_path)))
    if output.is_file():receipt['model']=dict(path=str(output),argv_path=str(output),sha256=base.sha(output))
    base.dump(work/'functional-compile-receipt.json',receipt)
    if receipt['exit_code']or receipt['timed_out']or not receipt['inputs_unchanged']or 'model'not in receipt:
        raise RuntimeError('actual P event-model compiler failed')
    profile=dict(format='chip-direct-netlist-event-model-v1',interface=interface,
        input_port_order=list(interface['inputs']),output_port_order=list(interface['outputs']),
        output_fields=event.fields_for(interface),model=receipt['model'],vvp=receipt['tools'][1],plugin=dict(plugin),cycle_runtime=cycle_runtime,
        compile_receipt=dict(path=str(work/'functional-compile-receipt.json'),sha256=base.sha(work/'functional-compile-receipt.json')),
        scope='cp_netlist_events/dut_inst',first_input_policy='first_original_D_installed_at_model_time_zero_then_original_events_unchanged',
        storage_policy='Official four-state cells, P-only original UDP initial estimate; original events preserved',
        official_functional_profile=authority_ref,power_startup=receipt['power_startup'])
    base.dump(work/'model-profile.json',profile)
    return profile
