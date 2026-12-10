#!/usr/bin/env python3
"""Observe packed rows with a fresh run or a persistent session; optional port-only VCD."""
import argparse,json,os,socket,sys,tempfile
from pathlib import Path
from ports import INTERFACE,validate_row
import ports
SOCKET_PATH='/run/oracle/probe.sock'
HEADER_LIMIT=16777216

def read_json(stream):
 line=stream.readline(HEADER_LIMIT+1)
 if not line.endswith(b'\n') or len(line)>HEADER_LIMIT:raise ValueError('invalid service response')
 obj=json.loads(line)
 if not isinstance(obj,dict):raise ValueError('invalid service response')
 return obj

def scan_stimulus(path):
 rows=0
 with open(path,'rb') as source:
  while True:
   line=source.readline(INTERFACE['input_bits']+2)
   if not line:break
   if not line.endswith(b'\n'):raise ValueError('each stimulus row requires a final LF')
   validate_row(line[:-1].decode('ascii'),'input');rows+=1
 if rows==0:raise ValueError('stimulus must contain at least one row')
 return rows

def connect(path,timeout=None):
 conn=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM);conn.settimeout(None)
 try:conn.connect(path)
 except BaseException:conn.close();raise
 return conn

def send_control(conn,request):
 data=(json.dumps(request,separators=(',',':'))+'\n').encode('ascii')
 if len(data)>HEADER_LIMIT:raise ValueError('control request exceeds 16777216 bytes including LF')
 conn.sendall(data)
 return len(data)

def simple(path,timeout,request):
 with connect(path) as conn:
  send_control(conn,request)
  with conn.makefile('rb') as stream:response=read_json(stream)
 if response.get('ok') is not True:raise ValueError(response.get('error','request failed'))
 return response

def _run(conn,request,stimulus,rows,sink):
 send_control(conn,request)
 with conn.makefile('rb') as stream:
  ready=read_json(stream)
  if ready!={'ok':True,'ready':True}:raise ValueError(ready.get('error','operation refused'))
  with open(stimulus,'rb') as source:
   while True:
    block=source.read(65536)
    if not block:break
    conn.sendall(block)
  received=0
  while True:
   line=stream.readline(HEADER_LIMIT+1)
   if not line.endswith(b'\n') or len(line)>HEADER_LIMIT:raise ValueError('reference stream ended without final status')
   if line.startswith(b'{'):
    final=json.loads(line)
    if final.get('ok') is not True:raise ValueError(final.get('error','operation failed'))
    if final.get('rows')!=rows or received!=rows:raise ValueError('reference row count mismatch')
    return final
   validate_row(line[:-1].decode('ascii'),'output');received+=1
   if received>rows:raise ValueError('reference stream contains too many rows')
   sink.write(line)

def run_on_connection(conn,stimulus,rows,sink):return _run(conn,{'op':'run','rows':rows},stimulus,rows,sink)
def step_on_connection(conn,token,stimulus,rows,sink):return _run(conn,{'op':'step','session':token,'rows':rows},stimulus,rows,sink)

def write_vcd(stimulus,observed,target,row_offset=0):
 """Convert exactly these input/output rows without rerunning the reference."""
 ports=INTERFACE['ports'];codes={p['name']:'p'+str(i) for i,p in enumerate(ports)}
 with open(target,'w',encoding='ascii') as f:
  f.write('$timescale 1ps $end\n$scope module dut $end\n')
  for p in ports:f.write(f"$var wire {p['width']} {codes[p['name']]} {p['name']} $end\n")
  f.write('$upscope $end\n$enddefinitions $end\n#0\n')
  for p in ports:f.write('b'+('0' if p['direction']=='input' and row_offset==0 else 'x')*p['width']+' '+codes[p['name']]+'\n')
  def values(row,direction):
   offset=0
   for p in ports:
    if p['direction']==direction:
     f.write('b'+row[offset:offset+p['width']]+' '+codes[p['name']]+'\n');offset+=p['width']
  with open(stimulus,encoding='ascii') as si,open(observed,encoding='ascii') as so:
   for i,(inp,out) in enumerate(zip(si,so,strict=True)):
    f.write('#'+str((1+25*(row_offset+i))*1000)+'\n');values(inp.strip(),'input')
    f.write('#'+str((26+25*(row_offset+i))*1000)+'\n');values(out.strip(),'output')

def main(argv=None):
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--socket',default=os.environ.get('PROBE_SOCKET',SOCKET_PATH));sub=p.add_subparsers(dest='command',required=True)
 sub.add_parser('info');sub.add_parser('open');sub.add_parser('sessions');sub.add_parser('close-all');sub.add_parser('cancel')
 for op in ('encode','decode'):
  codec=sub.add_parser(op);codec.add_argument('source');codec.add_argument('--direction',choices=['input','output'],default='input' if op=='encode' else 'output')
 close=sub.add_parser('close');close.add_argument('session')
 for op in ('run','step'):
  parser=sub.add_parser(op)
  if op=='step':parser.add_argument('session')
  parser.add_argument('stimulus');parser.add_argument('-o','--output');parser.add_argument('--vcd',help='write a port-only VCD from the same returned rows')
 a=p.parse_args(argv)
 if a.command in ('encode','decode'):return ports.main([a.command,a.source,'--direction',a.direction])
 if a.command in ('info','open','close','sessions','close-all','cancel'):
  req={'op':a.command}
  if a.command=='close':req['session']=a.session
  res=simple(a.socket,None,req)
  if a.command=='open':print(res['session'])
  elif a.command=='info':print(json.dumps(res['info'],indent=2))
  elif a.command!='close':res.pop('ok',None);print(json.dumps(res,indent=2))
  return 0
 rows=scan_stimulus(a.stimulus);temporary=None;vcdtemp=None
 try:
  if a.output:
   target=Path(a.output).resolve();temporary=tempfile.NamedTemporaryFile(prefix='.probe-',dir=target.parent,delete=False);sink=temporary
  elif a.vcd:
   temporary=tempfile.NamedTemporaryFile(prefix='probe-vcd-rows-',delete=False);sink=temporary
  else:sink=sys.stdout.buffer
  with connect(a.socket) as conn:
   result=step_on_connection(conn,a.session,a.stimulus,rows,sink) if a.command=='step' else run_on_connection(conn,a.stimulus,rows,sink)
  sink.flush()
  if a.vcd:
   vcdtarget=Path(a.vcd).resolve();vcdtemp=tempfile.NamedTemporaryFile(prefix='.probe-vcd-',dir=vcdtarget.parent,delete=False);vcdtemp.close()
   write_vcd(a.stimulus,temporary.name,vcdtemp.name,result.get('session_rows',rows)-rows);os.replace(vcdtemp.name,vcdtarget);vcdtemp=None
  if temporary:
   temporary.close()
   if a.output:os.replace(temporary.name,target)
   else:
    with open(temporary.name,'rb') as src:
     import shutil;shutil.copyfileobj(src,sys.stdout.buffer,65536)
    Path(temporary.name).unlink()
   temporary=None
 finally:
  if temporary:
   temporary.flush();temporary.close()
   if a.output and Path(temporary.name).stat().st_size:
    partial=Path(str(target)+'.partial');os.replace(temporary.name,partial)
    print('partial output saved to '+str(partial),file=sys.stderr)
   else:Path(temporary.name).unlink(missing_ok=True)
  if vcdtemp:Path(vcdtemp.name).unlink(missing_ok=True)
 return 0
if __name__=='__main__':
 try:raise SystemExit(main())
 except (OSError,ValueError) as error:print('probe: '+str(error),file=sys.stderr);raise SystemExit(2)
