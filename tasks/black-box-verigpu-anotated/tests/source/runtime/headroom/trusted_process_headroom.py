"""Trusted explicit headroom branch, compatible execute API.
Caller comparator/driver stays unchanged. Each call has an isolated supervisor;
no task AS/CPU/affinity/file-size/RSS/log/scratch cap is introduced here.
"""
import hashlib,json,os,signal,subprocess,sys,time,uuid
from pathlib import Path
import legacy_diagnostics as legacy
COMPILERS=legacy.COMPILERS
# Compatibility exports used by the unchanged single-phase package reader and graders.
cleanup_owned=legacy.cleanup_owned
enable_subreaper=legacy.enable_subreaper
COMPILER_BUDGET_FAILURES=legacy.COMPILER_BUDGET_FAILURES
ROOT=Path(__file__).resolve().parent

def infrastructure_failure(result):
 if result.get('execution_mode')=='headroom' and result.get('failure') in {'memory_budget','host_headroom_guard','host_disk_guard'}:return True
 return legacy.infrastructure_failure(result)

def execute(command,cwd,log,timeout,uid=None,*,role=None,stdout=None):
 started=time.monotonic();role=role or ('compiler' if Path(command[0]).name in COMPILERS else 'trusted_tool')
 base={'raw_exit_code':None,'failure':None,'execution_role':role,'timeout_seconds':timeout,'cleanup_errors':[],'execution_mode':'headroom','launch_errno':None,'interrupt_signal':None}
 if stdout is not None:
  return dict(base,failure='unsupported_stdout_redirection',observer_status='not_launched',elapsed_seconds=0.0,error='headroom v1 supports stdout=None only; no tool was launched')
 log=Path(log);tag=uuid.uuid4().hex;req=log.with_name(log.name+'.'+tag+'.request.json');out=req.with_suffix('.result.json');meta=req.with_suffix('.supervisor.log');proc=None;owned={}
 try:
  policy=json.loads((ROOT/'headroom-policy.json').read_text());actual=hashlib.sha256((ROOT/'runtime_policy.py').read_bytes()).hexdigest()
  if policy['runtime_policy_sha256']!=actual:raise RuntimeError('execution policy source SHA mismatch')
  request={'command':list(map(str,command)),'cwd':str(cwd),'log':str(log),'timeout':timeout,'uid':uid,'role':role,'output':str(out),'policy_sha256':hashlib.sha256((ROOT/'headroom-policy.json').read_bytes()).hexdigest()}
  req.write_text(json.dumps(request,indent=2)+'\n')
  with meta.open('wb') as stream:
   proc=subprocess.Popen([sys.executable,'-I','-B',str(ROOT/'supervisor.py'),str(req)],stdout=stream,stderr=subprocess.STDOUT,start_new_session=True)
   until=time.monotonic()+timeout+10
   sys.path.insert(0,str(ROOT));import runtime_policy as runtime
   while proc.poll() is None:
    runtime.descendants(proc.pid,owned)
    if time.monotonic()>=until:raise TimeoutError('headroom isolated supervisor wall deadline')
    time.sleep(.05)
  if out.exists():base.update(json.loads(out.read_text()))
  else:base.update(failure='observer_infrastructure',error='isolated supervisor returned no compatible receipt',supervisor_exit_code=proc.returncode,observer_status='not_launched')
 except BaseException as exc:
  base.update(failure='observer_interrupted' if not isinstance(exc,Exception) else 'observer_infrastructure',error=repr(exc),launch_errno=getattr(exc,'errno',None),interrupt_signal=getattr(exc,'signal_number',None),observer_status='incomplete')
 finally:
  if proc is not None and proc.poll() is None:
   try:os.kill(proc.pid,signal.SIGTERM);proc.wait(timeout=5)
   except (ProcessLookupError,subprocess.TimeoutExpired):pass
   if proc.poll() is None:
    try:
     import runtime_policy as runtime
     runtime.descendants(proc.pid,owned);rows=runtime.table()
     for child,start in owned.items():
      if rows.get(child,{}).get('start')==start:
       try:os.kill(child,signal.SIGKILL)
       except ProcessLookupError:pass
     os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=2)
    except BaseException as exc:base['cleanup_errors'].append('supervisor fallback cleanup: '+repr(exc))
  base.update(elapsed_seconds=time.monotonic()-started,headroom_request_path=str(req),headroom_supervisor_log=str(meta))
 return base
