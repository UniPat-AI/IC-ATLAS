"""Record and compare every reference-defined output bit at the native sample."""
import gzip,hashlib,json,time
from pathlib import Path
from integrity_trace_io import FORMAT,header,known_bits,output_bits,trace_rows

def _interface(inputs,outputs):
    declared=json.loads(Path(__file__).with_name('interface.json').read_text())
    return {'inputs':{n:declared['inputs'][n]for n in inputs},'outputs':outputs}

def layout(inputs,outputs):return header(_interface(inputs,outputs)),None

class Recorder:
    def __init__(self,sim,path,inputs,outputs):
        self.sim,self.path,self.inputs,self.outputs=sim,Path(path),inputs,outputs
        self.interface=_interface(inputs,outputs);self.cycles=0
    def __enter__(self):
        self.path.parent.mkdir(parents=True,exist_ok=True);self.file=self.path.open('wb')
        self.stream=gzip.GzipFile(filename='',mode='wb',fileobj=self.file,mtime=0);self.stream.write(header(self.interface));return self
    def step(self,values):
        out=self.sim.step(values)
        words=[output_bits(*known_bits(out[n],w),w)for n,w in self.outputs.items()]
        self.stream.write((' '.join(map(str,values))+' | '+' '.join(words)+'\n').encode());self.cycles+=1;return out
    def __exit__(self,*_):self.stream.close();self.file.close()
    def metadata(self):
        if not self.cycles:raise ValueError('empty reference trace')
        return {'format':FORMAT,'file':'traces/'+self.path.name,'cycles':self.cycles,'sha256':hashlib.sha256(self.path.read_bytes()).hexdigest()}

class ReplayTimeout(RuntimeError):pass

def replay(sim,directory,trace,inputs,outputs,*,wall_timeout=90,deadline=None):
    limit=time.monotonic()+wall_timeout
    if deadline is not None:limit=min(limit,deadline)
    sim.deadline=limit
    for cycle,(values,fields)in enumerate(trace_rows(directory,trace,_interface(inputs,outputs),input_pins=inputs)):
        if time.monotonic()>limit:raise ReplayTimeout('cycle %d: the case reached its wall-clock limit'%cycle)
        out=sim.step(values)
        for i,(name,width)in enumerate(outputs.items()):
            expected,mask=fields[2*i:2*i+2];actual,actual_mask=known_bits(out[name],width)
            if actual_mask&mask!=mask or(actual^expected)&mask:
                return {'passed':False,'cycles':cycle+1,'reason':f'cycle {cycle}: {name} differs',
                    'mismatch':{'cycle':cycle,'port':name,'expected':expected,'known_mask':mask,'actual':out[name]}}
    return {'passed':True,'cycles':trace['cycles'],'reason':'all defined output bits match every cycle'}

def validate_trace(directory,trace,inputs,outputs):
    for _ in trace_rows(directory,trace,_interface(inputs,outputs),input_pins=inputs):pass
