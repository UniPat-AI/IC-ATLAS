"""Trusted Icarus/vvp simulation of synthesized hardware, with no C++ build.

The startup policy matches binary-functional-v1: unknown initial storage bits
start at zero, while declared defined initial values and subsequent X/Z remain
visible. Unknown scored output bits fail comparison, never earn bit credit.
Compilation lives in iverilog_build.py; this module binds the pin-event plugin
and drives the compiled model.
"""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import tempfile
import time

import iverilog_build
from iverilog_build import FORMAT, MAX_TIME_FS, decode_output, harness, schema, sha, tool_files


class CandidateSimulationError(RuntimeError):
    """A candidate process stopped or failed to respond in this case."""



def build_model(sources,interface,directory,**options):
    """Compile the netlist and wrapper, binding the trusted pin_event.vpi into the model profile."""
    return iverilog_build.build_model(sources,interface,directory,
                                      plugin=Path(__file__).with_name('pin_event.vpi'),**options)


class EventSimulation:
    MAX_TIME_FS=MAX_TIME_FS

    def __init__(self,executable,interface,initial_pins,*,diagnostic_directory=None,uid=None,timeout=120):
        self.interface=schema(interface);self.proc=None;self.response=None;self.diagnostics=None;self.directory=None
        self.started=False
        self.time_fs=self.time_ps=self.cycles=0;self.timeout=timeout;self.buffer=b''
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
        self.started=True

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

    def _command(self,line):
        payload=memoryview((line+'\n').encode())
        while payload:
            try:written=self.proc.stdin.write(payload)
            except (BrokenPipeError,OSError)as error:raise self._stopped('candidate input pipe closed')from error
            if not written:raise self._stopped('candidate input pipe closed')
            payload=payload[written:]
        deadline=time.monotonic()+self.timeout
        with selectors.DefaultSelector()as selector:
            selector.register(self.response,selectors.EVENT_READ)
            while b'\n'not in self.buffer:
                if not selector.select(max(0,deadline-time.monotonic())):raise self._stopped('Icarus simulation response timeout',timed_out=True)
                block=os.read(self.response.fileno(),65536)
                if not block:raise self._stopped('candidate simulation ended before reply')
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

    def _stopped(self,message,*,timed_out=False):
        # A fixed trusted design is checked before untrusted compilation. Candidate startup,
        # signal exits, OOM, EOF/EPIPE and timeouts fail this case, including before its first reply.
        code=self.proc.poll()
        return CandidateSimulationError(message+'; exit='+str(code)+(' timeout='+str(self.timeout) if timed_out else ''))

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
        if self.proc is not None:
            if self.proc.poll()is None:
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

    def __enter__(self):return self
    def __exit__(self,*_):self.close()
