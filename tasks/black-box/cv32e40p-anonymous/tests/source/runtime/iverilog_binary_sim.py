from task_errors import CandidateError
"""Trusted Icarus/vvp simulation of synthesized hardware, with no C++ build.

The startup policy matches binary-functional-v1: unknown initial storage bits
start at zero, while declared defined initial values and subsequent X/Z remain
visible. Unknown scored output bits fail comparison, never earn bit credit.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import tempfile
import threading
import time

FORMAT='icarus-binary-public-pins-v1'
MAX_TIME_FS=(1<<64)-1


class CandidateSimulationError(RuntimeError):
    """A candidate process stopped or failed to respond in this case."""


# A simulation of the candidate's own netlist that stops answering (for example a
# non-converging zero-delay loop) or exits by itself fails only that case. Once one
# case has hung, later responses get a short limit so that a design hanging in every
# case still finishes inside the verifier deadline with a numeric score. A vvp
# killed by a signal (including an OOM kill) fails that case. Missing or corrupt
# trusted simulator artifacts still raise infrastructure errors before model execution.
CANDIDATE_HANG_TIMEOUT=10
_candidate_hang_seen=threading.Event()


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
    """Public-pin harness. The explicit time-zero input row is presented to the
    hardware only after every process is armed (time 0, inactive region), so the
    initial unknown-to-binary transition of each input is an edge, as in the
    reference startup (initial X->0/X->1 edge triggers, storage otherwise zero).
    Later drives pass straight through. Pin names cannot contain '$'."""
    interface=schema(interface);rows=['`timescale 1fs/1fs','module cp_icarus_top;','reg cp$armed;']
    for pin,width in interface['inputs'].items():
        rows+=[f'reg [{width-1}:0] {pin};',f'wire [{width-1}:0] cp$in_{pin}=cp$armed?{pin}:{{{width}{{1\'bx}}}};']
    rows += [f'wire [{width-1}:0] {pin};'for pin,width in interface['outputs'].items()]
    rows+=['initial begin cp$armed=1\'b0; #0 cp$armed=1\'b1; end']
    rows+=['dut model('+','.join([*(f'.{pin}(cp$in_{pin})'for pin in interface['inputs']),
                                  *(f'.{pin}({pin})'for pin in interface['outputs'])])+');','endmodule','']
    return '\n'.join(rows)


def tool_files(path):
    path=Path(shutil.which(str(path))or path).resolve();paths=[path]
    root=path.parent.parent
    if(root/'libexec'/path.name).is_file():paths.append(root/'libexec'/path.name)
    if path.name=='iverilog':
        paths += [p for p in [root/'libexec/ivl',root/'libexec/ivlpp',root/'lib/ivl/vvp.tgt']if p.is_file()]
    return {str(p):sha(p)for p in paths}


def build_model(sources,interface,directory,*,tool='iverilog',vvp='vvp',uid=None,
                include_dirs=(),defines=(),jobs=1,timeout=2400):
    if type(timeout)is not int or not 1<=timeout<=14400:raise ValueError('invalid compile timeout')
    if not isinstance(jobs,int)or jobs<1:raise ValueError('invalid compile jobs')
    interface=schema(interface);directory=Path(directory).resolve();directory.mkdir(parents=True,exist_ok=False)
    if uid is not None:os.chown(directory,uid,uid)
    sources=[Path(p).resolve()for p in sources]
    if not sources or any(not p.is_file()for p in sources):raise ValueError('hardware source missing')
    if any(not isinstance(d,str)or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*(?:=[A-Za-z0-9_]+)?',d)for d in defines):raise ValueError('invalid compiler define')
    inputs={str(p):sha(p)for p in sources}
    driver=directory/'public_ports.v';driver.write_text(harness(interface));inputs[str(driver)]=sha(driver)
    plugin=Path(__file__).with_name('pin_event.vpi')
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
        storage_initialization='unknown-startup-storage-bits-zero-before-initial-processes',
        input_startup='explicit-initial-row-applied-after-processes-armed-time0-edges-visible')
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
        profile=dict(format=FORMAT,backend='iverilog-vvp',bytecode='hardware.vvp',bytecode_sha256=sha(bytecode),
            plugin='pin_event.vpi',plugin_sha256=sha(target),vvp=str(runner),vvp_tool_sha256=tool_files(runner),
            interface=interface,generated_CXX=False)
        artifact.write_text(json.dumps(profile,indent=2)+'\n');record['executable_sha256']=sha(artifact)
        record['bytecode_sha256']=profile['bytecode_sha256']
    record.update(exit_code=code,timed_out=timed,inputs_unchanged=intact,elapsed_seconds=time.time()-record['started_at'])
    (directory/'build.execution.json').write_text(json.dumps(record,indent=2)+'\n')
    if not intact:raise RuntimeError('trusted compiler inputs changed during model compilation: '+str(directory))
    if timed:raise CandidateError('candidate model compilation exceeded the shared intake/synthesis/model-build time budget')
    if code:raise RuntimeError('Icarus model compilation failed: '+str(directory))
    return artifact


class EventSimulation:
    MAX_TIME_FS=MAX_TIME_FS

    def __init__(self,executable,interface,initial_pins,*,diagnostic_directory=None,uid=None,timeout=120):
        self.interface=schema(interface);self.proc=None;self.response=None;self.diagnostics=None;self.directory=None
        self.time_fs=self.time_ps=self.cycles=0;self.timeout=timeout;self.buffer=b'';self.candidate_failed=False
        self.diagnostic_directory=Path(diagnostic_directory).resolve()if diagnostic_directory else None
        self.inputs=self.validate_pins(initial_pins)
        if set(self.inputs)!=set(self.interface['inputs']):raise ValueError('every initial public input must be explicit')
        artifact=Path(executable).resolve();profile=json.loads(artifact.read_text())
        if profile.get('format')!=FORMAT or profile.get('interface')!=self.interface:raise ValueError('model schema mismatch')
        for key in ['bytecode','plugin']:
            rel=Path(profile[key])
            if rel.is_absolute()or len(rel.parts)!=1 or rel.name in ['.','..']:raise ValueError('unsafe model dependency')
            if sha(artifact.parent/rel)!=profile[key+'_sha256']:raise ValueError('model dependency binding mismatch')
        if not all(sha(p)==h for p,h in profile['vvp_tool_sha256'].items()):raise ValueError('vvp tool changed')
        self.directory=tempfile.TemporaryDirectory(prefix='icarus-case-');Path(self.directory.name).chmod(0o755)
        self.diagnostics=(Path(self.directory.name)/'diagnostics.log').open('w+b')
        reader,writer=os.pipe()
        try:
            options={}if uid is None else dict(user=uid,group=uid,extra_groups=[])
            self.proc=subprocess.Popen([profile['vvp'],'-n','-M',str(artifact.parent),'-m','pin_event',
                str(artifact.parent/profile['bytecode']),'+reply_fd='+str(writer),
                '+public_inputs='+','.join(self.interface['inputs']),'+public_outputs='+','.join(self.interface['outputs'])],
                cwd=self.directory.name,stdin=subprocess.PIPE,stdout=self.diagnostics,stderr=self.diagnostics,
                pass_fds=(writer,),bufsize=0,**options)
            self.response=os.fdopen(reader,'rb',buffering=0);reader=None
        except BaseException:
            self.close();raise
        finally:
            os.close(writer)
            if reader is not None:os.close(reader)
        try:self._command('D '+' '.join(self.inputs[p]for p in self.interface['inputs']))
        except BaseException:self.close();raise

    def validate_pins(self,pins):
        if not isinstance(pins,dict):raise ValueError('pins must be an object')
        values={}
        for name,value in pins.items():
            if name not in self.interface['inputs']:raise ValueError('only public inputs may be driven')
            width=self.interface['inputs'][name]
            if type(value)is int and 0<=value<1<<width:values[name]=format(value,f'0{width}b')
            elif isinstance(value,str)and len(value)==width and not set(value)-set('01'):values[name]=value
            else:raise ValueError('binary inputs must fit their declared widths')
        return values

    def _ended(self,what):
        try:code=self.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:code=None
        self.candidate_failed=True
        return CandidateSimulationError(what+' (simulator status '+str(code)+')')

    def _command(self,line):
        payload=memoryview((line+'\n').encode())
        while payload:
            try:written=self.proc.stdin.write(payload)
            except (BrokenPipeError,OSError)as error:raise self._ended('candidate input pipe closed')from error
            if not written:raise self._ended('candidate input pipe closed')
            payload=payload[written:]
        timeout=min(self.timeout,CANDIDATE_HANG_TIMEOUT)if _candidate_hang_seen.is_set()else self.timeout
        deadline=time.monotonic()+timeout
        with selectors.DefaultSelector()as selector:
            selector.register(self.response,selectors.EVENT_READ)
            while b'\n'not in self.buffer:
                if not selector.select(max(0,deadline-time.monotonic())):
                    if self.proc.poll()is None:
                        _candidate_hang_seen.set();self.candidate_failed=True
                        raise CandidateSimulationError('candidate simulation did not respond within '+str(timeout)+' s')
                    raise self._ended('candidate simulation ended before reply')
                block=os.read(self.response.fileno(),65536)
                if not block:raise self._ended('candidate simulation ended before reply')
                self.buffer+=block
                if len(self.buffer)>8*1024*1024:raise RuntimeError('oversized Icarus response')
        raw,self.buffer=self.buffer.split(b'\n',1);fields=raw.decode('ascii').split()
        if len(fields)!=2+len(self.interface['outputs'])or fields[0]!='O':raise RuntimeError('invalid Icarus reply: '+raw.decode(errors='replace')[:200])
        timestamp=int(fields[1])
        if not self.time_fs<=timestamp<=MAX_TIME_FS:raise RuntimeError('invalid Icarus time')
        values={}
        for(name,width),bits in zip(self.interface['outputs'].items(),fields[2:]):
            bits=bits.lower()
            if len(bits)!=width or set(bits)-set('01xz'):raise RuntimeError('invalid Icarus output width/value')
            values[name]=bits if set(bits)&set('xz')else int(bits,2)
        self.time_fs=timestamp;self.time_ps=timestamp//1000
        self.snapshot=dict(outputs=values,time_fs=timestamp,time_ps=self.time_ps)
        return self.snapshot

    def drive(self,pins):
        changes=self.validate_pins(pins);values={**self.inputs,**changes}
        before=self.time_fs
        result=self._command('D '+' '.join(values[p]for p in self.interface['inputs']))
        if self.time_fs!=before:raise RuntimeError('pin drive advanced time')
        self.inputs=values;return result

    def advance_fs(self,fs):
        if type(fs)is not int or not 0<=fs<=MAX_TIME_FS-self.time_fs:raise ValueError('delay must fit nonnegative uint64 fs')
        target=self.time_fs+fs;result=self._command('A '+str(fs))
        if self.time_fs!=target:raise RuntimeError('Icarus did not reach requested time')
        return result

    def advance(self,ps):
        if type(ps)is not int or ps<0:raise ValueError('delay must be nonnegative integer ps')
        return self.advance_fs(ps*1000)

    def read(self):
        before=self.time_fs;result=self._command('R')
        if self.time_fs!=before:raise RuntimeError('read advanced time')
        return result

    def close(self):
        terminal_error=None
        if self.proc is not None:
            code=self.proc.poll()
            if code is not None and code != 0 and not self.candidate_failed:
                terminal_error=CandidateSimulationError('candidate model exited unexpectedly: '+str(code))
            if code is None:
                # All required samples have already crossed the private reply
                # pipe. A case owns no external side effects or durable state.
                # vvp may trap SIGTERM while blocked waiting for input, which
                # otherwise adds three seconds to every independent case.
                self.proc.kill();self.proc.wait()
            if self.proc.stdin:self.proc.stdin.close()
        if self.diagnostics is not None:
            self.diagnostics.flush()
            if self.diagnostic_directory:
                self.diagnostic_directory.mkdir(parents=True,exist_ok=True)
                name='model-'+str(self.proc.pid if self.proc else 'startup')+'.log'
                (self.diagnostic_directory/name).write_bytes(Path(self.diagnostics.name).read_bytes())
            self.diagnostics.close();self.diagnostics=None
        if self.response is not None:self.response.close();self.response=None
        if self.directory is not None:self.directory.cleanup();self.directory=None
        if terminal_error is not None:raise terminal_error

    def __enter__(self):return self
    def __exit__(self,*_):self.close()
