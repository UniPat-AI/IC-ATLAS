"""CV wiring: accepted common netlist, common event runtime, unchanged original comparator.
No structural parser, stimulus rewrite, comparator or cell model is implemented here.
"""
from pathlib import Path
import concurrent.futures,hashlib,importlib.util,json,os,resource,shutil,sys,time,signal,threading
sys.dont_write_bytecode=True

def sha(path):
 with Path(path).open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def load(ref,name):
 path=Path(ref['path']);assert path.is_file()and sha(path)==ref['sha256'],path
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def save(path,value):
 path=Path(path);temporary=path.with_suffix(path.suffix+'.tmp');temporary.write_text(json.dumps(value,sort_keys=True,indent=2,allow_nan=False)+'\n');temporary.replace(path)
def ref(path):return {'path':str(path),'sha256':sha(path)}

def run(config_path,output):
 cfg=json.loads(Path(config_path).read_text());output=Path(output).resolve();output.mkdir(exist_ok=False,mode=0o755)
 for path,want in cfg['frozen_input_sha256'].items():assert sha(path)==want,path
 accepted=json.loads(Path(cfg['accepted_intake']['path']).read_text());assert sha(cfg['accepted_intake']['path'])==cfg['accepted_intake']['sha256']and accepted['status']=='accepted'and accepted['mapping_executed']is False
 for name,r in accepted['artifacts'].items():assert sha(r['path'])==r['sha256'],name
 interface=json.loads(Path(cfg['interface']['path']).read_text());assert sha(cfg['interface']['path'])==cfg['interface']['sha256']
 corpus=json.loads(Path(cfg['corpus']['path']).read_text());ids=cfg['expected_case_ids'];cases=corpus['cases'];assert len(cases)==len(ids)==len(set(ids)) and set(ids)=={c['name']for c in cases}
 selector=output/'case-selector.json';save(selector,{'format':'chip-independent-functional-case-selector-v1','expected_case_ids':ids})
 event=load(cfg['event_runtime'],'qualified_shared_event_runtime');align=load(cfg['event_alignment'],'qualified_original_event_alignment');binder=load(cfg['functional_binding'],'qualified_root_functional_binding')
 runtime=load(cfg['process_runtime'],'qualified_owned_process_runtime');manager=runtime.RunManager()
 hook=load(cfg['event_manager'],'qualified_event_manager_hook');hook.install_event_manager(event,manager,cfg['event_runtime'],cfg['process_runtime'])
 classifier=load(cfg['case_classifier'],'qualified_case_failure_classifier')
 previous_handlers={}
 def cancelled(signum,frame):
  manager.cancel_owned(wait=False)
  raise runtime.RuntimeCancelled('functional grade interrupted by signal '+str(signum))
 if threading.current_thread()is threading.main_thread():
  for sig in (signal.SIGTERM,signal.SIGINT):previous_handlers[sig]=signal.signal(sig,cancelled)

 try:
  # Readable exact copies retain accepted source identity for actual UID1002 compiler.
  source=output/'accepted-functional.v';source.write_bytes(Path(accepted['artifacts']['functional.v']['path']).read_bytes());source.chmod(0o644)
  model=output/'fixed-cells.v';model.write_bytes(Path(cfg['cell_model']['path']).read_bytes());model.chmod(0o644)
  assert sha(source)==accepted['functional_netlist_sha256']and sha(model)==accepted['functional_model_sha256']==cfg['cell_model']['sha256']
  runtime_directory=output/'runtime';runtime_directory.mkdir(mode=0o755);plugin=runtime_directory/'named_settle.vpi';plugin.write_bytes(Path(cfg['plugin']['path']).read_bytes());plugin.chmod(0o644);assert sha(plugin)==cfg['plugin']['sha256']
  status={'status':'running','format':'chip-cv-direct-netlist-full-functional-run-v1','accepted_intake':cfg['accepted_intake'],'new_actual_full_F':True,'old_generic_F_reused':False,'source_cell_model_sha256':sha(model),'commands_runtime':cfg['event_runtime'],'comparator':cfg['comparator'],'cases':{},'errors':{}};save(output/'execution.json',status)
  library_profile=json.loads(Path(cfg['functional_library_profile']['path']).read_text())
  assert sha(cfg['functional_library_profile']['path'])==cfg['functional_library_profile']['sha256']
  assert library_profile['model_sha256']==sha(model) and library_profile['liberty_sha256']==accepted['library_sha256']
  assert library_profile['icarus_flags']==['-g2012','-gno-specify','-DTETRAMAX'] and library_profile['undefined_macros']==['NTC','RECREM'] and library_profile['specify_enabled'] is False and library_profile['sdf_annotation'] is False
  flags=library_profile['icarus_flags']
  started=time.monotonic();profile=event.compile_model(source,model,interface,output/'compilation',compiler=cfg['compiler']['path'],vvp=cfg['vvp']['path'],plugin=ref(plugin),cycle_runtime=cfg['cycle_runtime'],timeout=cfg['compile_timeout_sec'],uid=cfg['compiler_uid'],compile_argv_factory=lambda compiler,tail:[str(compiler),*flags,*tail[1:]])
  save(output/'compile-resources.json',{'elapsed_seconds':time.monotonic()-started,'maximum_reaped_child_RSS_kb':resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,'compile_source_bytes':source.stat().st_size,'fixed_model_bytes':model.stat().st_size,'actual_compiler_receipt':profile['compile_receipt']})
  owner=None
  try:
   owner=binder.bind(cfg['accepted_intake']['path'],profile['compile_receipt']['path'],output/'submitted-netlist-functional-binding.json');save(output/'functional-owner.json',owner)
  except Exception as error:
   # Pure additional cost-binding failure does not erase an actual functional run.
   status['cost_binding_error']=type(error).__name__+': '+str(error);save(output/'execution.json',status)
  case_root=output/'cases';case_root.mkdir(mode=0o755)
  def replay_one(case):
   source_trace=Path(cfg['hidden_root'])/case['file'];events,_=align.original_events(source_trace,case,interface)
   directory=case_root/hashlib.sha256(case['name'].encode()).hexdigest()[:16]
   capture=cfg.get('power_capture_start_fs',{}).get(case['name'])
   # Independent source/payload identities are rendered from trusted original
   # events BEFORE the model runs. Never copy digests from its execution receipt.
   normalized={'format':'chip-original-normalized-input-events-v1','input_port_order':profile['input_port_order'],'events':events}
   expected_source=hashlib.sha256((json.dumps(normalized,sort_keys=True,indent=2,allow_nan=False)+'\n').encode()).hexdigest()
   expected_stimulus=hashlib.sha256(('\n'.join(align.stimulus(events,interface))+'\n').encode()).hexdigest()
   raised=None
   try:event.run_case(profile,events,directory,timeout=cfg['case_timeout_sec'],uid=cfg['compiler_uid'],capture_start_fs=capture)
   except Exception as error:raised=error
   execution=ref(directory/'case-execution.json')
   classification=classifier.classify_case(execution,ref(output/'compilation/model-profile.json'),expected_normalized_source_sha256=expected_source,expected_stimulus_sha256=expected_stimulus,expected_case_timeout_sec=cfg['case_timeout_sec'],expected_case_uid=cfg['compiler_uid'])
   save(directory/'case-classification.json',classification)
   if classification['category']=='candidate_failure':
    result={'name':case['name'],'passed':False,'evaluated':True,'full_case_completed':False,'samples':0,'expected_samples':case['samples'],'failure_reason':classification['reason']}
    aligned={'format':'chip-classified-candidate-execution-failure-v1','functional_case_id':case['name'],'actual_execution':execution,'classification':ref(directory/'case-classification.json'),'case_result':result,'original_function_executed_unmodified':False}
   elif classification['category']=='completed':
    if raised is not None:raise raised
    aligned=align.compare_recorded(execution,interface,source_trace,case,comparator_path=cfg['comparator']['path'],expected_comparator_sha256=cfg['comparator']['sha256'],dependency_sha256=cfg['comparator_dependencies'],strict=False)
   else:raise RuntimeError('trusted event execution infrastructure failure: '+classification['reason']) from raised
   save(directory/'alignment.json',aligned);return case['name'],aligned['case_result'],ref(directory/'alignment.json'),execution
  summaries={};executions={}
  with concurrent.futures.ThreadPoolExecutor(max_workers=cfg['replay_jobs'])as pool:
   futures={pool.submit(replay_one,c):c['name']for c in cases}
   for future in concurrent.futures.as_completed(futures):
    name=futures[future]
    try:
     name,result,summary,execution=future.result();status['cases'][name]=result;summaries[name]=summary;executions[name]=execution
    except Exception as error:status['errors'][name]=type(error).__name__+': '+str(error)
    save(output/'execution.json',status)
  result={'format':'chip-direct-netlist-full-functional-v1','binding_sha256':None if owner is None else owner['binding_sha256'],'case_results':status['cases'],'case_alignments':summaries,'case_executions':executions,'expected_case_ids':ids,'expected_case_ids_source':ref(selector),'intake':cfg['accepted_intake'],'functional_cell_model_source':ref(model),'actual_compilation':profile['compile_receipt'],'compiled_model':profile['model'],'interface':cfg['interface'],'corpus':cfg['corpus'],'comparator':cfg['comparator'],'event_runtime':cfg['event_runtime'],'event_alignment':cfg['event_alignment'],'process_runtime':cfg['process_runtime'],'event_manager':cfg['event_manager'],'case_classifier':cfg['case_classifier'],'actual_replay_jobs':cfg['replay_jobs'],'errors':status['errors'],'all_original_cases_completed':not status['errors']and set(status['cases'])==set(ids),'old_generic_F_reused':False}
  if result['all_original_cases_completed']:
   result.update(score=sum(row['passed']for row in status['cases'].values())/len(ids),passed_cases=sum(row['passed']for row in status['cases'].values()),total=len(ids));result['passed']=result['score']==1
  save(output/'functional.json',result)
  for path,want in cfg['frozen_input_sha256'].items():assert sha(path)==want,path
  status.update(status='passed_actual_full_F'if result.get('passed')and owner is not None else 'completed_functional_failure'if result['all_original_cases_completed']and owner is not None else'infrastructure_error',elapsed_seconds=time.monotonic()-started,full_report=ref(output/'functional.json'),binding_metadata_available=owner is not None,maximum_reaped_child_RSS_kb=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss,new_synthesis=False,new_optimization=False,new_mapping=False,P_and_stock='pending separate common direct P and native-only image qualification')
  save(output/'execution.json',status);return 0 if status['status']=='passed_actual_full_F'else 1
 finally:
  cleanup=manager.cancel_owned(wait=True)
  for sig,handler in previous_handlers.items():signal.signal(sig,handler)
  if cleanup.get('supervisors_remaining'):raise RuntimeError('owned functional supervisors remain after cleanup')

if __name__=='__main__':
 import argparse
 parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--output',required=True);args=parser.parse_args();sys.exit(run(args.config,args.output))
