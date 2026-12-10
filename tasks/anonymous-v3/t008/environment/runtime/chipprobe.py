"""Reference-only pin transport. See /app/OBSERVE.md."""
import json, os, socket, time, io, math
SOCKET=os.environ.get("PROBE_SOCKET","/run/oracle/probe.sock")
FIXED_CONFIGURATION={'C0':0}
CFG_KEYS=('C0',)
REQUEST_PINS=('raddr','waddr','wdata','we','re')
SRAM_SHAPES=((9,34),(8,36),(7,34))
INPUT_PORTS=('rst','input0','input1','input2','input3')
OUTPUT_FIELDS=(('output0',),('output1',),('output2',),('output3',),('output4',),('output2',),
               *((('sram%d_%s'%(k,pin),) for k in range(3) for pin in REQUEST_PINS)),
               *((('sram%d_%s'%(k,pin),) for k in range(3) for pin in REQUEST_PINS)),
               ('sram0_rdata',),('sram1_rdata',),('sram2_rdata',),('sram0_rdata',),('sram1_rdata',),('sram2_rdata',))
SAMPLE4_FIELDS=frozenset([5,*range(6,21),36,37,38])
PORT_WIDTHS={'clk':1,'rst':1,'input0':1,'input1':16,'input2':16,'input3':1,
             'output0':1,'output1':1,'output2':1,'output3':16,'output4':16}
for _k,(_a,_w) in enumerate(SRAM_SHAPES):
    PORT_WIDTHS.update({'sram%d_we'%_k:1,'sram%d_waddr'%_k:_a,'sram%d_wdata'%_k:_w,'sram%d_re'%_k:1,'sram%d_raddr'%_k:_a,'sram%d_rdata'%_k:_w})
OUTPUT_WIDTHS=tuple(PORT_WIDTHS[names[0]] for names in OUTPUT_FIELDS)
class ProbeError(RuntimeError):pass

def encode_row(cfg, field0=0, field1=0, field2=0, field3=0, field4=0):
    if cfg!=FIXED_CONFIGURATION:raise ValueError('unsupported configuration')
    if any(type(v)is not int or v not in (0,1) for v in (field0,field1,field4)):raise ValueError('fields 0, 1 and 4 need binary integers')
    if any(type(v)is not int or not -32768<=v<=32767 for v in (field2,field3)):raise ValueError('fields 2..3 need signed 16-bit integers')
    return f'{field0} {field1} {field2&65535:04x} {field3&65535:04x} {field4}'

def stimulus(cfg,rows):
    if cfg!=FIXED_CONFIGURATION:raise ValueError('unsupported configuration')
    return '#config C0=0\n'+''.join(r+'\n' for r in rows)

def _signed(bits):
    value=int(bits,2)
    return value-(1<<len(bits)) if bits[0]=='1' else value

def decode_row(cfg,line):
    if cfg!=FIXED_CONFIGURATION:raise ValueError('unsupported configuration')
    fields=line.split()
    if len(fields)!=len(OUTPUT_WIDTHS) or any(len(value)!=width or set(value)-set('01x') for value,width in zip(fields,OUTPUT_WIDTHS)):raise ValueError('bad output row')
    result={'sample4':{},'sample9':{}}
    for index,(field,names) in enumerate(zip(fields,OUTPUT_FIELDS)):
        sample=result['sample4' if index in SAMPLE4_FIELDS else 'sample9'];position=0
        for name in names:
            width=PORT_WIDTHS[name];sample[name]=field[position:position+width];position+=width
        assert position==len(field)
    for phase in ('sample4','sample9'):
        result[phase+'_signed']={name:None if 'x' in bits else _signed(bits) for name,bits in result[phase].items()}
        result[phase+'_unsigned']={name:None if 'x' in bits else int(bits,2) for name,bits in result[phase].items()}
    return result

def _connect():
    conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
    conn.connect(SOCKET)
    return conn

def info():
    with _connect() as conn:
        conn.sendall(b'{"op":"info"}\n')
        return json.loads(conn.makefile('rb').readline())

def _error_message(reply):
    message=reply.get('error','reference operation failed')
    if reply.get('recovery'):
        message+=': '+reply['recovery']
    return message

def _transfer(source,sink,op,token=None,wait=0.0):
    if not math.isfinite(wait) or wait<0:
        raise ValueError('wait must be a finite nonnegative number')
    start=source.tell()
    retry_until=time.monotonic()+wait
    delay=.05
    while True:
        source.seek(start)
        request={'op':op}
        if token is not None:
            request['session']=token
        with _connect() as conn:
            conn.sendall(json.dumps(request).encode('ascii')+b'\n')
            while True:
                chunk=source.read(65536)
                if not chunk:
                    break
                if isinstance(chunk,str):
                    chunk=chunk.encode('ascii')
                conn.sendall(json.dumps({'bytes':len(chunk)}).encode('ascii')+b'\n')
                conn.sendall(chunk)
            conn.sendall(b'{"bytes":0}\n')
            with conn.makefile('rb') as stream:
                head=json.loads(stream.readline() or b'{}')
                if not head.get('ok'):
                    if head.get('error')=='busy' and time.monotonic()<retry_until:
                        time.sleep(min(delay,max(0,retry_until-time.monotonic())))
                        delay=min(1.0,delay*1.5)
                        continue
                    raise ProbeError(_error_message(head))
                for line in stream:
                    if line.startswith(b'#end '):
                        end=json.loads(line[5:])
                        if end.get('status')!='ok' or end.get('rows_out')!=head['rows']:
                            raise ProbeError('reference operation failed')
                        return {**head,**end} if op=='step_stream' else end
                    sink(line)
                raise ProbeError('connection closed before the operation finished')

def run_source(source,sink,wait=0.0):
    """Stream a seekable binary source to the reference; emit output to sink(bytes)."""
    return _transfer(source,sink,'run_stream',wait=wait)

def run_stream(text,sink,wait=0.0):
    """String convenience input; output is streamed. Input RAM is caller-sized."""
    return run_source(io.BytesIO(text.encode('ascii')),sink,wait)

def run(text,wait=0.0):
    """String convenience result; RAM grows with returned text."""
    chunks=[]
    run_stream(text,chunks.append,wait)
    return b''.join(chunks).decode('ascii')

def run_file(stim_path,out_path,wait=0.0):
    """Bounded-buffer file input and output, independent of total file size."""
    with open(stim_path,'rb') as source,open(out_path,'wb') as target:
        return run_source(source,target.write,wait)

def parse_config(text):
    for line in text.splitlines():
        if line.startswith('#config'):
            if line!='#config C0=0':
                raise ValueError('unsupported configuration')
            return dict(FIXED_CONFIGURATION)
    raise ValueError('missing #config line')

def _input_rows(source):
    configured=False
    while True:
        raw=source.readline(512)
        if not raw:
            break
        if not raw.isascii():
            raise ValueError('stimulus must be ASCII')
        if raw.startswith(b'#') and (configured or not raw.startswith(b'#config')):
            while raw and not raw.endswith(b'\n'):
                raw=source.readline(65536)
                if not raw.isascii():
                    raise ValueError('stimulus must be ASCII')
            continue
        if len(raw)==512 and not raw.endswith(b'\n'):
            raise ValueError('bad input row')
        line=raw.decode('ascii').rstrip('\n').rstrip('\r')
        if not line:
            continue
        if not configured:
            if line!='#config C0=0':
                raise ValueError('unsupported configuration')
            configured=True
            continue
        fields=line.split()
        if len(fields)!=len(INPUT_PORTS):
            raise ValueError('bad input row')
        yield fields
    if not configured:
        raise ValueError('missing #config line')

def write_vcd_stream(stim_source,out_source,path):
    """Format the same port samples using bounded file/row buffers; no simulation."""
    codes={name:'s'+str(index) for index,name in enumerate(PORT_WIDTHS)}
    observed=iter(out_source)
    with open(path,'w') as target:
        target.write('$timescale 1ns $end\n$scope module dut $end\n')
        for name,width in PORT_WIDTHS.items():
            target.write(f'$var wire {width} {codes[name]} {name} $end\n')
        target.write('$upscope $end\n$enddefinitions $end\n')
        def values(t,items):
            target.write(f'#{t}\n')
            for name,bits in items.items():
                target.write(f'b{bits} {codes[name]}\n')
        count=0
        for index,fields in enumerate(_input_rows(stim_source)):
            row=next(observed,None)
            if row is None:
                raise ValueError('input/output row count mismatch')
            if isinstance(row,bytes):
                row=row.decode('ascii')
            sample=decode_row(FIXED_CONFIGURATION,row)
            data={'clk':'0'}
            for column,name in enumerate(INPUT_PORTS):
                data[name]=f'{int(fields[column],16):016b}' if column in (2,3) else fields[column]
            t=10*index
            values(t,data);values(t+4,sample['sample4']);values(t+5,{'clk':'1'})
            values(t+9,sample['sample9'])
            count=index+1
        if next(observed,None) is not None:
            raise ValueError('input/output row count mismatch')
        values(10*count,{'clk':'0'})

def write_vcd(stim_text,out_text,path):
    """String convenience formatter; file callers can use write_vcd_file."""
    return write_vcd_stream(io.BytesIO(stim_text.encode('ascii')),io.StringIO(out_text),path)

def write_vcd_file(stim_path,out_path,path):
    with open(stim_path,'rb') as source,open(out_path,'rb') as observed:
        return write_vcd_stream(source,observed,path)

def _session_rpc(op,token=None):
    request={'op':op}
    if token is not None:
        request['session']=token
    with _connect() as conn:
        conn.sendall(json.dumps(request).encode('ascii')+b'\n')
        with conn.makefile('rb') as source:
            reply=json.loads(source.readline() or b'{}')
    if not reply.get('ok'):
        raise ProbeError(_error_message(reply))
    return reply

def open_session():
    return _session_rpc('open')['session']

def read_session(token):
    return _session_rpc('read',token)

def close_session(token):
    return _session_rpc('close',token)

def sessions():
    return _session_rpc('sessions')['sessions']

def close_all():
    return _session_rpc('close_all')['closed']

def cancel():
    """Explicitly cancel the task's current batch or session and confirm cleanup."""
    return _session_rpc('cancel')['closed']

def step_source(token,source,sink):
    return _transfer(source,sink,'step_stream',token=token)

def step_stream(token,text,sink):
    return step_source(token,io.BytesIO(text.encode('ascii')),sink)

def step_file(token,stim_path,out_path):
    with open(stim_path,'rb') as source,open(out_path,'wb') as target:
        return step_source(token,source,target.write)

def step(token,text):
    output=[]
    step_stream(token,text,output.append)
    return b''.join(output).decode('ascii')
