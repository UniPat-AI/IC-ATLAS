"""One isolated main-thread headroom tool supervisor, including UID/Landlock."""
import json,os,sys,time,threading,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT));import runtime_policy as runtime
import legacy_diagnostics as legacy
import sandbox_headroom
q=json.loads(Path(sys.argv[1]).read_text());policy=json.loads((ROOT/'headroom-policy.json').read_text());limits=dict(policy,timeout_sec=q['timeout']);log=Path(q['log']);audit=log.with_name(log.name+'.exec-audit.jsonl');seen=[];stop=threading.Event()
CREDENTIAL_EXEC=r'''
import os,sys,json,resource
uid=json.loads(sys.argv[1]);audit=sys.argv[2];sandbox=sys.argv[3]=='1';command=json.loads(sys.argv[4])
fd=os.open(audit,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600);os.set_inheritable(fd,True)
if uid is not None:
 if os.geteuid()==0:os.setgroups([]);os.setgid(uid);os.setuid(uid)
 elif os.getuid()!=uid or os.getgid()!=uid:raise RuntimeError('cannot switch requested credentials')
r={'phase':'after_credentials_before_sandbox','pid':os.getpid(),'uid':os.getuid(),'gid':os.getgid(),'rlimit_as':list(resource.getrlimit(resource.RLIMIT_AS)),'rlimit_cpu':list(resource.getrlimit(resource.RLIMIT_CPU)),'rlimit_fsize':list(resource.getrlimit(resource.RLIMIT_FSIZE)),'affinity':sorted(os.sched_getaffinity(0))}
os.write(fd,(json.dumps(r)+'\n').encode())
if any(r[k]!=[-1,-1] for k in ['rlimit_as','rlimit_cpu','rlimit_fsize']):raise RuntimeError('inherited taskhardlimit aftercredentials')
if sandbox:os.environ['CHIP_HEADROOM_AUDIT_FD']=str(fd)
else:os.close(fd)
os.execvpe(command[0],command,os.environ)
'''
def sample():
 while not stop.wait(.025):
  try:
   events=[json.loads(x) for x in audit.read_text().splitlines()];pid=events[-1]['pid'];text=Path('/proc/'+str(pid)+'/status').read_text();uid=int(next(x.split()[1]for x in text.splitlines()if x.startswith('Uid:')));state=next(x.split()[1]for x in text.splitlines()if x.startswith('State:'))
   if state not in ('Z','X') and (q['uid'] is None or uid==q['uid']):seen.append({'pid':pid,'uid':uid})
  except (OSError,ValueError,KeyError,IndexError,json.JSONDecodeError):pass
r={'raw_exit_code':None,'failure':None,'execution_role':q['role'],'timeout_seconds':q['timeout'],'cleanup_errors':[],'execution_mode':'headroom','launch_errno':None,'interrupt_signal':None};failure=None
thread=threading.Thread(target=sample,daemon=True);thread.start()
try:
 cmd=sandbox_headroom.sandbox_command(q['command'],q['cwd']) if q['role']=='compiler' else q['command']
 executed=[sys.executable,'-I','-B','-c',CREDENTIAL_EXEC,json.dumps(q['uid']),str(audit),'1'if q['role']=='compiler' else '0',json.dumps(cmd)]
 runtime.run(executed,q['cwd'],log,limits)
except BaseException as exc:failure=exc
finally:
 stop.set();thread.join(timeout=2)
 receipt=log.with_suffix(log.suffix+'.runtime.json');obs=json.loads(receipt.read_text()) if receipt.exists()else{}
 try:events=[json.loads(x)for x in audit.read_text().splitlines()]
 except (OSError,json.JSONDecodeError):events=[]
 r.update(raw_exit_code=obs.get('exit_code'),pid=obs.get('pid'),remaining_group_members_before_cleanup=None,remaining_group_members_after_cleanup=obs.get('owned_remaining',[]),sampled_peak_group_rss_bytes=obs.get('own_rss_peak_bytes'),observer_samples=len(seen)+len(events),observer_status='sampled'if seen or events else 'incomplete_no_running_sample',observed_leader_uids=sorted({x['uid']for x in seen+events}),headroom_runtime_receipt_path=str(receipt),headroom_policy_sha256=q['policy_sha256'],runtime_policy_sha256=hashlib.sha256((ROOT/'runtime_policy.py').read_bytes()).hexdigest(),actual_exec_limits_path=str(audit),cleanup_observation_scope='all owned descendants; precleanup membership unavailable, final membership audited')
 r['compiler_uid_observed']=r['observed_leader_uids'][0]if len(r['observed_leader_uids'])==1 and q['role']=='compiler'else None
 r['cleanup_errors'].extend(obs.get('cleanup_errors',[]))
 if not obs.get('owned_process_group_reaped'):r['cleanup_errors'].append('owned process group cleanup unconfirmed')
 if obs.get('cancel_signal'):r.update(failure='observer_interrupted',interrupt_signal=obs['cancel_signal'])
 elif obs.get('terminated_by_guard'):r['failure']='host_headroom_guard'
 elif obs.get('terminated_by_disk_guard'):r['failure']='host_disk_guard'
 elif obs.get('timed_out'):r['failure']='timeout'
 elif failure and r['raw_exit_code'] is None:r.update(failure='observer_infrastructure',error=repr(failure))
 else:
  try:r['failure']=legacy.diagnostic_failure(q['command'],log,r['raw_exit_code'],q['role'])
  except BaseException as exc:r.update(failure='observer_infrastructure',error=repr(exc))
 if q['role']=='compiler' and r.get('failure')in{'tool_signal','unexpected_tool_exit','hdl_diagnostic'}:
  # Preserve the original fixed compiler health canary; all its tool invocations
  # go through another isolated copy of this same headroom execute policy.
  from health_canary import compiler_healthy
  r['failure']='hdl_diagnostic'if compiler_healthy(q['command'],q['uid'])else'trusted_health_failure'
 Path(q['output']).write_text(json.dumps(r,indent=2)+'\n')
