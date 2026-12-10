"""Private native fixed-cell cycle transport; no synthesis or initialization.

One compiled submitted netlist serves F and optional own-waveform capture.
This first pilot implements the existing 0/4/5/10 ns single-clock protocol.
The original task comparator remains responsible for whole-case verdicts.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import time

SETTLE_SOURCE_SHA='7634db57b3b4f691214a8d258e5e0dfd050c6a9dcc37cb8556b16b11db0d2450'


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


def testbench(interface,clock_port='clk'):
    interface_schema(interface,clock_port)
    pins=[(p,w) for p,w in interface['inputs'].items() if p!=clock_port]
    width=sum(w for _,w in pins)
    lines=['`timescale 1fs/1fs','module cp_netlist_tb;',f'reg [{width-1}:0] packed_inputs;',
           'integer inputs_fd,outputs_fd,got; event settled;',
           'reg [8191:0] input_path,output_path,wave_path; reg [63:0] capture_start_fs;']
    for name,w in interface['inputs'].items():lines.append(f'reg [{w-1}:0] {name} = 0;')
    for name,w in interface['outputs'].items():lines.append(f'wire [{w-1}:0] {name};')
    lines.append('dut dut_inst('+','.join('.'+p+'('+p+')' for p in [*interface['inputs'],*interface['outputs']])+');')
    lines+=['initial begin',
            'if($value$plusargs("OWN_VCD=%s",wave_path)) begin',
            'if(!$value$plusargs("OWN_START_FS=%d",capture_start_fs))$fatal(1,"capture start absent");',
            '$dumpfile(wave_path); #(capture_start_fs); $dumpvars(0,dut_inst); end end',
            'initial begin',
            'if(!$value$plusargs("INPUT=%s",input_path)||!$value$plusargs("OUTPUT=%s",output_path))$fatal(1,"case paths absent");',
            'inputs_fd=$fopen(input_path,"r"); outputs_fd=$fopen(output_path,"w");',
            'if(!inputs_fd||!outputs_fd)$fatal(1,"case open failed");',
            'while(!$feof(inputs_fd))begin',
            'got=$fscanf(inputs_fd,"%h",packed_inputs); if(got==1)begin']
    shift=width
    for name,w in pins:
        shift-=w;lines.append(f'{name}=packed_inputs[{shift} +: {w}];')
    barrier='$chip_power_settle(settled); @settled;'
    fmt=' '.join('%b' for _ in interface['outputs'])
    lines += [barrier,'#4000000; '+barrier,
              '$fdisplay(outputs_fd,"'+fmt+'",'+','.join(interface['outputs'])+');',
              '#1000000; '+clock_port+'=1; '+barrier,
              '#5000000; '+clock_port+'=0;',
              'end end $fclose(inputs_fd); $fclose(outputs_fd); $finish; end endmodule','']
    return '\n'.join(lines)


def run_process(argv,cwd,timeout,*,uid=None,stem='process'):
    argv=list(map(str,argv));cwd=Path(cwd).resolve()
    if not Path(argv[0]).is_absolute():raise ValueError('actual native compiler/runtime argv0 must be absolute')
    options={} if uid is None else dict(user=uid,group=uid,extra_groups=[])
    started=time.monotonic();timed=False;cleanup=[]
    with (cwd/(stem+'.stdout')).open('wb') as out,(cwd/(stem+'.stderr')).open('wb') as err:
        process=subprocess.Popen(argv,cwd=cwd,stdout=out,stderr=err,stdin=subprocess.DEVNULL,start_new_session=True,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1'),**options)
        try:process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed=True;cleanup.append('isolated descendant cleanup not verified after timeout; group-only runner is not production timeout-qualified')
            try:os.killpg(process.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                try:os.killpg(process.pid,signal.SIGKILL)
                except ProcessLookupError:pass
                process.wait()
    receipt={'argv':argv,'cwd':str(cwd),'compiler_uid':os.geteuid() if uid is None else uid,
             'exit_code':process.returncode,'timed_out':timed,'cleanup_errors':cleanup,
             'elapsed_seconds':time.monotonic()-started,'stdout_sha256':sha(cwd/(stem+'.stdout')),
             'stderr_sha256':sha(cwd/(stem+'.stderr')),
             'cleanup_scope':'owned process group; isolated descendant supervisor qualification is separate'}
    dump(cwd/(stem+'-execution.json'),receipt)
    return receipt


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


def compile_model(functional_netlist,cell_model,interface,work,*,compiler,vvp,plugin,clock_port='clk',timeout=180,uid=None,compile_argv_factory=None,extra_sources=()):
    work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:os.chown(work,uid,uid)
    tb=work/'cycle-tb.sv';tb.write_text(testbench(interface,clock_port));tb.chmod(0o644)
    sources=[Path(functional_netlist).resolve(),Path(cell_model).resolve(),tb]
    if not isinstance(extra_sources,(list,tuple)) or len(extra_sources)>1:raise ValueError('at most one trusted P clone source is supported')
    sources += [Path(p).resolve(strict=True)for p in extra_sources]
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
    if binary.is_file():receipt['model']={'path':str(binary),'argv_path':str(binary),'sha256':sha(binary)}
    path=work/'functional-compile-receipt.json';dump(path,receipt)
    if receipt['exit_code'] or receipt['timed_out'] or not receipt['inputs_unchanged'] or 'model' not in receipt:raise RuntimeError('submitted netlist simulation compilation failed: '+str(path))
    profile={'format':'chip-direct-netlist-cycle-model-v1','model':receipt['model'],'vvp':tools[1],
             'plugin':dict(plugin),'interface':interface,'input_port_order':list(interface['inputs']),
             'output_port_order':list(interface['outputs']),'clock_port':clock_port,
             'compile_receipt':{'path':str(path),'sha256':sha(path)},'startup_state_policy':'Storage state comes only from the fixed model/accepted view; measurement-only startup is independently bound',
             'public_input_initialization':'static_zero_declarations_before_initial_processes',
             'fall_boundary_policy':'same_active_group_as_following_row_input_assignment',
             'producer_source_sha256':sha(__file__),
             'scope':'cp_netlist_tb/dut_inst','period_fs':10000000,'sample_fs':4000000}
    dump(work/'model-profile.json',profile);return profile


def run_case(profile,rows,work,*,timeout=120,uid=None,capture_start_fs=None):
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
    width=sum(w for _,w in pins);digits=(width+3)//4;encoded=[]
    for values in rows:
        if len(values)!=len(pins):raise ValueError('complete original public input row required')
        word=0
        for value,(_,bits) in zip(values,pins):
            if type(value)is not int or not 0<=value<(1<<bits):raise ValueError('actual original input must be binary and fit its declared width')
            word=(word<<bits)|value
        encoded.append(format(word,'0'+str(digits)+'x')+'\n')
    if not encoded:raise ValueError('empty original case')
    stimulus=work/'stimulus.hex';stimulus.write_text(''.join(encoded));stimulus.chmod(0o444)
    for ref in (profile['model'],profile['vvp'],profile['plugin'],profile['compile_receipt']):
        if sha(ref['path'])!=ref['sha256']:raise ValueError('actual compiled model/runtime dependency changed')
    output=work/'observed.txt';plugin=Path(profile['plugin']['path'])
    argv=[profile['vvp']['path'],'-n','-M',str(plugin.parent),'-m',plugin.stem,profile['model']['path'],'+INPUT='+str(stimulus),'+OUTPUT='+str(output)]
    waveform=None
    if capture_start_fs is not None:
        if type(capture_start_fs)is not int or capture_start_fs<0:raise ValueError('capture boundary must be exact integer fs')
        waveform=work/'own.vcd';argv+=['+OWN_VCD='+str(waveform),'+OWN_START_FS='+str(capture_start_fs)]
    receipt=run_process(argv,work,timeout,uid=uid,stem='case-replay')
    receipt.update(format='chip-direct-netlist-cycle-execution-v1',producer_source_sha256=sha(__file__),
                   public_input_initialization=profile['public_input_initialization'],fall_boundary_policy=profile['fall_boundary_policy'],original_complete_input_rows=len(encoded),stimulus={'path':str(stimulus),'sha256':sha(stimulus)},compiled_model=profile['model'],compile_receipt=profile['compile_receipt'],plugin=profile['plugin'],capture_start_fs=capture_start_fs,no_state_initialization=True,new_physical_tick_added=False,state_initialization_scope='No internal writes by the cycle transport; any model-view measurement assumption is separately bound.')
    if output.is_file():receipt['output']={'path':str(output),'sha256':sha(output)}
    if waveform is not None and waveform.is_file():receipt['vcd']={'path':str(waveform),'sha256':sha(waveform),'scope':profile['scope']}
    dump(work/'case-execution.json',receipt)
    if receipt['exit_code'] or receipt['timed_out'] or 'output' not in receipt:raise RuntimeError('submitted netlist case process failed; no functional pass claimed')
    observed=output.read_text().splitlines()
    if len(observed)!=len(encoded):raise RuntimeError('submitted netlist did not produce the complete original case')
    for line in observed:
        words=line.lower().split()
        if len(words)!=len(interface['outputs']) or any(len(word)!=w or set(word)-set('01xz') for word,w in zip(words,interface['outputs'].values())):raise RuntimeError('invalid native four-state observed output schema')
    return receipt
