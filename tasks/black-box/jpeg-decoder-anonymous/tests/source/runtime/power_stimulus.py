"""Private power-only estimate of unknown SRAM read data on a fixed hidden pin history.

The four sram<k>_rdata words of every stimulus row are the recorded outputs of the SRAMs. Every x/X bit in them is
estimated as 0 for power measurement only. Host fields, z bits, row count, timing and sample order are unchanged.
This is not a candidate-feedback memory model and never rewrites any VCD.
"""
from pathlib import Path
import hashlib,json,re

RULE = 'chip-power-only-sram-read-data-x-to-0-v1'
WIDTHS = [8, 32, 32, 32]
HERE=Path(__file__).resolve().parent

def sha(path):
    with Path(path).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def signature(p):
    s=p.stat();return s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns
def project(source,emit,*,fill='0',seed=0):
    if fill!='0' or seed!=0:raise ValueError('official P accepts the fixed zero estimate only')
    source=Path(source);before=signature(source)
    changed=z_preserved=rows=0
    raw_hash=hashlib.sha256();power_hash=hashlib.sha256()
    with source.open('rb')as inputs:
        for cycle,line in enumerate(inputs):
            raw_hash.update(line);fields=line.rstrip(b'\n').split(b' ')
            if len(fields)!=1+len(WIDTHS) or line!=b' '.join(fields)+b'\n'or re.fullmatch(b'[0-9a-fA-F]{10}',fields[0])is None:
                raise ValueError('exact complete native row required')
            output=[fields[0]]
            for word,width in zip(fields[1:],WIDTHS):
                text=word.decode('ascii')
                if len(text)!=width or not set(text)<=set('01xXzZ'):raise ValueError('SRAM read data width/alphabet changed')
                z_preserved+=text.lower().count('z');changed+=text.count('x')+text.count('X')
                output.append(text.replace('x','0').replace('X','0').encode('ascii'))
            result=b' '.join(output)+b'\n';emit(result);power_hash.update(result);rows+=1
    if rows==0:raise ValueError('empty stimulus')
    if signature(source)!=before:raise ValueError('storage source changed while estimating')
    return {'format':'chip-native-sram-read-data-estimation-v1','rule':RULE,'fill':'0','seed':None,'rows':rows,
        'source_sha256':raw_hash.hexdigest(),'power_sha256':power_hash.hexdigest(),
        'determinized_x_bits':changed,'Z_bits_preserved':z_preserved,
        'scope':'sram<k>_rdata columns of the fixed stimulus only; host inputs, timing and sample order preserved',
        'candidate_outputs_used_to_choose_inputs':False,'recorded_VCD_edited':False}
def write(source,output,*,fill='0',seed=0):
    with Path(output).open('wb')as stream:return project(source,stream.write,fill=fill,seed=seed)
def verify(source,output,receipt):
    if receipt.get('fill')!='0'or receipt.get('seed')is not None:raise ValueError('official P accepts the fixed zero estimate only')
    with Path(output).open('rb')as stream:
        def consume(wanted):
            if stream.readline()!=wanted:raise ValueError('actual P input differs from the SRAM read-data rule')
        expected=project(source,consume)
        if stream.read(1)or expected!=receipt:raise ValueError('P storage estimate receipt/input differs')
    return expected
