#!/usr/bin/env python3
"""Private service for one persistent native four-state chip and streamed whole-pin rows."""
import argparse,json,logging,os,secrets,select,signal,socket,socketserver,tempfile,threading,time
from pathlib import Path
from replay_runtime import Settings,DIGITS,InputRejected,ClientGone,InfrastructureFailure,run_model,PinSession,SessionFailure,kill_owned
HEADER_LIMIT=16777216

def send_json(conn,value):
 try:conn.sendall((json.dumps(value,separators=(',',':'))+'\n').encode('ascii'))
 except OSError as e:raise ClientGone() from e
class InstanceSlot:
 def __init__(self):self.lock=threading.Lock();self.holder=None
 def acquire(self,kind):
  with self.lock:
   if self.holder is not None:return False
   self.holder=kind;return True
 def kind(self):
  with self.lock:return self.holder
 def release(self):
  with self.lock:self.holder=None
class Service:
 def __init__(self,settings):
  self.settings=settings;self.instance=InstanceSlot();self.lock=threading.Lock();self.session_lock=threading.Lock();self.sessions={};self.connections=set();self.stopping=threading.Event();self.admitted=0;self.executing=0;self.batch_connection=None;self.batch_state=None
 def info(self):
  c=self.settings.config
  with self.lock:current={'admitted':self.admitted,'executing':self.executing,'live_instance':self.instance.kind()}
  with self.session_lock:opened=len(self.sessions)
  return {'format':'chip-pin-probe-info-v1','top':'dut','ports':self.settings.interface['ports'],'submission_ports':self.settings.interface['submission_ports'],'srams':self.settings.interface['srams'],'input_bits':self.settings.interface['input_bits'],'output_bits':self.settings.interface['output_bits'],'stimulus_format':'packed-binary4-lf-v1','output_format':'packed-binary4-lf-v1','alphabet':'01xz','timing':{'time_unit':'ns','time_precision':'ps','initial_input_value':'0','initial_settle_ns':1,'row_hold_ns':25,'drive_time_ns':'1 + 25*k','sample_time_ns':'26 + 25*k','row_index_base':0,'clock_assignment_region':'active','other_input_assignment_region':'active'},'state':{'run':'new model process from time zero','sessions':True,'session_start':'new model process from time zero','session_step':'rows continue the same model and simulation time','max_sessions':1,'session_idle_expiry_sec':None,'session_absolute_lifetime_sec':None,'open_sessions':opened},'limits':{'max_control_bytes_including_newline':HEADER_LIMIT,'max_rows':None,'timeout_sec':None,'max_concurrent':1,'max_admitted':1,'queue_wait_sec':0,'max_live_instances':1,'max_sessions':1,'session_step_max_rows':None,'io_timeout_sec':None,'upload_timeout_sec':None,'aggregate_bytes':None,'aggregate_queries':None,'aggregate_samples':None,'logs_bytes':None},'current':current}
 def _header(self,conn):
  pending=bytearray()
  while True:
   block=conn.recv(65536)
   if not block:raise ClientGone()
   newline=block.find(b'\n')
   if newline>=0:
    if len(pending)+newline+1>HEADER_LIMIT:raise InputRejected('control request exceeds 16777216 bytes including LF')
    pending.extend(block[:newline]);rest=block[newline+1:];break
   pending.extend(block)
   if len(pending)>=HEADER_LIMIT:raise InputRejected('control request exceeds 16777216 bytes including LF')
  try:request=json.loads(pending)
  except (ValueError,UnicodeError) as e:raise InputRejected('invalid JSON request') from e
  if not isinstance(request,dict):raise InputRejected('request must be a JSON object')
  return request,rest
 def _receive(self,conn,pending,rows,destination,cancelled=lambda:False):
  received=0;iw=self.settings.interface['input_bits']
  with open(destination,'wb') as sink:
   while True:
    lines=pending.split(b'\n');pending=lines.pop()
    for line in lines:
     if received>=rows:raise InputRejected('stimulus exceeds its declared row count')
     if len(line)!=iw or not DIGITS.fullmatch(line):raise InputRejected(f'input rows require {iw} characters from 01xz followed by LF')
     sink.write(line+b'\n');received+=1
    if received==rows:
     if pending:raise InputRejected('stimulus exceeds its declared row count')
     return
    if len(pending)>iw:raise InputRejected('input row is too long')
    if cancelled():raise ClientGone()
    block=conn.recv(65536)
    if not block:raise ClientGone()
    pending+=block
 def _cancelled(self,conn):
  if self.stopping.is_set():return True
  readable,_,_=select.select([conn],[],[],0)
  if readable:
   try:data=conn.recv(1,socket.MSG_PEEK)
   except OSError:return True
   if not data:return True
   raise InputRejected('unexpected data after the declared stimulus')
  return False
 def _dispose(self,token,item):
  with item['dispose_lock']:
   if item.get('disposed'):return
   item['cancel'].set()
   if item['connection'] is not None:
    try:item['connection'].shutdown(socket.SHUT_RDWR)
    except OSError:pass
   item['session'].close() # Failure preserves this token and the instance slot for retry.
   item['tmp'].cleanup()
   with self.session_lock:
    if self.sessions.get(token) is item:self.sessions.pop(token)
   item['disposed']=True
   self.instance.release()
 def _session_request(self,conn,request,rest):
  op=request['op'];c=self.settings.config
  if op=='sessions' and set(request)=={'op'} and not rest:
   now=time.monotonic()
   with self.session_lock:items=[{'session':t,'idle_seconds':round(now-x['session'].last_used,3),'rows':x['session'].rows,'busy':x['busy']} for t,x in self.sessions.items() if x['session'] is not None]
   send_json(conn,{'ok':True,'sessions':items,'max_sessions':1});return
  if op=='open' and set(request)=={'op'} and not rest:
   if not self.instance.acquire('session'):send_json(conn,{'ok':False,'code':'busy','error':'the single reference instance is occupied'});return
   token=secrets.token_hex(16);tmp=None
   try:
    tmp=tempfile.TemporaryDirectory(prefix='probe-session-',dir=c['work_root']);session=PinSession(self.settings,tmp.name)
    item={'session':session,'tmp':tmp,'busy':False,'cancel':threading.Event(),'connection':None,'dispose_lock':threading.Lock()}
    with self.session_lock:self.sessions[token]=item
   except BaseException:
    if tmp:tmp.cleanup()
    self.instance.release();raise
   send_json(conn,{'ok':True,'session':token});return
  if op=='close-all' and set(request)=={'op'} and not rest:
   with self.session_lock:items=list(self.sessions.items())
   for token,item in items:self._dispose(token,item)
   send_json(conn,{'ok':True,'closed':len(items),'busy_not_closed':0});return
  token=request.get('session')
  if op=='close' and set(request)=={'op','session'} and not rest:
   with self.session_lock:item=self.sessions.get(token) if isinstance(token,str) else None
   if item is None:send_json(conn,{'ok':False,'code':'unknown_session','error':'no session with this token'});return
   self._dispose(token,item);send_json(conn,{'ok':True,'closed':token});return
  if op!='step' or set(request)!={'op','session','rows'}:raise InputRejected('invalid session request')
  rows=request['rows']
  if type(rows) is not int or rows<1:raise InputRejected('rows must be a positive integer')
  with self.session_lock:
   item=self.sessions.get(token) if isinstance(token,str) else None
   if item is None:send_json(conn,{'ok':False,'code':'unknown_session','error':'no session with this token'});return
   if item['busy'] or item['cancel'].is_set():send_json(conn,{'ok':False,'code':'busy','error':'session is executing or closing'});return
   item['busy']=True;item['connection']=conn
  failed=False
  try:
   send_json(conn,{'ok':True,'ready':True})
   with tempfile.TemporaryDirectory(prefix='probe-step-',dir=c['work_root']) as work:
    stimulus=Path(work)/'stimulus.bits';self._receive(conn,rest,rows,stimulus,lambda:item['cancel'].is_set())
    def sink(data):
     try:conn.sendall(data)
     except OSError as e:raise ClientGone() from e
    try:result=item['session'].step_file(stimulus,rows,sink,lambda:item['cancel'].is_set() or self._cancelled(conn))
    except BaseException:failed=True;raise
   send_json(conn,dict(ok=True,**result))
  finally:
   with self.session_lock:item['busy']=False;item['connection']=None
   if failed or item['cancel'].is_set():self._dispose(token,item)
 def serve_connection(self,conn):
  slot=False;completed_cleanup=False
  with self.lock:self.connections.add(conn)
  try:
   conn.settimeout(None);request,rest=self._header(conn)
   if request=={'op':'info'} and not rest:send_json(conn,{'ok':True,'info':self.info()});return
   if request.get('op') in ('open','step','close','sessions','close-all'):self._session_request(conn,request,rest);return
   if request=={'op':'cancel'} and not rest:
    with self.lock:batch=self.batch_connection;state=self.batch_state
    if batch is not None:
     try:batch.shutdown(socket.SHUT_RDWR)
     except OSError:pass
    elif state is not None and state['proc'] is not None:
     kill_owned(state['proc'])
     with self.lock:
      if self.batch_state is state:self.batch_state=None;self.instance.release()
    send_json(conn,{'ok':True,'cancelled':state is not None});return
   if set(request)!={'op','rows'} or request.get('op')!='run':raise InputRejected('supported requests are info, run, open, step, close, sessions, close-all and cancel')
   rows=request['rows']
   if type(rows) is not int or rows<1:raise InputRejected('rows must be a positive integer')
   if not self.instance.acquire('run'):send_json(conn,{'ok':False,'code':'busy','error':'the single reference instance is occupied'});return
   slot=True
   state={'proc':None}
   with self.lock:self.admitted+=1;self.batch_connection=conn;self.batch_state=state
   send_json(conn,{'ok':True,'ready':True})
   with tempfile.TemporaryDirectory(prefix='probe-run-',dir=self.settings.config['work_root']) as work:
    stimulus=Path(work)/'stimulus.bits';self._receive(conn,rest,rows,stimulus)
    with self.lock:self.executing+=1
    try:
     def sink(data):
      try:conn.sendall(data)
      except OSError as e:raise ClientGone() from e
     result=run_model(self.settings,stimulus,rows,work,sink,lambda:self._cancelled(conn),lambda proc:state.update(proc=proc));completed_cleanup=True
    finally:
     with self.lock:self.executing-=1
   send_json(conn,dict(ok=True,**result))
  except ClientGone:completed_cleanup=True
  except InputRejected as e:self._error(conn,'invalid_request',str(e));completed_cleanup=True
  except Exception:
   logging.exception('private reference service failure');self._error(conn,'reference_failure','reference operation failed',True)
  finally:
   if slot:
    with self.lock:
     self.admitted-=1;self.batch_connection=None
     # Only this exact run may release its slot, after its own process is reaped.
     proc=state['proc']
     if self.batch_state is state and (proc is None or proc.poll() is not None):
      self.batch_state=None;self.instance.release()
   with self.lock:self.connections.discard(conn)
   conn.close()
 @staticmethod
 def _error(conn,code,message,infrastructure=False):
  try:send_json(conn,dict(ok=False,code=code,error=message,**({'infrastructure_failure':True} if infrastructure else {})))
  except ClientGone:pass
 def stop(self):
  self.stopping.set()
  with self.session_lock:items=list(self.sessions.items())
  for token,item in items:self._dispose(token,item)
  with self.lock:connections=list(self.connections)
  for conn in connections:
   try:conn.shutdown(socket.SHUT_RDWR)
   except OSError:pass

def main():
 p=argparse.ArgumentParser();p.add_argument('--config',required=True);a=p.parse_args();logging.basicConfig(filename=os.environ['REFERENCE_DIAGNOSTICS'],level=logging.INFO);settings=Settings.read(a.config);service=Service(settings);path=Path(settings.config['socket_path'])
 if path.exists():raise RuntimeError('owned socket exists')
 class Handler(socketserver.BaseRequestHandler):
  def handle(self):service.serve_connection(self.request)
 class Server(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
  daemon_threads=False;block_on_close=True
 def stop(signum,frame):service.stop();raise KeyboardInterrupt()
 signal.signal(signal.SIGTERM,stop);signal.signal(signal.SIGINT,stop);server=Server(str(path),Handler);os.chmod(path,0o666)
 try:server.serve_forever(poll_interval=.1)
 except KeyboardInterrupt:pass
 finally:service.stop();server.server_close();path.unlink(missing_ok=True)
 return 0
if __name__=='__main__':raise SystemExit(main())
