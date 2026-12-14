"""Reference-only Icarus simulation with caller-owned pins and simulation time."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import threading
from probe_stream import reap_process
from bundle_compile import compilation_sources, compilation_options

INTERFACE=json.loads(Path(__file__).with_name('native-interface.json').read_text())


class EventSimulation:
    def __init__(self,sources,initial_pins=None,cancelled=None,on_process=None):
        sources=compilation_sources(sources)
        self.proc=None;self.cycles=0
        self.cancelled = cancelled if cancelled is not None else threading.Event()
        self.on_process = on_process
        self.close_lock = threading.RLock()
        self.closed = False
        self.inputs={pin:'x'*width for pin,width in INTERFACE['inputs'].items()}
        self.inputs.update(self.validate_pins({} if initial_pins is None else initial_pins))
        self.directory=tempfile.TemporaryDirectory(prefix='native-reference-')
        ports=[f"reg [{w-1}:0] {p} = {w}'b{self.inputs[p]};" for p,w in INTERFACE['inputs'].items()]
        ports += [f'wire [{w-1}:0] {p};' for p,w in INTERFACE['outputs'].items()]
        connections=', '.join(f'.{p}({p})' for p in [*INTERFACE['inputs'],*INTERFACE['outputs']])
        harness='\n'.join(['`timescale 1fs/1fs','module oracle_tb;',*ports,f'dut model({connections});','endmodule'])
        directory=Path(self.directory.name);(directory/'harness.v').write_text(harness)
        try:
            argv=['/opt/ppa-cad/bin/iverilog','-g2012','-gno-specify','-s','oracle_tb','-o','native.vvp',
                  *shlex.split(compilation_options(sources)),
                  *[str(Path(p).resolve()) for p in sources],'harness.v']
            cache=Path('/scratch/pin-cache');cache.mkdir(exist_ok=True)
            key=hashlib.sha256(repr(argv).encode()+harness.encode()+b''.join(Path(p).read_bytes()for p in sources)).hexdigest()
            saved=cache/(key+'.vvp')
            if not saved.is_file():
                if self.cancelled.is_set():raise RuntimeError('operation cancelled')
                with open(directory/'compile.stdout','wb') as out, open(directory/'compile.stderr','wb') as err:
                    self.proc=subprocess.Popen(argv,cwd=directory,stdout=out,stderr=err,start_new_session=True)
                    if self.on_process is not None:self.on_process(self.proc)
                    if self.cancelled.is_set():self.proc.kill()
                    if self.proc.wait():raise RuntimeError('reference native compilation failed')
                if self.cancelled.is_set():raise RuntimeError('operation cancelled')
                destination=cache/(key+'.tmp')
                destination.write_bytes((directory/'native.vvp').read_bytes())
                destination.chmod(0o400);destination.replace(saved)
            if (directory/'native.vvp').exists():(directory/'native.vvp').unlink()
            (directory/'native.vvp').symlink_to(saved)
            if self.cancelled.is_set():raise RuntimeError('operation cancelled')
            self.proc=subprocess.Popen(['/opt/ppa-cad/bin/vvp','-n','-M',str(Path(__file__).parent),'-m','reference_event','native.vvp',
                  '+public_inputs='+','.join(INTERFACE['inputs']),'+public_outputs='+','.join(INTERFACE['outputs'])],
                  cwd=directory,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                  text=True,bufsize=1,start_new_session=True)
            if self.on_process is not None:self.on_process(self.proc)
            if self.cancelled.is_set():self.proc.kill()
            self.snapshot=self._read()
            os.utime(saved,None)
            # Each vvp has loaded its own immutable model before eviction; cached code never holds state.
            for obsolete in sorted(cache.glob('*.vvp'),key=lambda p:p.stat().st_mtime_ns)[:-8]:
                if obsolete!=saved:obsolete.unlink(missing_ok=True)
        except BaseException:self.close();raise

    def _read(self):
        while line:=self.proc.stdout.readline(65536):
            if not line.startswith('CPROBE '):continue
            _,precision,ticks,*values=line.split()
            self.precision=int(precision);self.ticks=int(ticks)
            if self.precision != -15:raise RuntimeError('native precision must be exactly 1 fs')
            self.time_ps=self.ticks//10**(-12-self.precision)
            self.time_fs=self.ticks*10**(self.precision+15)
            if len(values)!=len(INTERFACE['outputs']):raise RuntimeError('native output schema mismatch')
            outputs={}
            for (pin,width),value in zip(INTERFACE['outputs'].items(),values):
                value=value.lower()
                if set(value)-set('01xz') or len(value)>width:raise RuntimeError('invalid native output')
                value=value.rjust(width,value[0] if value[0] in 'xz' else '0')
                outputs[pin]=value if set(value)&set('xz') else int(value,2)
            return {'outputs':outputs,'time_ps':self.time_ps,'time_fs':self.time_fs}
        raise RuntimeError('native reference simulation ended')

    def _command(self,line):
        if self.cancelled.is_set():raise RuntimeError('operation cancelled')
        self.proc.stdin.write(line+'\n');self.proc.stdin.flush()
        self.snapshot=self._read()
        return self.snapshot

    def validate_pins(self,pins):
        if not isinstance(pins,dict):raise ValueError('pins must be an object')
        changes={}
        for pin,value in pins.items():
            if pin not in INTERFACE['inputs']:raise ValueError('only public input pins may be driven')
            width=INTERFACE['inputs'][pin]
            if type(value) is int and 0<=value<1<<width:bits=format(value,f'0{width}b')
            elif isinstance(value,str) and len(value)==width and not(set(value.lower())-set('01')):bits=value.lower()
            else:raise ValueError('input must fit its public width or be a full-width binary string')
            changes[pin]=bits
        return changes

    def drive(self,pins):
        self.inputs.update(self.validate_pins(pins))
        return self._command('D '+' '.join(self.inputs.values()))

    def advance(self,ps):
        if type(ps) is not int or ps<0:raise ValueError('simulation delay must be a nonnegative integer number of ps')
        return self.advance_fs(ps*1000)

    def advance_fs(self,fs):
        if type(fs) is not int or fs<0:raise ValueError('simulation delay must be a nonnegative integer number of fs')
        ticks=fs//10**(self.precision+15)
        if self.ticks+ticks>=1<<64:raise ValueError('simulation time exceeds the simulator 64-bit time representation')
        return self._command('A '+str(ticks))

    def read(self):return self._command('R')

    def close(self):
        self.cancelled.set()
        with self.close_lock:
            process = self.proc
            if process is not None:
                reap_process(process)
                for stream in (getattr(process,'stdin',None),getattr(process,'stdout',None)):
                    if stream is not None:
                        try:stream.close()
                        except (BrokenPipeError,OSError,ValueError):pass
            self.directory.cleanup()
            self.closed = True


def dispatch_native(sim,request):
    events=request.get('events') if request['op']=='events' else [request]
    if not isinstance(events,list):raise ValueError('events must be a list')
    # Validate the entire batch before advancing any time or changing any pin.
    total_fs=sim.time_fs
    for event in events:
        if not isinstance(event,dict):raise ValueError('event must be an object')
        op=event.get('op')
        allowed={'drive':{'op','pins'},'advance':{'op','fs'},'read':{'op'}}
        if not isinstance(op,str) or op not in allowed:raise ValueError('event operation must be drive, advance or read')
        extra=set(event)-allowed[op]
        if request['op']!='events':extra.discard('session')
        if extra:raise ValueError('unexpected event field')
        if op=='drive':sim.validate_pins(event.get('pins'))
        elif op=='advance':
            fs=event.get('fs')
            if type(fs) is not int or fs<0:raise ValueError('delay must be a nonnegative integer fs')
            total_fs+=fs
            if total_fs>=1<<64:raise ValueError('time exceeds simulator 64-bit representation')
        elif op!='read':raise ValueError('event operation must be drive, advance or read')
    snapshots=[]
    for event in events:
        if event['op']=='drive':snapshots.append(sim.drive(event['pins']))
        elif event['op']=='advance':snapshots.append(sim.advance_fs(event['fs']))
        else:snapshots.append(sim.read())
    return {'samples':snapshots,'time_fs':sim.time_fs,'outputs':sim.snapshot['outputs']} if request['op']=='events' else snapshots[0]
