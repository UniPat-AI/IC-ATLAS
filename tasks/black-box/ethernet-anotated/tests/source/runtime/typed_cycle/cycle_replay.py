"""Private native fixed-cell cycle transport; no synthesis or initialization.

One compiled submitted netlist serves F and optional own-waveform capture.
It implements the 0/4/5/10 ns single-clock protocol, plus the v2 SRAM row protocol below
(SRAM read data driven at 6 ns, SRAM requests sampled again at 9 ns).
The original task comparator remains responsible for whole-case verdicts.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time

SETTLE_SOURCE_SHA='7634db57b3b4f691214a8d258e5e0dfd050c6a9dcc37cb8556b16b11db0d2450'

# v2 SRAM row protocol. A core input named in LATE_INPUTS is read with its row but driven LATE_INPUTS[name] fs after
# the row boundary (1 ns after the rising clock edge, as the output of an SRAM read register). Every core output named
# in POST_SAMPLE_OUTPUTS is sampled a second time POST_SAMPLE_FS after the row boundary; those samples follow the
# 4 ns samples of all outputs on the same output row, as fields '<name>@post'. Other ports keep the v1 protocol.
LATE_INPUTS={'sram0_rdata':6000000}
POST_SAMPLE_FS=9000000
POST_SAMPLE_OUTPUTS=('sram0_we','sram0_re','sram0_waddr','sram0_raddr','sram0_wdata')


def row_protocol(interface):
    late={name:LATE_INPUTS[name] for name in interface['inputs'] if name in LATE_INPUTS}
    post=[name for name in POST_SAMPLE_OUTPUTS if name in interface['outputs']]
    return {'late_inputs_fs':late,'post_sample_fs':POST_SAMPLE_FS if post else None,'post_sample_outputs':post}


def row_fields(interface):
    """Ordered (field, width) of one output row: every output at 4 ns, then the post-edge samples."""
    outputs=interface['outputs']
    return [(name,width) for name,width in outputs.items()]+[(name+'@post',outputs[name]) for name in row_protocol(interface)['post_sample_outputs']]


def sha(path):
    value=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1048576),b''):value.update(block)
    return value.hexdigest()


def dump(path,value):
    Path(path).write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')


def interface_schema(interface,clock_port):
    if set(interface)!={'inputs','outputs'}:raise ValueError('pilot requires explicit input/output maps; inout needs its own resolver profile')
    seen=set()
    for group in ('inputs','outputs'):
        if not isinstance(interface[group],dict) or not interface[group]:raise ValueError('nonempty ordered public port maps required')
        for name,width in interface[group].items():
            if not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',name) or name in seen or type(width)is not int or width<1:raise ValueError('invalid public port schema')
            seen.add(name)
    if interface['inputs'].get(clock_port)!=1:raise ValueError('one explicit original root clock required')
    return interface


def format_schema(interface,clock_port,input_formats=None):
    interface_schema(interface,clock_port)
    names=[p for p in interface['inputs'] if p!=clock_port]
    if input_formats is None:input_formats={p:'d' for p in names}
    if not isinstance(input_formats,dict) or list(input_formats)!=names:
        raise ValueError('input_formats must be an exact ordered map of all nonclock inputs')
    if any(value not in ('d','b','h') for value in input_formats.values()):
        raise ValueError('input formats are d unsigned decimal, b full-width four-state binary, or h fixed-width binary hex')
    return dict(input_formats)


def validate_stimulus(stimulus_ref,interface,clock_port,input_formats):
    formats=format_schema(interface,clock_port,input_formats)
    if not isinstance(stimulus_ref,dict) or set(stimulus_ref)!={'path','sha256'}:
        raise ValueError('exact original stimulus path and SHA required')
    path=Path(stimulus_ref['path']).resolve(strict=True)
    if not isinstance(stimulus_ref['sha256'],str) or not re.fullmatch('[0-9a-f]{64}',stimulus_ref['sha256']):raise ValueError('invalid original stimulus SHA')
    raw=path.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=stimulus_ref['sha256']:raise ValueError('original stimulus SHA mismatch')
    text=raw.decode('ascii')
    count=0
    for count,line in enumerate(text.splitlines(),1):
        fields=line.split()
        if len(fields)!=len(formats):raise ValueError(f'original stimulus row {count} arity mismatch')
        for word,(name,kind) in zip(fields,formats.items()):
            width=interface['inputs'][name]
            if kind=='d':
                if not re.fullmatch('[0-9]+',word) or int(word)>=(1<<width):
                    raise ValueError(f'original stimulus row {count} invalid decimal {name}')
            elif kind=='b' and (len(word)!=width or set(word)-set('01xz')):
                raise ValueError(f'original stimulus row {count} invalid four-state binary {name}')
            elif kind=='h' and (len(word)!=(width+3)//4 or not re.fullmatch('[0-9a-f]+',word) or int(word,16)>=(1<<width)):
                raise ValueError(f'original stimulus row {count} invalid fixed-width binary hex {name}')
    if not count:raise ValueError('empty original stimulus')
    return {'path':str(path),'sha256':stimulus_ref['sha256'],'bytes':len(raw),'rows':count,
            'input_formats':formats,'input_format_order':list(formats)}


def copy_stimulus(stimulus_ref,interface,clock_port,input_formats,destination):
    """Validate the entire original file, copy2 without re-encoding, then rehash."""
    descriptor=validate_stimulus(stimulus_ref,interface,clock_port,input_formats)
    destination=Path(destination)
    if destination.exists() or destination.is_symlink():raise ValueError('fresh actual stimulus path required')
    shutil.copy2(descriptor['path'],destination)
    if sha(descriptor['path'])!=descriptor['sha256'] or sha(destination)!=descriptor['sha256']:
        raise ValueError('actual copied stimulus differs from the fixed original')
    destination.chmod(0o444)
    return {'path':str(destination.resolve()),'sha256':sha(destination),
            'original_path':descriptor['path'],'original_sha256':descriptor['sha256'],
            'original_bytes':descriptor['bytes'],'original_complete_input_rows':descriptor['rows'],
            'input_formats':descriptor['input_formats'],'input_format_order':descriptor['input_format_order'],
            'copy_method':'shutil.copy2; no row or value re-encoding'}


def testbench(interface,clock_port='clk',input_formats=None):
    interface_schema(interface,clock_port)
    pins=[(p,w) for p,w in interface['inputs'].items() if p!=clock_port]
    formats=format_schema(interface,clock_port,input_formats)
    lines=['`timescale 1fs/1fs','module cp_netlist_tb;',
           'integer inputs_fd,outputs_fd,got; event settled;',
           'reg [8191:0] input_path,output_path,wave_path; reg [63:0] capture_start_fs,capture_end_fs;',
           'integer has_capture_end;']
    for name,w in interface['inputs'].items():lines.append(f'reg [{w-1}:0] {name} = 0;')
    for name,w in interface['outputs'].items():lines.append(f'wire [{w-1}:0] {name};')
    protocol=row_protocol(interface)
    for name in protocol['late_inputs_fs']:lines.append(f'reg [{interface["inputs"][name]-1}:0] cp_late_{name} = 0;')
    if protocol['late_inputs_fs'] or protocol['post_sample_outputs']:
        for name,w in interface['outputs'].items():lines.append(f'reg [{w-1}:0] cp_s4_{name};')
    lines.append('dut dut_inst('+','.join('.'+p+'('+p+')' for p in [*interface['inputs'],*interface['outputs']])+');')
    lines+=['initial begin',
            'if($value$plusargs("OWN_VCD=%s",wave_path)) begin',
            'if(!$value$plusargs("OWN_START_FS=%d",capture_start_fs))$fatal(1,"capture start absent");',
            'has_capture_end=$value$plusargs("OWN_END_FS=%d",capture_end_fs);',
            'if(has_capture_end && capture_end_fs<=capture_start_fs)$fatal(1,"capture end must follow start");',
            '$dumpfile(wave_path); #(capture_start_fs); $dumpvars(0,dut_inst);',
            'if(has_capture_end)begin #(capture_end_fs-capture_start_fs); $dumpoff; end end end',
            'initial begin',
            'if(!$value$plusargs("INPUT=%s",input_path)||!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"case paths absent");',
            'inputs_fd=$fopen(input_path,"r"); outputs_fd=$fopen(output_path,"w");',
            'if(!inputs_fd||!outputs_fd)$fatal(1,"case open failed");',
            'while(!$feof(inputs_fd))begin',
            'got=$fscanf(inputs_fd,"'+' '.join('%'+formats[p] for p,_ in pins)+'",'+','.join(('cp_late_'+p if p in LATE_INPUTS else p) for p,_ in pins)+');',
            f'if(got=={len(pins)})begin']
    barrier='$chip_power_settle(settled); @settled;'
    protocol=row_protocol(interface);late=protocol['late_inputs_fs'];post=protocol['post_sample_outputs']
    if not late and not post:
        fmt=' '.join('%b' for _ in interface['outputs'])
        lines += [barrier,'#4000000; '+barrier,
                  '$fdisplay(outputs_fd,"'+fmt+'",'+','.join(interface['outputs'])+');',
                  '#1000000; '+clock_port+'=1; '+barrier,
                  '#5000000; '+clock_port+'=0;',
                  'end else if(!$feof(inputs_fd))$fatal(1,"incomplete original input row");',
                  'end $fclose(inputs_fd); $fclose(outputs_fd); $finish; end endmodule','']
        return '\n'.join(lines)
    if len(set(late.values()))>1 or any(not 5000000<t<10000000 for t in late.values()) or (post and not max(late.values(),default=5000000)<POST_SAMPLE_FS<10000000):
        raise ValueError('late inputs must share one offset between the rising edge and the post-edge sample')
    fields=row_fields(interface)
    fmt=' '.join('%b' for _ in fields)
    values=['cp_s4_'+name for name in interface['outputs']]+list(post)
    late_fs=next(iter(late.values()),None);now=5000000
    body=[barrier,'#4000000; '+barrier,' '.join('cp_s4_%s=%s;'%(name,name) for name in interface['outputs']),
          '#1000000; '+clock_port+'=1; '+barrier]
    if late:
        body.append('#%d; %s %s'%(late_fs-now,' '.join('%s=cp_late_%s;'%(name,name) for name in late),barrier));now=late_fs
    if post:
        body.append('#%d; %s'%(POST_SAMPLE_FS-now,barrier));now=POST_SAMPLE_FS
    body+=['$fdisplay(outputs_fd,"'+fmt+'",'+','.join(values)+');','#%d; '%(10000000-now)+clock_port+'=0;']
    lines += body+['end else if(!$feof(inputs_fd))$fatal(1,"incomplete original input row");',
                   'end $fclose(inputs_fd); $fclose(outputs_fd); $finish; end endmodule','']
    return '\n'.join(lines)


BOUNDED_RUNTIME_SHA='bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
_RUN_MANAGER=None


def install_run_manager(manager,runtime_ref):
    global _RUN_MANAGER
    path=Path(runtime_ref['path']).resolve(strict=True)
    if runtime_ref.get('sha256')!=BOUNDED_RUNTIME_SHA or sha(path)!=BOUNDED_RUNTIME_SHA:
        raise ValueError('qualified bounded inherited-resource runtime r5 required')
    if type(manager).__name__!='RunManager':raise ValueError('shared caller RunManager required')
    for name in ('run','run_process','cancel_owned'):
        method=getattr(manager,name,None);function=getattr(method,'__func__',None)
        if (getattr(method,'__self__',None)is not manager
            or function is not getattr(type(manager),name,None)
            or Path(function.__code__.co_filename).resolve()!=path):
            raise ValueError('method does not belong to the exact pinned shared manager')
    if _RUN_MANAGER is not None and _RUN_MANAGER is not manager:
        raise ValueError('one shared manager per loaded cycle runtime; load a private module for another grade')
    _RUN_MANAGER=manager


def run_process(argv,cwd,timeout,*,uid=None,stem='process',log_dir=None):
    if _RUN_MANAGER is None:raise RuntimeError('install the grade shared qualified RunManager before compilation or replay')
    return _RUN_MANAGER.run_process(argv,cwd,timeout,uid=uid,stem=stem,log_dir=log_dir)


def compile_settle(source,tool,work,*,timeout=60,uid=None):
    source=Path(source).resolve();tool=Path(tool).resolve();work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if sha(source)!=SETTLE_SOURCE_SHA:raise ValueError('only the qualified port-independent named-event source is admitted')
    if uid is not None:os.chown(work,uid,uid)
    source_sha=sha(source);tool_sha=sha(tool)
    receipt=run_process([tool,'--name=named_settle',source],work,timeout,uid=uid,stem='plugin-compile')
    plugin=work/'named_settle.vpi'
    receipt.update(source={'path':str(source),'sha256':source_sha},tool={'path':str(tool),'sha256':tool_sha},inputs_unchanged=sha(source)==source_sha and sha(tool)==tool_sha)
    if receipt['exit_code'] or receipt['timed_out'] or not receipt['inputs_unchanged'] or not plugin.is_file():
        dump(work/'plugin-receipt.json',receipt);raise RuntimeError('trusted named-settle compiler failed; see original plugin execution')
    receipt['plugin']={'path':str(plugin),'sha256':sha(plugin)};dump(work/'plugin-receipt.json',receipt)
    return receipt['plugin']


def compile_model(functional_netlist,cell_model,interface,work,*,compiler,vvp,plugin,clock_port='clk',timeout=180,uid=None,compile_argv_factory=None,input_formats=None,additional_sources=()):
    work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:os.chown(work,uid,uid)
    input_formats=format_schema(interface,clock_port,input_formats)
    tb=work/'cycle-tb.sv';tb.write_text(testbench(interface,clock_port,input_formats));tb.chmod(0o644)
    sources=[Path(functional_netlist).resolve(),Path(cell_model).resolve(),tb,*[Path(p).resolve(strict=True)for p in additional_sources]]
    compiler=Path(compiler).resolve();vvp=Path(vvp).resolve()
    before={str(p):sha(p) for p in sources}
    binary=work/'submitted.vvp'
    tail=['-g2012','-gno-specify','-DTETRAMAX','-s','cp_netlist_tb','-o',str(binary),*map(str,sources)]
    argv=[str(compiler),*tail] if compile_argv_factory is None else list(map(str,compile_argv_factory(compiler,tail)))
    tools=[{'path':str(p),'sha256':sha(p)} for p in (compiler,vvp)]
    if sha(plugin['path'])!=plugin['sha256']:raise ValueError('actual named-settle plugin changed')
    receipt=run_process(argv,work,timeout,uid=uid,stem='functional-compile')
    inputs=[{'path':str(p),'argv_path':str(p),'sha256_before':before[str(p)],'sha256_after':sha(p)} for p in sources]
    receipt.update(format='chip-direct-netlist-functional-compile-v1',inputs=inputs,inputs_unchanged=all(x['sha256_before']==x['sha256_after'] for x in inputs),tools=tools,runtime_dependencies=[dict(plugin)])
    receipt.update(official_functional_profile_sha256='ff02018dd52e45d9ef91b1af0e2d64fb099605a37824e2619329b88cecec8aa0', official_functional_flags=['-g2012','-gno-specify','-DTETRAMAX'])
    receipt.update(input_formats=input_formats,input_format_order=list(input_formats),stimulus_transport='original_typed_rowfile_copy2_v1')
    if binary.is_file():receipt['model']={'path':str(binary),'argv_path':str(binary),'sha256':sha(binary)}
    path=work/'functional-compile-receipt.json';dump(path,receipt)
    if receipt['exit_code'] or receipt['timed_out'] or not receipt['inputs_unchanged'] or 'model' not in receipt:raise RuntimeError('submitted netlist simulation compilation failed: '+str(path))
    profile={'format':'chip-direct-netlist-typed-cycle-model-v1','model':receipt['model'],'vvp':tools[1],
             'plugin':dict(plugin),'interface':interface,'input_port_order':list(interface['inputs']),
             'output_port_order':list(interface['outputs']),'clock_port':clock_port,
             'compile_receipt':{'path':str(path),'sha256':sha(path)},'startup_state_policy':'Unspecified fixed-cell startup; state established only through external pins; no INIT_Q, storage walk or blanket zero initialization',
             'public_input_initialization':'static_zero_declarations_before_initial_processes',
             'fall_boundary_policy':'same_active_group_as_following_row_input_assignment',
             'official_functional_profile_sha256':'ff02018dd52e45d9ef91b1af0e2d64fb099605a37824e2619329b88cecec8aa0',
             'official_functional_flags':['-g2012','-gno-specify','-DTETRAMAX'],
             'producer_source_sha256':sha(__file__),
             'scope':'cp_netlist_tb/dut_inst','period_fs':10000000,'sample_fs':4000000}
    profile.update(input_formats=input_formats,input_format_order=list(input_formats),stimulus_transport='original_typed_rowfile_copy2_v1',runtime_source_sha256=BOUNDED_RUNTIME_SHA)
    dump(work/'model-profile.json',profile);return profile


def run_case(profile,rows,work,*,stimulus_ref=None,timeout=120,uid=None,capture_start_fs=None,capture_end_fs=None):
    work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:os.chown(work,uid,uid)
    if profile.get('producer_source_sha256')!=sha(__file__) or profile.get('public_input_initialization')!='static_zero_declarations_before_initial_processes':raise ValueError('actual static-input producer profile differs')
    stored=interface_schema(profile['interface'],profile['clock_port'])
    interface={}
    for group,order_key in [('inputs','input_port_order'),('outputs','output_port_order')]:
        order=profile[order_key]
        if len(order)!=len(set(order)) or set(order)!=set(stored[group]):raise ValueError('compiled port packing order changed')
        interface[group]={name:stored[group][name] for name in order}
    pins=[(p,w) for p,w in interface['inputs'].items() if p!=profile['clock_port']]
    if profile.get('stimulus_transport')!='original_typed_rowfile_copy2_v1':raise ValueError('actual original-row transport profile differs')
    if rows is not None:raise ValueError('typed transport consumes the fixed raw rowfile, never encoded rows')
    order=profile.get('input_format_order')
    if order!=[p for p,_ in pins] or set(profile.get('input_formats',{}))!=set(order):raise ValueError('compiled typed input order changed')
    input_formats={p:profile['input_formats'][p] for p in order}
    stimulus=work/'stimulus.rows'
    actual_stimulus=copy_stimulus(stimulus_ref,interface,profile['clock_port'],input_formats,stimulus)
    row_count=actual_stimulus['original_complete_input_rows']
    for ref in (profile['model'],profile['vvp'],profile['plugin'],profile['compile_receipt']):
        if sha(ref['path'])!=ref['sha256']:raise ValueError('actual compiled model/runtime dependency changed')
    output=work/'observed.txt';plugin=Path(profile['plugin']['path'])
    for path in (stimulus,output,work/'own.vcd'):
        try:literal=str(path).encode('ascii')
        except UnicodeEncodeError:raise ValueError('native packed path must be ASCII')
        if len(literal)>1023:raise ValueError('native packed path exceeds actual1023-byte reader capacity')
    argv=[profile['vvp']['path'],'-n','-M',str(plugin.parent),'-m',plugin.stem,profile['model']['path'],'+INPUT='+str(stimulus),'+OUTPUT='+str(output)]
    waveform=None
    if capture_end_fs is not None and capture_start_fs is None:raise ValueError('capture end requires an explicit capture start')
    if capture_start_fs is not None:
        if type(capture_start_fs)is not int or not 0<=capture_start_fs<(1<<64):raise ValueError('capture boundary must be exact integer fs')
        waveform=work/'own.vcd';argv+=['+OWN_VCD='+str(waveform),'+OWN_START_FS='+str(capture_start_fs)]
        if capture_end_fs is not None:
            if type(capture_end_fs)is not int or not capture_start_fs<capture_end_fs<(1<<64):raise ValueError('capture end must be exact integer fs after start')
            argv+=['+OWN_END_FS='+str(capture_end_fs)]
    receipt=run_process(argv,work,timeout,uid=uid,stem='case-replay')
    receipt.update(format='chip-direct-netlist-cycle-execution-v1',producer_source_sha256=sha(__file__),
                   public_input_initialization=profile['public_input_initialization'],fall_boundary_policy=profile['fall_boundary_policy'],original_complete_input_rows=row_count,stimulus=actual_stimulus,compiled_model=profile['model'],compile_receipt=profile['compile_receipt'],plugin=profile['plugin'],capture_start_fs=capture_start_fs,capture_end_fs=capture_end_fs,capture_end_stops_dump_only=True,no_state_initialization=True,new_physical_tick_added=False)
    receipt['runtime_source_sha256']=BOUNDED_RUNTIME_SHA
    receipt['actual_stimulus_sha256_after']=sha(stimulus)
    receipt['original_stimulus_sha256_after']=sha(actual_stimulus['original_path'])
    receipt['stimulus_unchanged']=receipt['actual_stimulus_sha256_after']==actual_stimulus['sha256'] and receipt['original_stimulus_sha256_after']==actual_stimulus['original_sha256']
    if output.is_file():receipt['output']={'path':str(output),'sha256':sha(output)}
    if waveform is not None and waveform.is_file():receipt['vcd']={'path':str(waveform),'sha256':sha(waveform),'scope':profile['scope']}
    dump(work/'case-execution.json',receipt)
    if not receipt['stimulus_unchanged']:raise RuntimeError('fixed original or actual stimulus changed during replay')
    if receipt['exit_code'] or receipt['timed_out'] or 'output' not in receipt:raise RuntimeError('submitted netlist case process failed; no functional pass claimed')
    observed=output.read_text().splitlines()
    if len(observed)!=row_count:raise RuntimeError('submitted netlist did not produce the complete original case')
    fields=row_fields(interface)
    for line in observed:
        words=line.lower().split()
        if len(words)!=len(fields) or any(len(word)!=w or set(word)-set('01xz') for word,(_,w) in zip(words,fields)):raise RuntimeError('invalid native four-state observed output schema')
    return receipt
