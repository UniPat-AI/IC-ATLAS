"""Private read-only binding of an actual event producer to original F input.

No simulation or power arithmetic. The original comparator is replayed only
against the retained actual output, through its strict recorded transport.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

EVENT_SOURCES={
 '7aa594c4869e9fc88497a96caa6b7793ab1a70b5be18a0d616af6b2177c3f702',
 '7f61f0166ce7dc972673e0ccf45053ee0ec40b1e29a1df8b21e59818a21713aa',
 '4dabb1861ae675c8680c89c8658f1eb884ef10a9cc0400e8b65da187f23c530a',
 '973b9e030d04c7935595e382bf422eee5b9560349eb491a57f7564373c9e51ad'}
ALIGNMENT_SOURCE='22e72debf012b367262f1639498c37679f1b67615a6bab1b7550eb3a3b5e516d'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):h.update(block)
    return h.hexdigest()


def checked(ref):
    path=Path(ref['path']).resolve(strict=True)
    if sha(path)!=ref['sha256']:raise ValueError('actual retained event artifact changed: '+str(path))
    return path


def load(ref,name):
    path=checked(ref);s=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(s);s.loader.exec_module(module);return module


def validate_event_execution_argv(reader,execution,binding,*,event_runtime_sha=None):
    """Same role/file rules as the qualified cycle composer, plus v2 hold."""
    def require(value,reason):
        if not value:raise ValueError(reason)
    if event_runtime_sha not in EVENT_SOURCES:raise ValueError('actual qualified event source must select the execution protocol')
    last=execution.get('original_final_time_fs')
    require(type(last)is int and last>=0,'actual original final event time missing')
    if event_runtime_sha=='7aa594c4869e9fc88497a96caa6b7793ab1a70b5be18a0d616af6b2177c3f702':
        require(not any(key in execution for key in ('requested_finish_time_fs','actual_finish_time_fs','post_event_hold_fs')),'v1 actual event source cannot produce v2 finish/hold metadata')
    else:
        require(all(key in execution for key in ('requested_finish_time_fs','actual_finish_time_fs','post_event_hold_fs')),'v2 actual finish metadata absent')
        requested=execution['requested_finish_time_fs'];actual=execution['actual_finish_time_fs'];held=execution['post_event_hold_fs']
        require(requested is None or type(requested)is int and requested>=last,'invalid requested v2 finish time')
        require(type(actual)is int and actual==(last if requested is None else requested),'v2 actual finish differs from requested protocol hold')
        require(type(held)is int and held==actual-last,'v2 post-event hold differs from actual original event end')
        stdout=Path(execution['cwd'])/'case-replay.stdout'
        require(stdout.is_file() and sha(stdout)==execution['stdout_sha256'],'actual event finish stdout changed')
        markers=[line for line in stdout.read_text().splitlines() if line.startswith('ACTUAL_FINISH_FS ')]
        require(markers==['ACTUAL_FINISH_FS '+str(actual)],'actual event finish timestamp marker differs')
    argv,cwd=execution.get('argv'),execution.get('cwd')
    require(type(argv)is list and argv and all(type(x)is str and x and '\x00'not in x for x in argv),'actual event runtime argv missing')
    require(type(cwd)is str and Path(cwd).is_absolute(),'actual event cwd missing')
    def resolved(value):
        path=Path(value);return(path if path.is_absolute()else Path(cwd)/path).resolve(strict=True)
    compilation=reader.doc(binding['compiler_receipt']);steps=compilation.get('steps',[compilation])
    require(len(steps)==1 and len(steps[0].get('tools',[]))==2,'unsupported actual event compile tool-role schema')
    step=steps[0];compiler=Path(step['argv'][0])
    if not compiler.is_absolute():compiler=Path(step['cwd'])/compiler
    require(compiler.resolve(strict=True)==reader.path(step['tools'][0]),'event compiler role differs')
    require(resolved(argv[0])==reader.path(step['tools'][1]),'actual event executable is not pinned vvp role')
    plugin=reader.path(execution['plugin'])
    require(argv[1:3]==['-n','-M'] and resolved(argv[3])==plugin.parent and argv[4:6]==['-m',plugin.stem],'actual event plugin/options differ')
    require(any(reader.path(ref)==plugin for ref in step['runtime_dependencies']),'event plugin not in compile runtime closure')
    require(resolved(argv[6])==reader.path(binding['compiled_model'])==reader.path(execution['compiled_model']),'actual event argv uses another model')
    args=argv[7:];names=['INPUT','OUTPUT']
    if execution.get('requested_finish_time_fs')is not None:names+=['FINISH_TIME_FS']
    names+=['OWN_VCD','OWN_START_FS']
    require(len(args)==len(names) and all(a.startswith('+'+key+'=')for key,a in zip(names,args)),'missing/duplicate/reordered/extra event transport arguments')
    values={key:a.split('=',1)[1]for key,a in zip(names,args)}
    for key,field in [('INPUT','stimulus'),('OUTPUT','output'),('OWN_VCD','vcd')]:
        require(resolved(values[key])==reader.path(execution[field]),'event argv identifies another '+key+' artifact')
    require(type(execution.get('capture_start_fs'))is int and execution['capture_start_fs']>=0 and values['OWN_START_FS']==str(execution['capture_start_fs']),'event capture start differs')
    if 'FINISH_TIME_FS'in values:
        end=execution['requested_finish_time_fs']
        require(type(end)is int and end>=execution['original_final_time_fs'] and values['FINISH_TIME_FS']==str(end),'event finish hold differs')
    require(execution.get('new_physical_tick_added')is False,'event producer added a sample tick')
    return True


class Reader:
    path=staticmethod(checked)
    @staticmethod
    def doc(ref):return json.loads(checked(ref).read_text())


def verify_event_input(execution_ref,binding_ref,provenance,*,power_startup=None):
    """provenance refs come independently from original F registry/config.

    keys: interface, gold, original_case, event_runtime, event_alignment,
    comparator, dependency_sha256. original_case is a separately retained
    original corpus entry, never a trimmed case synthesized from the P plan.
    """
    execution=Reader.doc(execution_ref);binding=Reader.doc(binding_ref)
    if provenance['event_runtime']['sha256']not in EVENT_SOURCES or provenance['event_alignment']['sha256']!=ALIGNMENT_SOURCE:
        raise ValueError('unqualified event source/alignment profile')
    event=load(provenance['event_runtime'],'_direct_original_event_producer')
    alignment=load(provenance['event_alignment'],'_direct_original_event_alignment')
    interface=Reader.doc(provenance['interface']);event.schema(interface)
    original_case=Reader.doc(provenance['original_case']);gold=checked(provenance['gold'])
    if original_case['compressed_sha256']!=provenance['gold']['sha256']:
        raise ValueError('original complete F case does not bind the independent gold')
    if checked(execution['compiled_model'])!=checked(binding['compiled_model']) or checked(execution['compile_receipt'])!=checked(binding['compiler_receipt']):
        raise ValueError('actual event producer compiled model differs from full F')
    # Bind the actual TB packing/first-input/sampling algorithm, not a profile
    # label copied into a producer descriptor.
    fields=execution.get('output_fields')
    expected=event.testbench(interface) if fields is None else event.testbench(interface,fields)
    if power_startup is not None:
        if binding.get('format')!='chip-submitted-netlist-power-binding-v1' or binding.get('power_startup')!=power_startup:
            raise ValueError('P startup is not bound to the actual P compilation')
        startup=Reader.doc(power_startup)
        if startup['transform']!=binding['power_startup_transform'] or startup['event_runtime']!=provenance['event_runtime']:
            raise ValueError('P startup source or transform identity differs')
        transform=load(startup['transform'],'_independent_event_P_startup')
        inventory=Reader.doc(startup['inventory']);checked(startup['policy'])
        events,_=alignment.original_events(gold,original_case,interface)
        selected=transform.select(interface,events,original_case['name'],inventory)
        if selected['id']!=startup['profile_id']:
            raise ValueError('P startup preloads a vector other than the original time-zero first D')
        expected=transform.derive_text(expected,interface,inventory,selected['id'])
        if checked(startup['power_driver']).read_text()!=expected:
            raise ValueError('P startup driver differs from independently regenerated declarations')
    elif binding.get('format')=='chip-submitted-netlist-power-binding-v1':
        raise ValueError('P compilation requires explicit startup provenance')
    tb_sha=hashlib.sha256(expected.encode()).hexdigest()
    compilation=Reader.doc(binding['compiler_receipt'])
    if power_startup is not None and compilation.get('power_startup')!=power_startup:
        raise ValueError('P compiler receipt is detached from its startup transform')
    if not any(row.get('sha256_before')==tb_sha and row.get('sha256_after')==tb_sha and sha(row['path'])==tb_sha for step in compilation.get('steps',[compilation])for row in step['inputs']):
        raise ValueError('actual event compiler consumed another testbench/protocol')
    validate_event_execution_argv(Reader(),execution,binding,event_runtime_sha=provenance['event_runtime']['sha256'])
    for name,digest in provenance['dependency_sha256'].items():
        path=checked(provenance['comparator']).parent/name
        if sha(path)!=digest:raise ValueError('independent original comparator dependency changed')
    result=alignment.compare_recorded(execution_ref,interface,gold,original_case,
        comparator_path=checked(provenance['comparator']),expected_comparator_sha256=provenance['comparator']['sha256'],
        dependency_sha256=provenance['dependency_sha256'],strict=True)
    return dict(format='chip-direct-original-event-input-binding-v1',qualified=True,
        functional_case_id=original_case['name'],samples=result['samples'],
        oracle_defined_bits=result['oracle_defined_bits'],
        events=result['original_D_R_events_consumed'],same_tick_order_checked=True,
        actual_finish_time_fs=execution.get('actual_finish_time_fs',execution['original_final_time_fs']),
        event_runtime_sha256=provenance['event_runtime']['sha256'],
        actual_stimulus=execution['stimulus'],original_reference=provenance['gold'],
        compiled_testbench_sha256=tb_sha,checker_sha256=sha(__file__),
        scope='Exact actual argv/complete original inputs/timestamps/order and retained full oracle output; no new hardware run or numerical power algorithm.')
