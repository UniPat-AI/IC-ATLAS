"""Headroom execution policy inside declared container limits. Own descendants only.
Numerical hardware algorithms are outside this module. Receipts are checkpointed
before execution and on failures; an external cancellation cannot advance phases.
"""
import ctypes,importlib.util,json,os,signal,subprocess,sys,time,shutil,threading

def _container_memory_bytes(fallback):
    """Container memory limit (cgroup v2 / v1), set by the harness from task.toml; sealed value only as fallback."""
    for _path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            _value = open(_path).read().strip()
        except OSError:
            continue
        if _value.isdigit() and 0 < int(_value) < (1 << 60):
            return int(_value)
    return fallback

from pathlib import Path
HERE=Path(__file__).resolve().parent
class RuntimeUnavailable(RuntimeError):pass
class RuntimeCancelled(BaseException):pass

def atomic(path,data):
 tmp=path.with_name(path.name+'.'+str(os.getpid())+'.tmp')
 tmp.write_text(json.dumps(data,indent=2,sort_keys=True)+'\n');tmp.replace(path)

def available_kib():
 for line in Path('/proc/meminfo').read_text().splitlines():
  if line.startswith('MemAvailable:'):return int(line.split()[1])
 raise RuntimeUnavailable('MemAvailable unavailable')

def observed_available_kib():
 try:return available_kib()
 except (OSError,RuntimeUnavailable):return None

def memory_parameters(limits):
 policy=limits.get('memory_headroom',{})
 if policy.get('format')!='chip-cgroup-phase-headroom-v1':raise RuntimeUnavailable('explicit portable memory policy required')
 peak=policy.get('reference_peak_bytes')
 if type(peak)is not int or peak<=0:raise RuntimeUnavailable('positive phase reference peak required')
 # The reference peak is an admission estimate, never a candidate memory cap.
 budget=_container_memory_bytes(limits['container_resources']['memory_mb']*1048576)
 reserve=max(128*1048576,(budget*5+99)//100)
 return {'format':policy['format'],'reference_peak_bytes':peak,
         'reference_profile':policy.get('reference_profile'),
         'reserve_bytes':reserve,'phase_estimate_bytes':(peak*125+99)//100,
         'admission_required_bytes':(peak*125+99)//100+reserve}

_RESOURCE_PROBE=None
def container_memory(limits):
 global _RESOURCE_PROBE
 if _RESOURCE_PROBE is None:
  spec=importlib.util.spec_from_file_location('_portable_container_probe',HERE/'runtime_probe.py')
  _RESOURCE_PROBE=importlib.util.module_from_spec(spec);spec.loader.exec_module(_RESOURCE_PROBE)
 allocation=limits['container_resources']
 observed=_RESOURCE_PROBE.inspect_resources(allocation['cpus'],allocation['memory_mb'])
 if not observed['container_allocation_verified']:raise RuntimeUnavailable('; '.join(observed['restriction_errors']))
 values=observed['cgroup']['limits'];boundaries=[]
 for name,value in values.items():
  if not name.endswith('/memory.max') or value=='max':continue
  current_path=str(Path(name).with_name('memory.current'))
  if current_path not in values:raise RuntimeUnavailable('cgroup memory.current unavailable')
  maximum,current=int(value),int(values[current_path])
  if maximum<=0 or current<0:raise RuntimeUnavailable('invalid cgroup memory accounting')
  boundaries.append({'limit_path':name,'current_path':current_path,'limit_bytes':maximum,
                     'used_bytes':current,'free_bytes':maximum-current})
 if not boundaries:raise RuntimeUnavailable('finite verified cgroup memory budget required')
 leaf=observed['container_memory_current_path']
 return {'budget_bytes':observed['effective_memory_limit_bytes'],
         'current_bytes':int(values[leaf]),'boundaries':boundaries,
         'effective_cpu_quota':observed['effective_cpu_quota']}

def table():
 result={}
 for p in Path('/proc').iterdir():
  if p.name.isdigit():
   try:
    f=(p/'stat').read_text().rsplit(')',1)[1].split()
    result[int(p.name)]={'ppid':int(f[1]),'start':int(f[19]),'rss':int(f[21])*os.sysconf('SC_PAGE_SIZE'),'state':f[0]}
   except (OSError,IndexError,ValueError):pass
 return result

def descendants(pid,owned):
 rows=table();parents={pid};changed=True
 while changed:
  changed=False
  for child,row in rows.items():
   if row['ppid'] in parents and child not in parents:
    parents.add(child);owned[child]=row['start'];changed=True
 return rows

def reap_owned(owned):
 for child,start in list(owned.items()):
  # waitpid only succeeds for our children; identity guards reused numeric PIDs.
  row=table().get(child)
  if row and row['start']!=start:continue
  try:os.waitpid(child,os.WNOHANG)
  except (ChildProcessError,ProcessLookupError):pass

def remaining(owned,include_zombies=True):
 rows=table()
 return [p for p,start in owned.items() if rows.get(p,{}).get('start')==start and (include_zombies or rows[p]['state']!='Z')]

def capture_owned(pid,owned,baseline):
 rows=descendants(pid,owned)
 for child,row in rows.items():
  if row['ppid']==os.getpid() and child!=pid and baseline.get(child)!=row['start']:
   owned[child]=row['start'];descendants(child,owned)
 return table()

def cleanup(proc,owned,errors,baseline):
 capture_owned(proc.pid,owned,baseline)
 for sig,grace in [(signal.SIGTERM,2.0),(signal.SIGKILL,1.0)]:
  rows=table()
  for child,start in owned.items():
   if rows.get(child,{}).get('start')==start and rows[child]['state']!='Z':
    try:os.kill(child,sig)
    except ProcessLookupError:pass
    except OSError as exc:errors.append('signal descendant: '+repr(exc))
  # Root is still a Popen-owned child. poll() reaps it, never generic waitpid.
  if proc.poll() is None:
   try:os.killpg(proc.pid,sig)
   except ProcessLookupError:pass
   except OSError as exc:errors.append('signal own group: '+repr(exc))
  until=time.monotonic()+grace
  while True:
   reap_owned(owned)
   if proc.poll() is not None and not remaining(owned,False):break
   if time.monotonic()>=until:break
   time.sleep(.025)
 reap_owned(owned)
 return remaining(owned)

def run(argv,cwd,log,limits):
 if threading.current_thread() is not threading.main_thread():raise RuntimeUnavailable('run requires isolated main-thread supervisor; concurrent callers use separate supervised processes')
 if limits.get('runtime_mode')!='no_task_hard_limits' or limits.get('memory_mb') is not None:raise RuntimeUnavailable('invalid explicit nohard policy')
 allocation=limits.get('container_resources')
 if not isinstance(allocation,dict) or type(allocation.get('cpus'))is not int or type(allocation.get('memory_mb'))is not int or allocation['cpus']<=0 or allocation['memory_mb']<=0:raise RuntimeUnavailable('explicit positive container allocation required')
 if limits['cpus']>allocation['cpus']:raise RuntimeUnavailable('tool threads exceed container CPU allocation')
 libc=ctypes.CDLL(None,use_errno=True)
 if libc.prctl(36,1,0,0,0)!=0:raise RuntimeUnavailable('subreaper setup failed')
 memory=memory_parameters(limits)
 began=time.monotonic();log=Path(log);receipt=log.with_suffix(log.suffix+'.runtime.json');probe=log.with_suffix(log.suffix+'.child-limits.json')
 disk_start=int(limits.get('start_min_diskfree_mb',196608))*1048576;disk_stop=int(limits.get('terminate_diskfree_mb',131072))*1048576
 record={'format':'headroom-runtime-v5','runtime_mode':'no_task_hard_limits','status':'starting','no_RLIMIT_AS':True,'no_task_CPU_affinity':True,'no_Docker_memory':False,'no_cpu_quota_or_cpuset':False,'container_resources':allocation,'container_memory_peak_bytes':0,'fixed_tool_threads':limits['cpus'],'own_rss_peak_bytes':0,'terminated_by_guard':False,'timeout_seconds':limits['timeout_sec'],'argv':list(map(str,argv)),'child_limits_path':str(probe),'owned_remaining':[],'disk_start_min_bytes':disk_start,'disk_terminate_bytes':disk_stop,'cleanup_errors':[],'exit_code':None,'memory_headroom':memory}
 owned={};proc=None;failure=None;handlers={};last_checkpoint=began
 baseline={pid:row['start'] for pid,row in table().items() if row['ppid']==os.getpid()}
 def checkpoint():
  record['seconds']=time.monotonic()-began;record['last_checkpoint_unix']=time.time();atomic(receipt,record)
 def cancelled(sig,frame):
  record['cancel_signal']=sig;raise RuntimeCancelled('runtime received signal '+str(sig))
 try:
  checkpoint()
  for sig in (signal.SIGTERM,signal.SIGINT):handlers[sig]=signal.signal(sig,cancelled)
  before=observed_available_kib();disk_before=shutil.disk_usage(cwd).free
  record.update(memavailable_before_kib=before,minimum_memavailable_kib=before,diskfree_before_bytes=disk_before,minimum_diskfree_bytes=disk_before)
  initial_memory=container_memory(limits);record['memory_before']=initial_memory
  record['container_memory_peak_bytes']=initial_memory['current_bytes']
  checkpoint()
  if disk_before<disk_start:raise RuntimeUnavailable('host disk below192GiB phase start gate')
  if any(row['free_bytes']<memory['admission_required_bytes'] for row in initial_memory['boundaries']):raise RuntimeUnavailable('cgroup free memory below phase estimate plus OOM reserve')
  if before is not None and before*1024<memory['admission_required_bytes']:raise RuntimeUnavailable('MemAvailable below phase estimate plus OOM reserve')
  env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',YOSYS_MAX_THREADS=str(limits['cpus']),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',GOMAXPROCS=str(limits['cpus']),CHIP_ALLOCATED_CPUS=str(allocation['cpus']),CHIP_ALLOCATED_MEMORY_MB=str(allocation['memory_mb']))
  wrapped=[sys.executable,'-I','-B',str(HERE/'runtime_probe.py'),str(probe),*map(str,argv)]
  with log.open('wb') as out:
   proc=subprocess.Popen(wrapped,cwd=cwd,stdout=out,stderr=subprocess.STDOUT,env=env,start_new_session=True)
   record.update(status='running',pid=proc.pid,pid_start_ticks=table().get(proc.pid,{}).get('start'));checkpoint()
   while proc.poll() is None:
    rows=capture_owned(proc.pid,owned,baseline);avail=observed_available_kib()
    if avail is not None:record['minimum_memavailable_kib']=min(record['minimum_memavailable_kib'],avail) if record['minimum_memavailable_kib'] is not None else avail
    record['own_rss_peak_bytes']=max(record['own_rss_peak_bytes'],sum(rows.get(p,{}).get('rss',0) for p in [proc.pid,*owned]))
    disk_free=shutil.disk_usage(cwd).free;record['minimum_diskfree_bytes']=min(record['minimum_diskfree_bytes'],disk_free)
    current_memory=container_memory(limits);record['memory_last']=current_memory
    record['container_memory_peak_bytes']=max(record['container_memory_peak_bytes'],current_memory['current_bytes'])
    if any(row['free_bytes']<=memory['reserve_bytes'] for row in current_memory['boundaries']):record['terminated_by_container_guard']=True;raise RuntimeUnavailable('cgroup memory reached OOM reserve')
    if disk_free<disk_stop:record['terminated_by_disk_guard']=True;raise RuntimeUnavailable('host disk below128GiB own-tree controlled stop')
    if avail is not None and avail*1024<=memory['reserve_bytes']:record['terminated_by_guard']=True;raise RuntimeUnavailable('MemAvailable reached task-budget OOM reserve')
    if time.monotonic()-began>=limits['timeout_sec']:record['timed_out']=True;raise RuntimeUnavailable('tool wall timeout')
    if time.monotonic()-last_checkpoint>=5:checkpoint();last_checkpoint=time.monotonic()
    time.sleep(.25)
   record['exit_code']=proc.returncode
   if proc.returncode:raise RuntimeUnavailable('tool exited '+str(proc.returncode)+', see '+str(log))
 except BaseException as exc:
  failure=exc;record.update(error=str(exc),error_type=type(exc).__name__,status='failed')
 finally:
  # During cleanup preserve the original cancellation and prevent a second TERM
  # from skipping the failure receipt. External KILL remains outside our control.
  for sig in handlers:signal.signal(sig,signal.SIG_IGN)
  if proc is not None:
   try:record['owned_remaining']=cleanup(proc,owned,record['cleanup_errors'],baseline)
   except BaseException as exc:
    record['cleanup_errors'].append('cleanup exception: '+repr(exc))
    # Independent fallback, exact owned PID/start bindings only.
    for child,start in list(owned.items()):
     try:
      if table().get(child,{}).get('start')==start:os.kill(child,signal.SIGKILL)
     except OSError:pass
    try:
     if proc.poll() is None:os.killpg(proc.pid,signal.SIGKILL)
    except OSError:pass
    try:proc.wait(timeout=2)
    except BaseException as inner:record['cleanup_errors'].append('fallback wait: '+repr(inner))
    try:reap_owned(owned);record['owned_remaining']=remaining(owned)
    except BaseException as inner:record['cleanup_errors'].append('fallback reap: '+repr(inner))
   record['exit_code']=proc.poll()
  for key,fn in [('memavailable_after_cleanup_kib',observed_available_kib),('diskfree_after_cleanup_bytes',lambda:shutil.disk_usage(cwd).free)]:
   try:record[key]=fn()
   except BaseException as exc:record['cleanup_errors'].append(key+': '+repr(exc))
  record['owned_process_group_reaped']=not record['owned_remaining'] and (proc is None or proc.poll() is not None)
  record['status']='passed' if failure is None and record['owned_process_group_reaped'] and not record['cleanup_errors'] else 'failed'
  try:checkpoint()
  finally:
   for sig,handler in handlers.items():signal.signal(sig,handler)
 if failure:raise failure
 if record['status']!='passed':raise RuntimeUnavailable('runtime cleanup failed; see '+str(receipt))
 return record
