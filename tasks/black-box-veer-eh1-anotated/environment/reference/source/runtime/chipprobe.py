"""Streaming pin client. A session keeps one chip across calls until explicit close."""
from pathlib import Path
import itertools
import json
import os
import socket
import tempfile
import ports

CONTROL_BYTES=16777216
BUFFER_BYTES=65536

class ProbeError(RuntimeError):
    def __init__(self,result):
        self.result=result
        super().__init__(result.get('error','probe request failed'))

def _json(stream):
    line=stream.readline(CONTROL_BYTES+1)
    if not line.endswith(b'\n') or len(line)>CONTROL_BYTES:
        raise ProbeError({'error':'incomplete or oversized control response'})
    value=json.loads(line)
    if type(value) is not dict:
        raise ProbeError({'error':'invalid control response'})
    return value

def _encode(value):
    data=json.dumps(value,separators=(',',':'),allow_nan=False).encode('ascii')+b'\n'
    if len(data)>CONTROL_BYTES:
        raise ValueError('control request exceeds 16777216 bytes including LF')
    return data

def scan_file(path):
    count=0
    with Path(path).open('rb') as source:
        while True:
            row=source.readline(ports.INTERFACE['input_bits']+2)
            if not row:break
            if not row.endswith(b'\n'):raise ValueError('input rows require final LF')
            ports.validate_row(row[:-1].decode('ascii'),'input')
            count+=1
    if not count:raise ValueError('at least one complete input row is required')
    return count

class Probe:
    def __init__(self,socket_path=None):
        self.socket_path=socket_path or os.environ.get('PROBE_SOCKET','/run/oracle/probe.sock')
        self.last_run_token=None
    def connect(self):
        conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        try:
            conn.connect(self.socket_path)
            return conn
        except BaseException:
            conn.close()
            raise
    def request(self,value):
        encoded=_encode(value)
        with self.connect() as conn:
            conn.sendall(encoded)
            with conn.makefile('rb') as stream:result=_json(stream)
        if result.get('ok') is not True:raise ProbeError(result)
        return result
    def info(self):return self.request({'op':'info'})['info']
    def sessions(self):return self.request({'op':'list'})['list']
    def open(self):return Session(self,self.request({'op':'open'})['token'])
    def session(self,token):return Session(self,token)
    def close(self,token):return self.request({'op':'close','token':token})
    def stream_file(self,path,*,token=None):
        """Yield bounded lines; exhausting the iterator consumes completion. Early close cancels."""
        path=Path(path);rows=scan_file(path)
        request={'op':'run' if token is None else 'append','rows':rows}
        if token is not None:request['token']=token
        with self.connect() as conn:
            conn.sendall(_encode(request))
            with conn.makefile('rb') as stream:
                ready=_json(stream)
                if ready.get('ok') is not True or ready.get('ready') is not True:raise ProbeError(ready)
                if token is None:self.last_run_token=ready['token']
                with path.open('rb') as source:
                    for block in iter(lambda:source.read(BUFFER_BYTES),b''):conn.sendall(block)
                received=0
                while True:
                    line=stream.readline(CONTROL_BYTES+1)
                    if not line.endswith(b'\n') or len(line)>CONTROL_BYTES:
                        raise ProbeError({'error':'output stream ended without completion'})
                    if line.startswith(b'{'):
                        final=json.loads(line)
                        if final.get('ok') is not True:raise ProbeError(final)
                        if final.get('rows')!=rows or received!=rows:
                            raise ProbeError({'error':'output sample count differs'})
                        return final
                    ports.validate_row(line[:-1].decode('ascii'),'output');received+=1
                    if received>rows:raise ProbeError({'error':'extra output sample'})
                    yield line
    def run_file(self,path,sink,*,token=None):
        iterator=self.stream_file(path,token=token)
        try:
            while True:
                try:line=next(iterator)
                except StopIteration as complete:return complete.value
                sink.write(line)
        finally:iterator.close()
    def run_rows(self,rows,sink,*,token=None):
        """Spool a row iterator to disk, then stream the same rows and responses."""
        root=Path(os.environ.get('CHIPPROBE_SPOOL_DIR','/app/.probe-spool'))
        root.mkdir(parents=True,exist_ok=True,mode=0o700)
        with tempfile.TemporaryDirectory(prefix='rows-',dir=root) as work:
            path=Path(work)/'input.bits'
            with path.open('wb') as dest:
                for row in rows:
                    if isinstance(row,dict):row=ports.pack(row,'input')
                    if isinstance(row,bytes):row=row.decode('ascii')
                    ports.validate_row(row,'input');dest.write(row.encode('ascii')+b'\n')
            return self.run_file(path,sink,token=token)
    def run_jsonl(self,source,sink,*,token=None):
        def rows():
            while True:
                line=source.readline(CONTROL_BYTES+1)
                if not line:return
                if not line.endswith(b'\n') or len(line)>CONTROL_BYTES:
                    raise ValueError('named input row exceeds the line format boundary or lacks LF')
                yield ports.pack(json.loads(line),'input')
        return self.run_rows(rows(),sink,token=token)

class Session:
    def __init__(self,probe,token):self.probe,self.token,self.closed=probe,token,False
    def append_file(self,path,sink):
        if self.closed:raise ValueError('session is closed')
        return self.probe.run_file(path,sink,token=self.token)
    def append_rows(self,rows,sink):
        if self.closed:raise ValueError('session is closed')
        return self.probe.run_rows(rows,sink,token=self.token)
    def read(self):
        if self.closed:raise ValueError('session is closed')
        return self.probe.request({'op':'read','token':self.token})
    def close(self):
        if self.closed:return
        result=self.probe.close(self.token);self.closed=True
        return result
    def __enter__(self):return self
    def __exit__(self,*unused):self.close()

def write_vcd(stimulus,observed,destination,*,start_row=0):
    """Export only supplied input rows and captured output samples, in streaming order."""
    if type(start_row) is not int or start_row<0:raise ValueError('start_row must be nonnegative')
    def code(index):
        text=''
        while True:
            text=chr(33+index%94)+text;index=index//94-1
            if index<0:return text
    fields=ports.INTERFACE['ports'];codes={p['name']:code(i) for i,p in enumerate(fields)};last={}
    with Path(destination).open('w',encoding='ascii') as out,Path(stimulus).open('rb') as inp,Path(observed).open('rb') as obs:
        out.write('$timescale 1ps $end\n$scope module chip $end\n')
        for p in fields:out.write('$var wire %d %s %s $end\n'%(p['width'],codes[p['name']],p['name']))
        out.write('$upscope $end\n$enddefinitions $end\n#0\n')
        def emit(row,direction):
            for p in fields:
                if p['direction']!=direction:continue
                bits=row[p['row_offset']:p['row_offset']+p['width']]
                if last.get(p['name'])==bits:continue
                last[p['name']]=bits
                out.write((bits+codes[p['name']] if p['width']==1 else 'b'+bits+' '+codes[p['name']])+'\n')
        emit(('0' if start_row==0 else 'x')*ports.INTERFACE['input_bits'],'input')
        emit('x'*ports.INTERFACE['output_bits'],'output');count=0
        for i,(a,b) in enumerate(itertools.zip_longest(inp,obs)):
            if a is None or b is None or not a.endswith(b'\n') or not b.endswith(b'\n'):
                raise ValueError('VCD inputs require equal complete row counts')
            a,b=a[:-1].decode('ascii'),b[:-1].decode('ascii')
            ports.validate_row(a,'input');ports.validate_row(b,'output')
            out.write('#%d\n'%((1+25*(start_row+i))*1000));emit(a,'input')
            out.write('#%d\n'%((26+25*(start_row+i))*1000));emit(b,'output');count+=1
    return count
