"""Trusted Icarus compilation of synthesized hardware under the public pin wrapper, with no C++ build.

This module only builds: it writes the structural wrapper `cp_icarus_top`
(one reg per public input, one wire per public output, and the `dut`
instance), compiles it with the synthesized netlist and records the hashes of
every input and tool. It applies no stimulus, advances no simulation time and
compares no outputs. The verifier binds its pin-event plugin into the model
profile (iverilog_binary_sim.py); the agent's check-submission compiles the
same netlist and wrapper without it.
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

FORMAT='icarus-binary-public-pins-v1'
MAX_TIME_FS=(1<<64)-1


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb')as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def schema(interface):
    if not isinstance(interface,dict)or set(interface)!={'inputs','outputs'}:
        raise ValueError('interface requires only input and output maps')
    result={};seen=set()
    for kind in ['inputs','outputs']:
        pins=interface[kind]
        if not isinstance(pins,dict)or not pins:raise ValueError('nonempty input/output maps required')
        for name,width in pins.items():
            if not isinstance(name,str)or not re.fullmatch('[A-Za-z_][A-Za-z0-9_]*',name)or name in seen or type(width)is not int or width<=0:
                raise ValueError('invalid public port schema')
            seen.add(name)
        result[kind]=dict(pins)
    return result


def decode_output(value,width):
    if type(value)is int and 0<=value<1<<width:return value,(1<<width)-1
    if not isinstance(value,str)or len(value)!=width or set(value)-set('01xz'):
        raise ValueError('invalid four-state output')
    data=known=0
    for bit in value:
        data=(data<<1)|(bit=='1');known=(known<<1)|(bit in '01')
    return data,known


def harness(interface):
    interface=schema(interface);rows=['`timescale 1fs/1fs','module cp_icarus_top;']
    for kind,pins in interface.items():
        rows += [f'{"reg" if kind=="inputs" else "wire"} [{width-1}:0] {pin};'for pin,width in pins.items()]
    rows+=['dut model('+','.join(f'.{pin}({pin})'for pins in interface.values()for pin in pins)+');','endmodule','']
    return '\n'.join(rows)


def tool_files(path):
    path=Path(shutil.which(str(path))or path).resolve();paths=[path]
    root=path.parent.parent
    if(root/'libexec'/path.name).is_file():paths.append(root/'libexec'/path.name)
    if path.name=='iverilog':
        paths += [p for p in [root/'libexec/ivl',root/'libexec/ivlpp',root/'lib/ivl/vvp.tgt']if p.is_file()]
    return {str(p):sha(p)for p in paths}


def build_model(sources,interface,directory,*,tool='iverilog',vvp='vvp',uid=None,
                include_dirs=(),defines=(),jobs=1,timeout=2400,plugin=None):
    if type(timeout)is not int or not 1<=timeout<=14400:raise ValueError('invalid compile timeout')
    if not isinstance(jobs,int)or jobs<1:raise ValueError('invalid compile jobs')
    interface=schema(interface);directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=False)
    if uid is not None:os.chown(directory,uid,uid)
    sources=[Path(p).resolve()for p in sources]
    if not sources or any(not p.is_file()for p in sources):raise ValueError('hardware source missing')
    if any(not isinstance(d,str)or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:=[A-Za-z0-9_]+)?',d)for d in defines):raise ValueError('invalid compiler define')
    inputs={str(p):sha(p)for p in sources}
    driver=directory/'public_ports.v';driver.write_text(harness(interface));inputs[str(driver)]=sha(driver)
    target=None
    if plugin is not None:
        plugin=Path(plugin)
        if not plugin.is_file():raise FileNotFoundError('qualified pin_event.vpi missing from verifier environment')
        target=directory/'pin_event.vpi';shutil.copyfile(plugin,target);target.chmod(0o444);inputs[str(target)]=sha(target)
    iverilog=Path(shutil.which(str(tool))or tool).resolve();runner=Path(shutil.which(str(vvp))or vvp).resolve()
    if not iverilog.is_file()or not runner.is_file():raise FileNotFoundError('qualified Icarus tools missing')
    tools={**tool_files(iverilog),**tool_files(runner)}
    bytecode=directory/'hardware.vvp'
    argv=[str(iverilog),'-g2012','-s','cp_icarus_top','-o',str(bytecode),
          *['-I'+str(Path(d).resolve())for d in include_dirs],*['-D'+d for d in defines],*map(str,sources),str(driver)]
    record=dict(format=FORMAT,backend='iverilog-vvp',generated_CXX=False,argv=argv,
        inputs_sha256=inputs,tool_sha256=tools,interface=interface,adapter_sha256=sha(__file__),
        execution_uid=uid,started_at=time.time(),timeout_seconds=timeout,
        storage_initialization='unknown-startup-storage-bits-zero-before-initial-processes')
    (directory/'build.start.json').write_text(json.dumps(record,indent=2)+'\n')
    credentials={}if uid is None else dict(user=uid,group=uid,extra_groups=[])
    with(directory/'build.stdout').open('wb')as so,(directory/'build.stderr').open('wb')as se:
        child=subprocess.Popen(argv,cwd=directory,stdout=so,stderr=se,start_new_session=True,**credentials)
        record['pid']=child.pid;timed=False
        try:code=child.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed=True;os.killpg(child.pid,signal.SIGTERM)
            try:code=child.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(child.pid,signal.SIGKILL);code=child.wait()
    intact=all(sha(p)==h for p,h in {**inputs,**tools}.items())
    artifact=directory/'model.json'
    if code==0 and not timed and intact:
        record['bytecode_sha256']=sha(bytecode)
        if target is not None:
            profile=dict(format=FORMAT,backend='iverilog-vvp',bytecode='hardware.vvp',bytecode_sha256=sha(bytecode),
                plugin='pin_event.vpi',plugin_sha256=sha(target),vvp=str(runner),vvp_tool_sha256=tool_files(runner),
                interface=interface,generated_CXX=False)
            artifact.write_text(json.dumps(profile,indent=2)+'\n');record['executable_sha256']=sha(artifact)
    record.update(exit_code=code,timed_out=timed,inputs_unchanged=intact,elapsed_seconds=time.time()-record['started_at'])
    (directory/'build.execution.json').write_text(json.dumps(record,indent=2)+'\n')
    if not intact:raise RuntimeError('trusted compilation input changed')
    if code or timed:
        from task_errors import CandidateRejected
        raise CandidateRejected('Icarus model compilation failed: '+str(directory))
    return artifact if target is not None else bytecode
