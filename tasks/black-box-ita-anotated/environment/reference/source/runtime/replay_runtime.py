"""Private four-state whole-pin runtime. Files and pipe buffers remain bounded in memory."""
from dataclasses import dataclass
import hashlib,json,logging,os,re,select,signal,subprocess,threading,time
from pathlib import Path
import importlib.util
_s=importlib.util.spec_from_file_location('output_qualify',Path(__file__).with_name('output_qualify.py'))
output_qualify=importlib.util.module_from_spec(_s);_s.loader.exec_module(output_qualify)
DIGITS=re.compile(rb'[01xz]+\Z')
class InputRejected(Exception):pass
class ClientGone(Exception):pass
class InfrastructureFailure(Exception):pass
class SessionFailure(InfrastructureFailure):pass

def sha256(path):
 with open(path,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
@dataclass(frozen=True)
class Settings:
 config:dict
 interface:dict
 @classmethod
 def read(cls,path):
  path=Path(path).resolve();c=json.loads(path.read_text())
  if c.get('format')!='chip-pin-service-config-v1':raise InfrastructureFailure('invalid service configuration')
  for key in ('model_path','vvp_path','driver_path','interface_path','netlist_path','fixed_cells_path','work_root','socket_path','session_model_path','session_driver_path','chip_path','sram_model_path'):
   p=Path(c[key]);c[key]=str((path.parent/p).resolve() if not p.is_absolute() else p)
  if c.get('max_active')!=1 or c.get('max_sessions')!=1:raise InfrastructureFailure('one chip instance required')
  for key in ('max_rows','timeout_sec','io_timeout_sec','upload_timeout_sec','session_idle_sec'):
   if c.get(key) is not None:raise InfrastructureFailure('obsolete operation or cumulative limit')
  if c.get('max_control_bytes')!=16777216:raise InfrastructureFailure('control request boundary mismatch')
  interface=json.loads(Path(c['interface_path']).read_text());result=cls(c,interface);result.verify();output_qualify.for_config(c)
  if not Path(c['work_root']).is_dir():raise InfrastructureFailure('reference work root missing')
  return result
 def verify(self):
  for key in ('model','vvp','driver','interface','netlist','fixed_cells','session_model','session_driver','chip','sram_model'):
   if sha256(self.config[key+'_path'])!=self.config[key+'_sha256']:raise InfrastructureFailure('reference integrity failure')

def kill_owned(proc):
 if proc.poll() is None:
  try:os.killpg(proc.pid,signal.SIGKILL)
  except ProcessLookupError:pass
 try:return proc.wait(timeout=10)
 except subprocess.TimeoutExpired as e:raise InfrastructureFailure('owned model was not reaped') from e

def _environment(settings,work):
 return {'PATH':str(Path(settings.config['vvp_path']).parent)+':/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin','LC_ALL':'C','TMPDIR':str(work)}

def run_model(settings,stimulus,rows,work,sink,cancelled=lambda:False,process_started=lambda proc:None):
 settings.verify();c=settings.config;q=output_qualify.for_config(c);work=Path(work);out=work/'output.bits';out.touch();started=time.monotonic();sent=0;pending=b'';finished=False;ow=settings.interface['output_bits']
 argv=[c['vvp_path'],'-n',c['model_path'],'+INPUT='+str(Path(stimulus).resolve()),'+OUTPUT='+str(out.resolve())]
 with (work/'model.stdout').open('wb') as stdout,(work/'model.stderr').open('wb') as stderr,out.open('rb') as trace:
  proc=subprocess.Popen(argv,cwd=work,stdin=subprocess.DEVNULL,stdout=stdout,stderr=stderr,start_new_session=True,env=_environment(settings,work))
  try:
   process_started(proc)
   while True:
    if cancelled():raise ClientGone()
    block=trace.read(65536)
    if block:
     fields=(pending+block).split(b'\n');pending=fields.pop()
     if len(pending)>ow:raise InfrastructureFailure('malformed reference output')
     if any(len(x)!=ow or not DIGITS.fullmatch(x) for x in fields):raise InfrastructureFailure('malformed reference output')
     sent+=len(fields)
     if sent>rows:raise InfrastructureFailure('excess reference output')
     if fields:sink(b'\n'.join(q.rows(fields))+b'\n')
     continue
    if proc.poll() is not None:
     if not finished:finished=True;continue
     break
    time.sleep(.025)
   if pending or sent!=rows or proc.returncode!=0:raise InfrastructureFailure('reference output or execution failed')
   return {'rows':sent,'elapsed_seconds':round(time.monotonic()-started,3)}
  finally:kill_owned(proc)

class PinSession:
 CHUNK=8
 def __init__(self,settings,work):
  settings.verify();self.settings=settings;self.work=Path(work);self.rows=0;self.closed=False;self.created=time.monotonic();self.last_used=self.created;self.close_lock=threading.Lock();c=settings.config
  self.qualify=output_qualify.for_config(c)
  self.stderr=(self.work/'session.stderr').open('wb')
  try:self.proc=subprocess.Popen([c['vvp_path'],'-n',c['session_model_path']],cwd=self.work,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.stderr,start_new_session=True,env=_environment(settings,self.work))
  except BaseException:self.stderr.close();raise
 def _readline(self,cancelled):
  ow=self.settings.interface['output_bits'];line=b''
  while not line.endswith(b'\n'):
   if cancelled():raise ClientGone()
   readable,_,_=select.select([self.proc.stdout],[],[],.25)
   if not readable:
    if self.proc.poll() is not None:raise SessionFailure('session model ended')
    continue
   block=os.read(self.proc.stdout.fileno(),ow+1-len(line))
   if not block:raise SessionFailure('session model ended')
   line+=block
  if len(line)!=ow+1 or not DIGITS.fullmatch(line[:-1]):raise SessionFailure('malformed session output')
  return line
 def step_file(self,path,rows,sink,cancelled=lambda:False):
  if self.closed or self.proc.poll() is not None:raise SessionFailure('session model is not running')
  sent=0
  try:
   with open(path,'rb') as source:
    while sent<rows:
     if cancelled():raise ClientGone()
     chunk=[source.readline() for _ in range(min(self.CHUNK,rows-sent))]
     self.proc.stdin.write(b''.join(chunk));self.proc.stdin.flush()
     out=[self._readline(cancelled) for _ in chunk];sent+=len(chunk);self.rows+=len(chunk);sink(b''.join(self.qualify.lines(out)))
   return {'rows':sent,'session_rows':self.rows}
  except (BrokenPipeError,OSError) as e:raise SessionFailure('session input closed') from e
  finally:self.last_used=time.monotonic()
 def close(self):
  with self.close_lock:
   if self.closed:return
   # Cancellation may occur while another thread is waiting on the pipe.
   kill_owned(self.proc)
   for pipe in (self.proc.stdin,self.proc.stdout,self.stderr):
    try:pipe.close()
    except OSError:pass
   self.closed=True
