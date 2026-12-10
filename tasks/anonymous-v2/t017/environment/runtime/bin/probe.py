#!/usr/bin/env python3
"""Observe pins through fresh row replay or one persistent chip session."""
from pathlib import Path
import argparse,json,os,sys,tempfile
from chipprobe import Probe,ProbeError,write_vcd

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--socket',default=None)
    sub=parser.add_subparsers(dest='command',required=True)
    for name in ('info','list','open'):sub.add_parser(name)
    for name in ('read','close'):
        p=sub.add_parser(name);p.add_argument('token')
    for name in ('run','append'):
        p=sub.add_parser(name)
        if name=='append':p.add_argument('token')
        p.add_argument('stimulus');p.add_argument('-o','--output');p.add_argument('--format',choices=('rows','jsonl'),default='rows')
    p=sub.add_parser('vcd');p.add_argument('stimulus');p.add_argument('observed');p.add_argument('-o','--output',required=True);p.add_argument('--start-row',type=int,default=0)
    a=parser.parse_args();probe=Probe(a.socket)
    if a.command in ('info','list','open','read','close'):
        if a.command=='info':result=probe.info()
        elif a.command=='list':result=probe.sessions()
        elif a.command=='open':result={'token':probe.open().token}
        elif a.command=='read':result=probe.session(a.token).read()
        else:result=probe.close(a.token)
        print(json.dumps(result,separators=(',',':')));return
    if a.command=='vcd':write_vcd(a.stimulus,a.observed,a.output,start_row=a.start_row);return
    token=getattr(a,'token',None);temp_input=temp_output=None;sink=sys.stdout.buffer
    root=Path(os.environ.get('CHIPPROBE_SPOOL_DIR','/app/.probe-spool'));root.mkdir(parents=True,exist_ok=True,mode=0o700)
    try:
        if a.output:
            dest=Path(a.output).absolute();fd,temp_output=tempfile.mkstemp(prefix='.'+dest.name+'-',dir=dest.parent);sink=os.fdopen(fd,'wb')
        if a.format=='jsonl':
            source=sys.stdin.buffer if a.stimulus=='-' else open(a.stimulus,'rb')
            try:probe.run_jsonl(source,sink,token=token)
            finally:
                if source is not sys.stdin.buffer:source.close()
        elif a.stimulus=='-':
            fd,temp_input=tempfile.mkstemp(prefix='input-',dir=root)
            with os.fdopen(fd,'wb') as out:
                while True:
                    block=sys.stdin.buffer.read(65536)
                    if not block:break
                    out.write(block)
            probe.run_file(temp_input,sink,token=token)
        else:probe.run_file(a.stimulus,sink,token=token)
        sink.flush()
        if temp_output:sink.close();os.replace(temp_output,dest);temp_output=None
    finally:
        if sink is not sys.stdout.buffer and not sink.closed:sink.close()
        if temp_input:Path(temp_input).unlink(missing_ok=True)
        if temp_output:Path(temp_output).unlink(missing_ok=True)

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,ProbeError) as error:
        print('probe: '+str(error),file=sys.stderr);sys.exit(2)
