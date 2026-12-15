"""Private static-first-complete-D timestamp transport.

The first original public pin word is statically installed before DUT event
controls. Every original D/R, including same-timestamp adjacent drives, then
executes once with its original barrier. No constructor eval, synthetic D,
extra clock or storage initialization is introduced.
"""
import importlib.util
import json
from pathlib import Path
import re

BOUNDED_SHA='bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
FIRST_POLICY='static_first_complete_original_D_before_initial_processes_no_synthetic_drive'
_RUN_MANAGER=None

def install_run_manager(manager):
    global _RUN_MANAGER
    import hashlib
    method=getattr(manager,'run_process',None)
    if method is None or getattr(method,'__self__',None) is not manager:
        raise ValueError('one shared qualified RunManager required')
    path=Path(method.__func__.__code__.co_filename).resolve(strict=True)
    if hashlib.sha256(path.read_bytes()).hexdigest()!=BOUNDED_SHA:
        raise ValueError('qualified bounded inherited-resource runner required')
    if _RUN_MANAGER is not None and _RUN_MANAGER is not manager:
        raise ValueError('cannot replace this grade shared run manager')
    _RUN_MANAGER=manager
    return manager

def lifecycle_ref():
    if _RUN_MANAGER is None:raise ValueError('install shared grade RunManager before compile/replay')
    return dict(path=str(Path(_RUN_MANAGER.run_process.__func__.__code__.co_filename).resolve()),sha256=BOUNDED_SHA)

CYCLE_SHA = '11b00e7bb85aad5eacf536c4ac653af16516845bae52b66e7af39e1e84cb61af'


def runtime(ref):
    import hashlib
    path = Path(ref['path']).resolve(strict=True)
    if ref['sha256'] != CYCLE_SHA or hashlib.sha256(path.read_bytes()).hexdigest() != CYCLE_SHA:
        raise ValueError('fixed success-path cycle compiler/runtime support required')
    spec = importlib.util.spec_from_file_location('_fresh_timestamped_cycle_transport', path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    lifecycle_ref()
    value.run_process=_RUN_MANAGER.run_process
    return value


def schema(interface):
    if set(interface) != {'inputs', 'outputs'}:
        raise ValueError('timestamp transport requires explicit input/output maps; inout resolver is a separate profile')
    seen = set()
    for group in ('inputs', 'outputs'):
        if not isinstance(interface[group], dict) or not interface[group]:
            raise ValueError('nonempty ordered port maps required')
        for name, width in interface[group].items():
            if name in seen or not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*', name) or type(width) is not int or width < 1:
                raise ValueError('invalid original port schema')
            seen.add(name)


def fields_for(interface, output_fields=None):
    fields=output_fields if output_fields is not None else [dict(pins=[pin],format='b') for pin in interface['outputs']]
    flattened=[]
    for field in fields:
        if set(field)!={'pins','format'} or field['format'] not in ('b','h') or not isinstance(field['pins'],list) or not field['pins']:
            raise ValueError('explicit binary/hex native output fields required')
        flattened.extend(field['pins'])
    if flattened!=list(interface['outputs']):raise ValueError('native output fields must cover every output once in original order')
    return fields


def testbench(interface,output_fields=None):
    schema(interface)
    fields=fields_for(interface,output_fields)
    format_string=' '.join('%'+field['format'] for field in fields)
    format_args=','.join(field['pins'][0] if len(field['pins'])==1 else '{'+','.join(field['pins'])+'}' for field in fields)
    lines = ['`timescale 1fs/1fs', 'module cp_netlist_events;',
             'string input_path,output_path,wave_path;',
             'integer input_fd,output_fd,got,op,drives,samples;',
             'time tick,cursor,capture_start_fs,finish_time_fs; integer has_finish_time;', 'event settled;',
             'reg [%d:0] payload;' % (sum(interface['inputs'].values())-1)]
    width=sum(interface['inputs'].values())
    lines += [f'function automatic [{width-1}:0] first_public_word;',
              f'reg [8191:0] first_path; reg [{width-1}:0] first_word; integer first_fd,first_got,first_op; time first_tick;',
              'begin if(!$value$plusargs("INPUT=%s",first_path))$fatal(1,"first input absent");',
              'first_fd=$fopen(first_path,"r");if(!first_fd)$fatal(1,"first input open failed");',
              'first_got=$fscanf(first_fd,"%d %d %h",first_op,first_tick,first_word);$fclose(first_fd);',
              'if(first_got!=3||first_op!=0)$fatal(1,"first complete original D absent");',
              'first_public_word=first_word;end endfunction']
    shift=width
    for name,bits in interface['inputs'].items():
        shift-=bits;lines.append(f'reg [{bits-1}:0] {name} = (first_public_word() >> {shift});')
    for name,bits in interface['outputs'].items():lines.append(f'wire [{bits-1}:0] {name};')
    lines.append('dut dut_inst('+','.join('.'+name+'('+name+')' for group in ('inputs','outputs') for name in interface[group])+');')
    lines += ['initial begin',
              'if($value$plusargs("OWN_VCD=%s",wave_path))begin',
              'if(!$value$plusargs("OWN_START_FS=%d",capture_start_fs))$fatal(1,"capture boundary absent");',
              '$dumpfile(wave_path); #(capture_start_fs); $dumpvars(0,dut_inst); end end',
              'initial begin',
              'if(!$value$plusargs("INPUT=%s",input_path)||!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"case paths absent");',
              'input_fd=$fopen(input_path,"r"); output_fd=$fopen(output_path,"w");',
              'if(!input_fd||!output_fd)$fatal(1,"case open failed");',
              'cursor=0;drives=0;samples=0; has_finish_time=$value$plusargs("FINISH_TIME_FS=%d",finish_time_fs);',
              'while(!$feof(input_fd))begin',
              'got=$fscanf(input_fd,"%d %d %h\\n",op,tick,payload);',
              'if(got!=-1&&got!=3)$fatal(1,"invalid trusted event record");',
              'if(got==3)begin',
              'if(tick<cursor)$fatal(1,"backward physical time");',
              'if(tick>cursor) #(tick-cursor); cursor=tick;',
              'if(op==0)begin',
              '{'+','.join(interface['inputs'])+'}=payload;',
              '$chip_power_settle(settled); @settled; drives=drives+1;',
              'end else if(op==1)begin',
              '$chip_power_settle(settled); @settled;',
              '$fdisplay(output_fd,"R %0d '+format_string+'",tick,'+format_args+');',
              'samples=samples+1;',
              'end else $fatal(1,"invalid operation");',
              'end end',
              '$fclose(input_fd);$fclose(output_fd);',
              '$display("COMPLETE %0d %0d %0d",drives,samples,cursor);',
              'if(has_finish_time && finish_time_fs>cursor) #(finish_time_fs-cursor);',
              '$display("ACTUAL_FINISH_FS %0d",$time);$finish;',
              'end endmodule', '']
    return '\n'.join(lines)


def compile_model(functional_netlist, cell_model, interface, work, *, compiler, vvp,
                  plugin, cycle_runtime, timeout=180, uid=None, compile_argv_factory=None, output_fields=None):
    schema(interface)
    base = runtime(cycle_runtime)
    work = Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:
        base.os.chown(work,uid,uid)
    tb = work/'event-tb.sv';tb.write_text(testbench(interface,output_fields));tb.chmod(0o644)
    sources = [Path(functional_netlist).resolve(),Path(cell_model).resolve(),tb]
    before = {str(p):base.sha(p) for p in sources}
    compiler,vvp = Path(compiler).resolve(),Path(vvp).resolve()
    output = work/'submitted.vvp'
    tail = ['-g2012','-gno-specify','-DTETRAMAX','-s','cp_netlist_events','-o',str(output),*map(str,sources)]
    argv = [str(compiler),*tail] if compile_argv_factory is None else compile_argv_factory(compiler,tail)
    if base.sha(plugin['path']) != plugin['sha256']:
        raise ValueError('actual named-settle plugin changed')
    receipt = base.run_process(argv,work,timeout,uid=uid,stem='functional-compile')
    receipt.update(format='chip-direct-netlist-functional-compile-v1',
        inputs=[dict(path=str(p),argv_path=str(p),sha256_before=before[str(p)],sha256_after=base.sha(p)) for p in sources],
        tools=[dict(path=str(p),sha256=base.sha(p)) for p in (compiler,vvp)],
        inputs_unchanged=all(base.sha(p)==before[str(p)] for p in sources),runtime_dependencies=[dict(plugin)])
    if output.is_file():receipt['model']=dict(path=str(output),argv_path=str(output),sha256=base.sha(output))
    base.dump(work/'functional-compile-receipt.json',receipt)
    if receipt['exit_code'] or receipt['timed_out'] or not receipt['inputs_unchanged'] or 'model' not in receipt:
        raise RuntimeError('actual event-model compiler failed; retain its original receipt')
    profile=dict(format='chip-direct-netlist-event-model-v1',interface=interface,
        input_port_order=list(interface['inputs']),output_port_order=list(interface['outputs']),output_fields=fields_for(interface,output_fields),
        model=receipt['model'],vvp=receipt['tools'][1],plugin=dict(plugin),cycle_runtime=cycle_runtime,
        compile_receipt=dict(path=str(work/'functional-compile-receipt.json'),sha256=base.sha(work/'functional-compile-receipt.json')),
        scope='cp_netlist_events/dut_inst',first_input_policy=FIRST_POLICY,producer_source_sha256=base.sha(__file__),lifecycle_runtime=lifecycle_ref(),
        storage_policy='Unspecified initial storage; real public pin transactions only; no storage VPI or input zero filling')
    base.dump(work/'model-profile.json',profile)
    return profile


def run_case(profile, events, work, *, timeout=120, uid=None, capture_start_fs=None, finish_time_fs=None):
    """events is the original ordered [('D',fs,[all input ints]),('R',fs,None)]."""
    base=runtime(profile['cycle_runtime']);schema(profile['interface'])
    if profile.get('producer_source_sha256')!=base.sha(__file__) or profile.get('first_input_policy')!=FIRST_POLICY or profile.get('lifecycle_runtime',{}).get('sha256')!=lifecycle_ref()['sha256']:raise ValueError('actual static-firstD event producer/lifecycle profile differs')
    interface={}
    for group in ('inputs','outputs'):
        order=profile[group[:-1]+'_port_order']
        if len(order)!=len(set(order)) or set(order)!=set(profile['interface'][group]):
            raise ValueError('actual compiled port order changed')
        interface[group]={p:profile['interface'][group][p] for p in order}
    work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:base.os.chown(work,uid,uid)
    events=list(events)
    if not events or events[0][0]!='D':raise ValueError('complete original trace starts with explicit first input')
    encoded=[];last=0;drives=samples=0
    width=sum(interface['inputs'].values());digits=(width+3)//4
    for index,(kind,tick,values) in enumerate(events):
        if type(tick)is not int or not last<=tick<=2**63-1:raise ValueError('original monotonic integer femtosecond timestamps required')
        last=tick;word=0
        if kind=='D':
            if len(values)!=len(interface['inputs']):raise ValueError('complete original input D required')
            for value,bits in zip(values,interface['inputs'].values()):
                if type(value)is not int or not 0<=value<2**bits:raise ValueError('invalid binary input D')
                word=(word<<bits)|value
            drives+=1
        elif kind=='R':
            if values is not None:raise ValueError('private gold must never enter the simulation payload')
            samples+=1
        else:raise ValueError('only original D/R events supported')
        encoded.append(str(0 if kind=='D' else 1)+' '+str(tick)+' '+format(word,'0'+str(digits)+'x')+'\n')
    if not samples:raise ValueError('complete trace has no original R samples')
    for ref in (profile['model'],profile['vvp'],profile['plugin'],profile['compile_receipt']):
        if base.sha(ref['path'])!=ref['sha256']:raise ValueError('actual compiled event model/runtime changed')
    source_events=work/'source-events.json'
    base.dump(source_events,{'format':'chip-original-normalized-input-events-v1','input_port_order':profile['input_port_order'],'events':events})
    source_events.chmod(0o444)
    script=work/'events.txt';script.write_text(''.join(encoded));script.chmod(0o444)
    source_events_sha=base.sha(source_events);script_sha=base.sha(script)
    observed=work/'observed.txt';plugin=Path(profile['plugin']['path'])
    argv=[profile['vvp']['path'],'-n','-M',str(plugin.parent),'-m',plugin.stem,profile['model']['path'],
          '+INPUT='+str(script),'+OUTPUT='+str(observed)]
    if finish_time_fs is not None:
        if type(finish_time_fs)is not int or not last<=finish_time_fs<=2**63-1:raise ValueError('trusted protocol/capture finish time must preserve every original event')
        argv+=['+FINISH_TIME_FS='+str(finish_time_fs)]
    actual_finish=last if finish_time_fs is None else finish_time_fs
    waveform=None
    if capture_start_fs is not None:
        if type(capture_start_fs)is not int or capture_start_fs<0:raise ValueError('exact integer capture boundary required')
        waveform=work/'own.vcd';argv+=['+OWN_VCD='+str(waveform),'+OWN_START_FS='+str(capture_start_fs)]
    result=base.run_process(argv,work,timeout,uid=uid,stem='case-replay')
    unchanged=base.sha(script)==script_sha and base.sha(source_events)==source_events_sha and all(base.sha(ref['path'])==ref['sha256'] for ref in (profile['model'],profile['vvp'],profile['plugin'],profile['compile_receipt']))
    result.update(format='chip-direct-netlist-event-execution-v1',inputs_unchanged=unchanged,
        normalized_source_events=dict(path=str(source_events),sha256=source_events_sha),
        requested_finish_time_fs=finish_time_fs,actual_finish_time_fs=actual_finish,post_event_hold_fs=actual_finish-last,
        output_fields=profile['output_fields'],original_complete_event_count=len(events),
        original_complete_drive_count=drives,original_complete_sample_count=samples,original_final_time_fs=last,
        initial_first_pin_installations=1,static_first_pin_initializations=1,synthetic_constructor_drive_count=0,producer_source_sha256=base.sha(__file__),lifecycle_runtime=lifecycle_ref(),first_input_policy=profile['first_input_policy'],
        no_state_initialization=True,new_physical_tick_added=False,
        stimulus=dict(path=str(script),sha256=base.sha(script)),compiled_model=profile['model'],
        compile_receipt=profile['compile_receipt'],plugin=profile['plugin'],capture_start_fs=capture_start_fs)
    if observed.is_file():result['output']=dict(path=str(observed),sha256=base.sha(observed))
    if waveform is not None and waveform.is_file():result['vcd']=dict(path=str(waveform),sha256=base.sha(waveform),scope=profile['scope'])
    completion=f'COMPLETE {drives} {samples} {last}'
    complete=completion in (work/'case-replay.stdout').read_text().splitlines() and ('ACTUAL_FINISH_FS '+str(actual_finish)) in (work/'case-replay.stdout').read_text().splitlines()
    result['completed_original_events']=complete
    if not result['exit_code'] and not result['timed_out'] and observed.is_file():
        rows=observed.read_text().splitlines();expected=[tick for kind,tick,_ in events if kind=='R']
        if len(rows)!=samples:raise RuntimeError('actual event model omitted original R samples')
        for line,tick in zip(rows,expected):
            fields=line.lower().split()
            if len(fields)!=2+len(profile['output_fields']) or fields[:2]!=['r',str(tick)]:raise RuntimeError('actual original R timestamp changed')
            for word,spec in zip(fields[2:],profile['output_fields']):
                bits=sum(interface['outputs'][pin] for pin in spec['pins']);digits=bits if spec['format']=='b' else (bits+3)//4
                allowed='01xz' if spec['format']=='b' else '0123456789abcdefxz'
                if len(word)!=digits or set(word)-set(allowed):raise RuntimeError('invalid native four-state observed sample')
    base.dump(work/'case-execution.json',result)
    if result['exit_code'] or result['timed_out'] or not unchanged or not complete or 'output' not in result:
        raise RuntimeError('actual complete original event replay failed; no functional pass claimed')
    return result
