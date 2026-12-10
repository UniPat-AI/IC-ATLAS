"""Explicit profile-only composition of already qualified runtime sources.
No new process lifecycle algorithm; the caller also guards the complete phase.
"""
import hashlib,importlib.util,math,json,sys,threading
from pathlib import Path
EXPECTED={'runtime_composition': 'f7f1a44b353469d4e2edfae5fa922eaac48d33b5e5018d9e32483828655adf68', 'bounded_runtime': 'bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638', 'headroom_runtime': '001f5b7af6ff0ca59029b18e6779c02aee159cc8f008026b03a39f8263b94416', 'headroom_probe': 'fdb9c6e97bc4d38c653456ed936ebc5fe68e87eb4057780eabf84239adb0c14e'}
def validate_runtime(config):
 limits=config['limits'];mode=limits.get('runtime_mode','bounded')
 if mode=='bounded':return None
 if mode!='no_task_hard_limits' or limits.get('memory_mb') is not None:raise ValueError('explicit profile runtime requires bounded mode or nohard with memory_mb=null')
 for key in ['cpus','timeout_sec']:
  x=limits[key]
  if isinstance(x,bool) or not isinstance(x,(float,int)) or not math.isfinite(x) or x<=0:raise ValueError('invalid nohard runtime '+key)
 if not isinstance(limits['cpus'],int):raise ValueError('nohard CPU tool thread count must be integer')
 memory=limits.get('memory_headroom',{})
 if (memory.get('format')!='chip-cgroup-phase-headroom-v1'
     or type(memory.get('reference_peak_bytes'))is not int or memory['reference_peak_bytes']<=0):raise ValueError('explicit portable phase/cgroup memory guard required')
 for key in ['start_min_diskfree_mb','terminate_diskfree_mb']:
  x=limits.get(key)
  if isinstance(x,bool) or not isinstance(x,int) or x<=0:raise ValueError('explicit positive scoped disk guard required')
 if limits['start_min_diskfree_mb']<limits['terminate_diskfree_mb']:raise ValueError('disk start gate below stop gate')
 policy=config.get('execution_policy',{})
 if policy.get('mode')!='headroom' or policy.get('runtime_mode')!='no_task_hard_limits' or policy.get('whole_stage_guard_required') is not True:raise ValueError('explicit complete-phase headroom composition required')
 support=config['measurement_profile'].get('runtime_support')
 if not isinstance(support,dict) or set(support)!=set(EXPECTED):raise ValueError('exact common nohard source closure required')
 for key,checksum in EXPECTED.items():
  r=support[key];p=Path(r['path'])
  if r.get('sha256')!=checksum or not p.is_absolute() or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest()!=checksum:raise ValueError('qualified nohard source mismatch '+key)
 if Path(support['headroom_probe']['path']).resolve()!=Path(support['headroom_runtime']['path']).resolve().with_name('runtime_probe.py'):raise ValueError('headroom runtime loads another probe')
 return support

def create_manager(config):
 support=validate_runtime(config)
 if support is None:return None
 path=Path(support['runtime_composition']['path']);spec=importlib.util.spec_from_file_location('_explicit_latch_common_runtime_composition',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 manager=module.create_manager(support['bounded_runtime'],support['headroom_runtime'])
 sequential=manager.run
 def isolated(argv,cwd,log,limits):
  if limits!=config['limits']:raise ValueError('isolated latch limits differ from checked configuration')
  if threading.current_thread() is threading.main_thread() and len(threading.enumerate())==1:
   return sequential(argv,cwd,log,limits)
  log=Path(log);request=log.with_name(log.name+'.isolated-request.json')
  if request.exists():raise ValueError('fresh isolated latch request required')
  request.write_text(json.dumps({'argv':list(map(str,argv)),'cwd':str(Path(cwd).resolve()),'log':str(log.resolve()),'config':config},sort_keys=True)+'\n')
  receipt=manager.run_process([sys.executable,'-I','-B',str(Path(__file__).resolve()),'--isolated-latch-tool',str(request)],cwd,limits['timeout_sec']+30,stem='isolated-latch-tool',log_dir=log.parent)
  if receipt['exit_code']!=0 or receipt['timed_out'] or receipt['cleanup_errors'] or not receipt['owned_process_tree_reaped']:
   raise RuntimeError('isolated latch supervisor failed; see '+str(log.parent/'isolated-latch-tool-execution.json'))
  result=json.loads(log.with_suffix(log.suffix+'.runtime.json').read_text())
  if result['status']!='passed' or result['cleanup_errors'] or result['owned_remaining'] or result['argv']!=list(map(str,argv)):
   raise RuntimeError('native latch execution or owned cleanup failed')
  return log.read_text(errors='replace')
 isolated.parallel_view_workers=max(1,config['limits']['container_resources']['cpus']//config['limits']['cpus'])
 isolated.cancel_owned=manager.cancel_owned
 manager.run=isolated
 return manager

def isolated_main(request_path):
 request=json.loads(Path(request_path).read_text());config=request['config'];support=validate_runtime(config)
 if support is None:raise ValueError('isolated latch execution requires qualified headroom runtime')
 expected=config['measurement_profile']['source_hashes']['runtime_adapter.py']
 if hashlib.sha256(Path(__file__).read_bytes()).hexdigest()!=expected:raise ValueError('isolated latch adapter source changed')
 ref=support['headroom_runtime'];spec=importlib.util.spec_from_file_location('_isolated_latch_headroom',ref['path']);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 receipt=module.run(request['argv'],request['cwd'],request['log'],config['limits'])
 if receipt['status']!='passed' or receipt['cleanup_errors'] or receipt['owned_remaining']:raise RuntimeError('native latch execution or owned cleanup failed')

if __name__=='__main__':
 if len(sys.argv)!=3 or sys.argv[1]!='--isolated-latch-tool':raise ValueError('explicit isolated latch request required')
 isolated_main(sys.argv[2])
