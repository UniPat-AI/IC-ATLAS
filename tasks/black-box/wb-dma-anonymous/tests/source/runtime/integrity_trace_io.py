"""Independent reader for authenticated four-state per-sample private traces."""
import gzip,hashlib,json,re
from pathlib import Path
FORMAT='pin-four-state-v1'
MAGIC=b'CHIP-PIN-FOUR-STATE-V1 '

def header(interface, input_pins=None):
    inputs={n:w for n,w in interface['inputs'].items()if n!='clk'} if input_pins is None else {n:interface['inputs'][n]for n in input_pins}
    schema=[inputs,interface['outputs']]
    return MAGIC+hashlib.sha256(json.dumps(schema,separators=(',',':')).encode()).hexdigest().encode()+b'\n'

def known_bits(value,width):
    if type(value)is int and 0<=value<1<<width:return value,(1<<width)-1
    if not isinstance(value,str)or len(value)!=width or set(value)-set('01xz'):raise ValueError('invalid observed output')
    bits=mask=0
    for digit in value:bits=bits*2+(digit=='1');mask=mask*2+(digit in '01')
    return bits,mask

def output_bits(value,mask,width):
    return ''.join(str((value>>b)&1)if(mask>>b)&1 else'x'for b in reversed(range(width)))

def trace_rows(directory,trace,interface,*,input_pins=None):
    if trace.get('format')!=FORMAT or type(trace.get('cycles'))is not int or trace['cycles']<=0:raise ValueError('invalid four-state trace metadata')
    inputs={n:w for n,w in interface['inputs'].items()if n!='clk'} if input_pins is None else {n:interface['inputs'][n]for n in input_pins}
    outputs=interface['outputs'];root=Path(directory).resolve();path=(root/trace['file']).resolve()
    if not path.is_relative_to(root)or not path.is_file():raise ValueError('trace path escapes hidden directory')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=trace['sha256']:raise ValueError('trace checksum mismatch')
    with gzip.open(path,'rb')as stream:
        if stream.readline()!=header(interface,list(inputs)):raise ValueError('trace header/interface mismatch')
        for _ in range(trace['cycles']):
            line=stream.readline()
            if not line.endswith(b'\n')or line.count(b' | ')!=1:raise ValueError('truncated/noncanonical four-state trace row')
            left,right=line[:-1].split(b' | ');fields=left.split(b' ');words=right.split(b' ')
            if len(fields)!=len(inputs)or len(words)!=len(outputs):raise ValueError('trace row arity mismatch')
            values=[]
            for field,width in zip(fields,inputs.values()):
                if not re.fullmatch(rb'0|[1-9][0-9]*',field):raise ValueError('noncanonical decimal input')
                number=int(field)
                if number>=1<<width:raise ValueError('out-of-range input')
                values.append(number)
            result=[]
            for field,width in zip(words,outputs.values()):
                if len(field)!=width or field.strip(b'01x'):raise ValueError('invalid four-state reference word')
                result.extend(known_bits(field.decode(),width))
            yield values,result
        if stream.read(1):raise ValueError('extra trace rows')
