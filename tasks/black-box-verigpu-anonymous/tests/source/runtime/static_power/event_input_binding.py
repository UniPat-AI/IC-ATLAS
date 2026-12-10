"""Private read-only binding of an actual event producer to original F input.

No simulation or power arithmetic. The original comparator is replayed only
against the retained actual output, through its strict recorded transport.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

STATIC_SOURCE='6be4b16840b68690cfd8005c939ad7bb44c86bc58d031e46e7c77519439f4074'
STATIC_POLICY='static_first_complete_original_D_before_initial_processes_no_synthetic_drive'
BOUNDED_SOURCE='bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
CODEC_SOURCE='3952dabcef597c90d1e14e9f4ba0b377a958eb8f454a636b2a7ebf07a4dcc542'
PROBE_SOURCE='e16ae779f98b63e9723e0de5b876023be7baaca0be593fc2bea2b707351374ba'
COMPARATOR_SOURCE='67a94a9f1c2a5a4c3cc6e693259be4afc22e4b175cdff798d8b294dc5e1c1f78'

EVENT_SOURCES={STATIC_SOURCE,
 '7aa594c4869e9fc88497a96caa6b7793ab1a70b5be18a0d616af6b2177c3f702',
 '7f61f0166ce7dc972673e0ccf45053ee0ec40b1e29a1df8b21e59818a21713aa'}
ALIGNMENT_SOURCE='18db75cc55eb875de742b227d3a087e0ffe861364d52c843675f8f4356d226c2'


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


def verify_event_input(execution_ref,binding_ref,provenance):
    """provenance refs come independently from original F registry/config.

    keys: interface, gold, original_case, event_runtime, event_alignment,
    comparator, dependency_sha256. original_case is a separately retained
    original corpus entry, never a trimmed case synthesized from the P plan.
    """
    if provenance.get('event_runtime',{}).get('sha256')==STATIC_SOURCE:
        return verify_static_raw(execution_ref,binding_ref,provenance)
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
    tb_sha=hashlib.sha256(expected.encode()).hexdigest()
    compilation=Reader.doc(binding['compiler_receipt'])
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


def verify_static_raw(execution_ref,binding_ref,provenance,*,functional_only=False):
    """RO original raw-source/actual compiled static-event transport bridge.

    functional_only is diagnostic and never grants a P-qualified proof.
    The default requires an actual original own-VCD execution.
    """
    import inspect,sys
    def require(v,why):
        if not v:raise ValueError(why)
    require(type(functional_only)is bool,'diagnostic scope flag must be Boolean')
    require(provenance.get('format')=='chip-static-firstD-raw-event-provenance-v1','explicit original raw-source static event profile required')
    execution=Reader.doc(execution_ref);binding=Reader.doc(binding_ref)
    require(execution.get('format')=='chip-direct-netlist-event-execution-v1' and execution.get('exit_code')==0 and execution.get('timed_out')is False and execution.get('cleanup_errors')==[] and execution.get('inputs_unchanged')is True and execution.get('completed_original_events')is True,'complete successful actual event execution required')
    require(execution.get('first_input_policy')==STATIC_POLICY and execution.get('producer_source_sha256')==STATIC_SOURCE and execution.get('initial_first_pin_installations')==1 and execution.get('static_first_pin_initializations')==1 and execution.get('synthetic_constructor_drive_count')==0 and execution.get('no_state_initialization')is True and execution.get('new_physical_tick_added')is False,'actual static firstD constructor differs')
    require(provenance['event_runtime']['sha256']==STATIC_SOURCE and provenance['codec']['sha256']==CODEC_SOURCE and provenance['comparator']['sha256']==COMPARATOR_SOURCE and provenance['codec_dependency']['sha256']==PROBE_SOURCE,'unqualified original source codec/comparator/runtime')
    event=load(provenance['event_runtime'],'_checked_static_event_producer');profile=Reader.doc(provenance['model_profile']);original_interface=Reader.doc(provenance['interface'])
    require(profile['interface']==original_interface and profile.get('producer_source_sha256')==STATIC_SOURCE and profile.get('first_input_policy')==STATIC_POLICY,'actual static profile/interface differs')
    interface={g:{name:profile['interface'][g][name] for name in profile[g[:-1]+'_port_order']} for g in ('inputs','outputs')};event.schema(interface)
    for group in ('inputs','outputs'):require(len(interface[group])==len(profile['interface'][group]),'duplicate/missing compiled public port')
    require(checked(profile['model'])==checked(binding['compiled_model'])==checked(execution['compiled_model']) and checked(profile['compile_receipt'])==checked(binding['compiler_receipt'])==checked(execution['compile_receipt']),'actual fullF/owncase/profile compiler or model differs')
    for key in ('plugin','vvp'):checked(profile[key])
    require(profile['cycle_runtime']['sha256']=='904b314c07143b69afe4e4aae6d5ec733ae8190ec2b3ac78801a4be9c201ab98' and sha(checked(profile['cycle_runtime']))==profile['cycle_runtime']['sha256'],'compiler runtime support differs')
    require(profile['lifecycle_runtime']['sha256']==BOUNDED_SOURCE and execution['lifecycle_runtime']['sha256']==BOUNDED_SOURCE and sha(checked(profile['lifecycle_runtime']))==BOUNDED_SOURCE and checked(profile['lifecycle_runtime'])==checked(execution['lifecycle_runtime']),'qualified shared lifecycle differs')
    require(execution['output_fields']==profile['output_fields'],'actual output formatter differs')
    tb_sha=hashlib.sha256(event.testbench(interface,profile['output_fields']).encode()).hexdigest();compilation=Reader.doc(binding['compiler_receipt'])
    require(any(row.get('sha256_before')==tb_sha and row.get('sha256_after')==tb_sha and sha(row['path'])==tb_sha for step in compilation.get('steps',[compilation])for row in step['inputs']),'actual compiler consumed another static testbench')
    steps=compilation.get('steps',[compilation]);require(len(steps)==1 and len(steps[0].get('tools',[]))==2,'unsupported actual event compiler tool roles')
    step=steps[0];compiler=Path(step['argv'][0]);compiler=compiler if compiler.is_absolute() else Path(step['cwd'])/compiler
    require(step['argv'][1:4]==['-g2012','-gno-specify','-DTETRAMAX'],'official functional macro/specify profile differs')
    require(compiler.resolve()==checked(step['tools'][0]) and checked(profile['vvp'])==checked(step['tools'][1]),'actual compiler/vvp role differs')
    require(checked(execution['plugin'])==checked(profile['plugin']) and any(checked(ref)==checked(profile['plugin']) for ref in step['runtime_dependencies']),'actual named-settle plugin differs from compile closure')
    # Import only the independently pinned mechanical source decoder and the
    # unchanged original whole-case comparison. Verify real imported bindings.
    codec_path=checked(provenance['codec']);probe_path=checked(provenance['codec_dependency']);comparison_path=checked(provenance['comparator']);require(codec_path.parent==probe_path.parent==comparison_path.parent,'codec dependency directory differs')
    before=list(sys.path)
    try:
        sys.path.insert(0,str(codec_path.parent))
        codec=load(provenance['codec'],'trace_codec')
        require(Path(inspect.getsourcefile(codec.stimulus_rows)).resolve()==probe_path,'codec imported a different original raw decoder')
        # The original comparator imports trace_codec by its ordinary name.
        saved=sys.modules.get('trace_codec');sys.modules['trace_codec']=codec
        try:comparison=load(provenance['comparator'],'_checked_original_static_case_comparison')
        finally:
            if saved is None:sys.modules.pop('trace_codec',None)
            else:sys.modules['trace_codec']=saved
        require(Path(inspect.getsourcefile(comparison.render_original_samples)).resolve()==codec_path,'original comparator imported another formatter')
    finally:sys.path[:]=before
    require(tuple(interface['inputs'])==codec.INPUT_ORDER and tuple(interface['outputs'])==codec.OUTPUT_FIELDS and profile['output_fields']==codec.output_fields(),'original raw-source port/formatter order differs')
    case=Reader.doc(provenance['original_case']);registry=Reader.doc(provenance['original_registry']);matches=[r for r in registry['cases'] if r['name']==case['name']];require(len(matches)==1 and matches[0]==case,'case is not the unchanged independent original registry member')
    raw=checked(provenance['original_stimulus']);gold=checked(provenance['gold']);require(sha(raw)==case['input_sha256'] and sha(gold)==case['expected_sha256'],'independent original case stimulus/gold differs')
    events=list(codec.original_events(raw.read_bytes()));require(events and events[0][0]=='D' and len(events)==case['cycles']*6 and sum(e[0]=='R' for e in events)==case['samples'],'complete original event count differs')
    normalized=Reader.doc(execution['normalized_source_events']);require(normalized.get('format')=='chip-original-normalized-input-events-v1' and normalized['input_port_order']==list(interface['inputs']) and json.dumps(normalized['events'],separators=(',',':'))==json.dumps(events,separators=(',',':')),'actual complete original D/R vectors/order/timestamps differ')
    digits=(sum(interface['inputs'].values())+3)//4;encoded=[];drives=0;samples=0
    for kind,tick,values in events:
        word=0
        if kind=='D':
            for value,bits in zip(values,interface['inputs'].values()):word=(word<<bits)|value
            drives+=1
        else:samples+=1
        encoded.append(str(0 if kind=='D' else 1)+' '+str(tick)+' '+format(word,'0'+str(digits)+'x'))
    require(checked(execution['stimulus']).read_text().splitlines()==encoded,'actual encoded event transport differs or adds constructor D')
    require(execution['original_complete_event_count']==len(events) and execution['original_complete_drive_count']==drives and execution['original_complete_sample_count']==samples and execution['original_final_time_fs']==events[-1][1],'actual original complete counts/end time differ')
    stdout=Path(execution['cwd'])/'case-replay.stdout';require(stdout.is_file() and sha(stdout)==execution['stdout_sha256'],'actual event stdout changed');lines=stdout.read_text().splitlines();require([x for x in lines if x.startswith('COMPLETE ')]==[f'COMPLETE {drives} {samples} {events[-1][1]}'],'actual static completion marker differs')
    # Functional-only diagnostic still uses the exact same role/argv checker;
    # only waveform arguments may be absent because original F did not capture.
    if functional_only:
        require('vcd'not in execution and execution.get('capture_start_fs')is None,'functional-only proof cannot substitute a captured P execution')
        argv=execution['argv'];requested=execution['requested_finish_time_fs'];require(len(argv)==(9 if requested is None else 10) and argv[1:3]==['-n','-M'] and argv[4:6]==['-m',Path(execution['plugin']['path']).stem],'functional event argv differs')
        require(Path(argv[0]).resolve()==checked(profile['vvp']) and Path(argv[3]).resolve()==checked(execution['plugin']).parent and Path(argv[6]).resolve()==checked(binding['compiled_model']),'functional event tool/plugin/model argv differs')
        require(argv[7:]==['+INPUT='+str(checked(execution['stimulus'])),'+OUTPUT='+str(checked(execution['output']))]+([] if requested is None else ['+FINISH_TIME_FS='+str(requested)]),'functional actual input/output/finish argv differs')
        actual=execution['actual_finish_time_fs'];require((requested is None or type(requested)is int and requested>=events[-1][1]) and actual==(events[-1][1] if requested is None else requested) and execution['post_event_hold_fs']==actual-events[-1][1],'functional execution finish profile differs')
        require([x for x in lines if x.startswith('ACTUAL_FINISH_FS ')]==['ACTUAL_FINISH_FS '+str(actual)],'functional actual finish marker differs')
    else:validate_event_execution_argv(Reader(),execution,binding,event_runtime_sha=STATIC_SOURCE)
    rendered,verdict=comparison.compare_event_samples(checked(execution['output']),gold,case);require(verdict['pass']is True and verdict['samples']==samples,'actual original complete gold comparison failed')
    return dict(format='chip-direct-original-event-input-binding-v1',qualified=not functional_only,functional_only= functional_only,functional_case_id=case['name'],samples=samples,oracle_defined_bits=verdict['compared_output_bits'],events=len(events),same_tick_order_checked=True,actual_finish_time_fs=execution['actual_finish_time_fs'],event_runtime_sha256=STATIC_SOURCE,actual_stimulus=execution['stimulus'],original_stimulus=provenance['original_stimulus'],original_reference=provenance['gold'],original_registry_sha256=provenance['original_registry']['sha256'],compiled_testbench_sha256=tb_sha,original_case_verdict=verdict,rendered_output_sha256=hashlib.sha256(rendered).hexdigest(),checker_sha256=sha(__file__),scope='Read-only exact static firstD TB/compiler/argv/full original raw-source event reconstruction and unchanged complete gold comparison. No new compile, hardware replay or power arithmetic. A diagnostic functional-only proof is never P-qualified.')
