"""Reference-only Icarus simulation with caller-owned pins and simulation time."""
import json
from pathlib import Path
import shlex
import subprocess
import tempfile

from output_qualification import qualify_outputs

INTERFACE=json.loads(Path(__file__).with_name('interface.json').read_text())


class EventSimulation:
    def __init__(self,sources,initial_pins=None):
        sources=[Path(path).resolve() for path in sources]
        self.proc=None;self.cycles=0
        # Caller owns every pin. The designated four-state input fields also accept full-width four-state strings.
        if not isinstance(initial_pins,dict):raise ValueError('open needs initial_pins: an object giving every public input a 0/1 value')
        missing=[pin for pin in INTERFACE['inputs'] if pin not in initial_pins]
        if missing:raise ValueError('initial_pins must give every public input; missing: '+', '.join(missing))
        given=self.validate_pins(initial_pins)
        self.inputs={pin:given[pin] for pin in INTERFACE['inputs']}  # interface order: drive() sends values positionally
        self.directory=tempfile.TemporaryDirectory(prefix='native-reference-')
        ports=[f"reg [{w-1}:0] {p} = {w}'b{self.inputs[p]};" for p,w in INTERFACE['inputs'].items()]
        ports += [f'wire [{w-1}:0] {p};' for p,w in INTERFACE['outputs'].items()]
        connections=', '.join(f'.{p}({p})' for p in [*INTERFACE['inputs'],*INTERFACE['outputs']])
        harness='\n'.join(['`timescale 1fs/1fs','module oracle_tb;',*ports,f'dut model({connections});','endmodule'])
        directory=Path(self.directory.name);(directory/'harness.v').write_text(harness)
        try:
            argv=['iverilog','-g2012','-gno-strict-declaration','-gno-specify','-DTETRAMAX','-s','oracle_tb','-o','native.vvp',
                  *[str(Path(p).resolve()) for p in sources],'harness.v']
            # Compilation is startup, not a probe operation. Diagnostics spill to disk.
            with (directory/'compile.stdout').open('w+b') as stdout, (directory/'compile.stderr').open('w+b') as stderr:
                compiled=subprocess.run(argv,cwd=directory,stdout=stdout,stderr=stderr,timeout=120)
                if compiled.returncode:
                    stderr.seek(0,2);stderr.seek(max(0,stderr.tell()-2000))
                    raise RuntimeError('reference native compilation failed: '+stderr.read(2000).decode(errors='replace'))
            self.proc=subprocess.Popen(['vvp','-n','-M',str(Path(__file__).parent),'-m','reference_event','native.vvp',
                  '+public_inputs='+','.join(INTERFACE['inputs']),'+public_outputs='+','.join(INTERFACE['outputs'])],
                  cwd=directory,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                  text=True,bufsize=1)
            self.snapshot=self._read()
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
            return {'outputs':qualify_outputs(outputs),'time_ps':self.time_ps,'time_fs':self.time_fs}
        raise RuntimeError('native reference simulation ended')

    def _command(self,line):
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
            elif isinstance(value,str) and len(value)==width and not(set(value)-set('01')):bits=value
            elif (pin in INTERFACE['four_state_inputs']) and isinstance(value,str) and len(value)==width and not(set(value.lower())-set('01xz')):
                bits=value.lower()
            elif isinstance(value,str) and len(value)==width and not(set(value.lower())-set('01xz')):
                raise ValueError(pin+': X/Z input values are outside the task contract; drive 0 or 1')
            else:raise ValueError(pin+': input must be an integer that fits its public width or a full-width 0/1 string')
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
        if self.proc is not None:
            if self.proc.stdin:
                self.proc.stdin.close()
            if self.proc.poll() is None:
                try:self.proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
                    try:self.proc.wait(timeout=3)
                    except subprocess.TimeoutExpired:self.proc.kill();self.proc.wait()
            if self.proc.stdout:self.proc.stdout.close()
        self.directory.cleanup()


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
