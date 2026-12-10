"""Private all-case orchestration; input/timing/native tools use frozen common APIs."""
import argparse,concurrent.futures,hashlib,importlib.util,json,os,signal,sys,time
from pathlib import Path

def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(p):return {'path':str(Path(p).resolve()),'sha256':sha(p)}
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+'\n')
def checked(r):
 p=Path(r['path']);assert p.is_absolute() and sha(p)==r['sha256'],'trusted artifact changed: '+str(p)
 return p
def module(r,n):
 p=checked(r);s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);sys.modules[n]=m;s.loader.exec_module(m);return m

def zero(ids,reason):
 return {'format':'chip-direct-netlist-full-functional-v1','status':'candidate_rejected','score_f':0.0,'passed':0,'total':len(ids),'reason':str(reason),'mapping_executed':False,'power':None,'cases':[{'name':n,'passed':False,'evaluated':True} for n in ids],'case_results':{n:{'name':n,'passed':False,'evaluated':True} for n in ids}}

def candidate_timeout_failure(target, source, gold, case, record, profile, interface, cfg, options, error):
 """Only an authenticated owned per-case wall-budget expiry is candidate failure.

 Unknown process exits, signals and incomplete output retain the original
 infrastructure exception. Raw execution receipts are never rewritten.
 """
 target=Path(target).resolve()
 metadata={'format':'chip-jls-typed-case-failure-classification-v1',
           'policy_sha256':'8088e146755a149d8c5ff32285c69d65770532221697bbfb5b28a61d4d7b3c31',
           'caller_source':ref(__file__),'original_error_type':type(error).__name__,'original_error':str(error)}
 def infrastructure(reason):
  save(target/'case-failure-classification.json',dict(metadata,classification='infrastructure_error',reason=reason))
  return None
 def require(value,message):
  if not value:raise ValueError(message)
 def document(path):
  path=Path(path)
  require(path.is_file() and not path.is_symlink() and path.stat().st_size<=1048576,'missing or invalid owned execution receipt')
  value=json.loads(path.read_text())
  require(type(value)is dict,'execution receipt must be an object')
  return value
 try:
  legacy_path=target/'case-replay-execution.json'
  actual_path=target/'case-execution.json'
  if not legacy_path.is_file() or not actual_path.is_file():
   return infrastructure('no complete original legacy and typed-case receipts; no timeout inferred')
  legacy=document(legacy_path);actual=document(actual_path)
  runtime_path=target/'case-replay.stdout.runtime.json'
  require(legacy['runtime_receipt']==actual['runtime_receipt']==ref(runtime_path),'runtime receipt reference differs')
  runtime=document(checked(legacy['runtime_receipt']))
  if (legacy.get('timed_out')is not True or actual.get('timed_out')is not True
      or runtime.get('timed_out')is not True or runtime.get('status')!='failed'
      or runtime.get('error_type')!='TimeoutExpired'):
   return infrastructure('not an explicit owned per-case wall-budget expiry')
  plugin=Path(profile['plugin']['path'])
  expected=[profile['vvp']['path'],'-n','-M',str(plugin.parent),'-m',plugin.stem,profile['model']['path'],
            '+INPUT='+str(target/'stimulus.rows'),'+OUTPUT='+str(target/'observed.txt')]
  if options.get('capture_start_fs')is not None:
   expected+=['+OWN_VCD='+str(target/'own.vcd'),'+OWN_START_FS='+str(options['capture_start_fs'])]
   if options.get('capture_end_fs')is not None:expected+=['+OWN_END_FS='+str(options['capture_end_fs'])]
  require(legacy.get('argv')==actual.get('argv')==runtime.get('argv')==expected
          and legacy.get('cwd')==actual.get('cwd')==runtime.get('cwd')==str(target),'actual case argv/cwd differs')
  require(actual.get('format')=='chip-direct-netlist-cycle-execution-v1'
          and actual.get('producer_source_sha256')==cfg['cycle_runtime']['sha256']
          and legacy.get('runtime_source_sha256')==actual.get('runtime_source_sha256')
              ==runtime.get('runtime_sha256')==cfg['bounded_runtime']['sha256']
          and runtime.get('format')=='chip-bounded-subtree-runtime-v1'
          and runtime.get('execution_policy')=='inherited_file_stdio_v1'
          and runtime.get('limits')=={'timeout_sec':cfg['case_timeout_sec']},'case/runtime source or per-case budget identity differs')
  require(legacy.get('compiler_uid')==actual.get('compiler_uid')==runtime.get('tool_uid')==1002,'actual tool UID differs')
  require(type(legacy.get('exit_code'))is int and legacy['exit_code']==actual.get('exit_code')==runtime.get('exit_code')
          and legacy.get('owned_process_tree_reaped')is True and actual.get('owned_process_tree_reaped')is True
          and runtime.get('owned_process_tree_reaped')is True and runtime.get('owned_process_group_reaped')is True
          and legacy.get('cleanup_errors')==actual.get('cleanup_errors')==runtime.get('cleanup_errors')==[]
          and runtime.get('owned_remaining')==[] and runtime.get('subreaper_isolated_per_call')is True,
          'case timeout lacks successful owned-process cleanup')
  forbidden=('cancel_signal','external_signal','guard_triggered','resource_guard_triggered','oom','oom_killed','supervisor_error')
  require(not any(item.get(key)for item in (legacy,actual,runtime)for key in forbidden),'outer cancellation, guard, OOM or supervisor failure')
  for seconds in (legacy.get('elapsed_seconds'),actual.get('elapsed_seconds'),runtime.get('seconds')):
   require(type(seconds)in(int,float) and seconds==seconds and abs(seconds)!=float('inf')
           and seconds>=cfg['case_timeout_sec'],'receipt does not establish the actual per-case deadline')
  pid=runtime.get('pid');start=runtime.get('pid_start_ticks');owned=runtime.get('owned_pid_start_ticks')
  require(type(pid)is int and pid>0 and type(start)is int and start>0 and type(owned)is dict
          and owned.get(str(pid))==start,'owned tool PID/start identity absent')
  for sent in runtime.get('signals',[]):
   require(type(sent)is dict and sent.get('signal')in(9,15)
           and owned.get(str(sent.get('pid')))==sent.get('start'),'timeout cleanup signal identity differs')
  for item in (profile['model'],profile['vvp'],profile['plugin'],profile['compile_receipt'],cfg['cycle_runtime'],cfg['bounded_runtime']):checked(item)
  require(actual.get('compiled_model')==profile['model'] and actual.get('compile_receipt')==profile['compile_receipt']
          and actual.get('plugin')==profile['plugin'],'actual model/plugin/compile binding differs')
  require(actual.get('public_input_initialization')==profile['public_input_initialization']
          and actual.get('fall_boundary_policy')==profile['fall_boundary_policy']
          and actual.get('capture_start_fs')==options.get('capture_start_fs')
          and actual.get('capture_end_fs')==options.get('capture_end_fs')
          and actual.get('no_state_initialization')is True and actual.get('new_physical_tick_added')is False
          and actual.get('capture_end_stops_dump_only')is True,'original producer recipe differs')
  stimulus=actual['stimulus'];copied=target/'stimulus.rows';expected_sha=record['raw_stimulus_sha256']
  require(actual.get('stimulus_unchanged')is True and sha(source)==sha(copied)==expected_sha
          and sha(gold)==record['oracle_gold_sha256']
          and stimulus.get('path')==str(copied) and stimulus.get('original_path')==str(Path(source).resolve())
          and stimulus.get('sha256')==stimulus.get('original_sha256')==expected_sha
          and actual.get('actual_stimulus_sha256_after')==actual.get('original_stimulus_sha256_after')==expected_sha
          and stimulus.get('input_formats')==profile['input_formats']
          and stimulus.get('input_format_order')==profile['input_format_order']
          and stimulus.get('original_complete_input_rows')==actual.get('original_complete_input_rows')==case['samples'],
          'complete original/actual input or gold changed')
  for suffix,key in [('stdout','stdout_sha256'),('stderr','stderr_sha256')]:
   require(sha(target/('case-replay.'+suffix))==legacy.get(key)==actual.get(key),'actual case execution logs changed')
  require(runtime.get('log')==str(target/'case-replay.stdout'),'runtime stdout transport differs')
  if 'output'in actual:
   require(checked(actual['output'])==target/'observed.txt','actual output reference differs')
  else:require(not(target/'observed.txt').exists(),'unrecorded output appeared')
  receipt=target/'case-failure-classification.json'
  save(receipt,dict(metadata,classification='candidate_case_failure',reason='candidate_case_wall_budget',
                    legacy_execution=ref(legacy_path),typed_execution=ref(actual_path),runtime_receipt=ref(runtime_path)))
  return {'name':case['name'],'functional_case_id':case['name'],'configuration_id':'default','passed':False,'evaluated':True,
          'samples':case['samples'],'reason':'candidate_case_wall_budget','actual_process_exit_code':legacy['exit_code'],
          'execution':ref(actual_path),'runtime_receipt':ref(runtime_path),'classification':ref(receipt),
          'functional_model_sha256':profile['model']['sha256'],'candidate_runtime_failure':str(error)}
 except (OSError,ValueError,KeyError,TypeError,AssertionError)as guard_error:
  return infrastructure(type(guard_error).__name__+': '+str(guard_error))


def run(args):
 cfg=json.loads(args.config.read_text());ids=cfg['expected_case_ids']
 if args.work.exists() or args.output.exists():raise ValueError('fresh private work/output required')
 for r in cfg['source_closure']:checked(r)
 if not ids or len(ids)!=len(set(ids)):raise ValueError('independent fixed denominator required')
 args.work.mkdir(parents=True,mode=0o711)
 for p in [Path('/logs'),args.work.parent,args.work]:p.chmod(p.stat().st_mode|0o111)
 sys.path.insert(0,str(checked(cfg['intake_engine']).parent))
 snapshot=module(cfg['snapshot_engine'],'_jls_submitted_snapshot');intake=module(cfg['intake_engine'],'_jls_submitted_intake')
 try:frozen=snapshot.snapshot_netlist(args.submission,args.work/'snapshot',reader_uid=1000,timeout_sec=cfg['snapshot_timeout_sec'],limits=cfg['snapshot_limits'])
 except snapshot.CandidateError as error:return zero(ids,error)
 save(args.work/'snapshot.json',frozen);ip=args.work/'intake.json'
 code=intake.intake(checked(cfg['ad_config']),[Path(r['path']) for r in frozen['files']],args.work/'intake',ip,source_root=frozen['source_root'])
 accepted=json.loads(ip.read_text())
 if code==2 and accepted['status']=='candidate_rejected':return zero(ids,accepted.get('error','structural netlist rejected'))
 if code or accepted['status']!='accepted':raise RuntimeError('trusted intake failed')
 cycle=module(cfg['cycle_runtime'],'_jls_submitted_typed_cycle');bounded=module(cfg['bounded_runtime'],'_jls_submitted_manager');manager=bounded.RunManager();cycle.install_run_manager(manager,cfg['bounded_runtime'])
 binder=module(cfg['binding_validator'],'_jls_submitted_binding');comparer=module(cfg['comparator'],'_jls_original_defined_comparer');canonical=module(cfg['canonical_runtime'],'_jls_canonical_runtime');score=module(cfg['scorer'],'_jls_original_v5')
 interface=json.loads(checked(cfg['interface']).read_text());index=json.loads(checked(cfg['case_index']).read_text());registry=json.loads(checked(cfg['functional_registry']).read_text());records,_=score.validate_functional_workload_evidence(registry,ids,['default'])
 if [r['name'] for r in index['cases']]!=ids:raise ValueError('complete case order differs from independent registry')
 configuration=canonical.load_configuration(task_root=None,task_kind='jpegls_encoder',descriptor_path=checked(cfg['configuration']))
 portmap=json.loads(checked(cfg['port_bijection']).read_text())
 original=portmap['source_interface'];rename=portmap['mapping']
 if ({group:{rename[pin]:width for pin,width in original[group].items()} for group in ('inputs','outputs')}!=interface
     or any([rename[pin] for pin in original[group]]!=list(interface[group]) for group in ('inputs','outputs'))
     or configuration['context']['inputs']!=list(map(list,original['inputs'].items()))
     or configuration['context']['outputs']!=list(map(list,original['outputs'].items()))):raise ValueError('private port bijection does not preserve the retained canonical protocol')
 profile_util=module(cfg['profile_locations'],'_jls_transport_locations');profile_util.verify_profile_projection(cfg['profile_projection'])
 def interrupted(sig,frame):manager.cancel_owned(wait=True);raise InterruptedError(str(sig))
 for sig in [signal.SIGTERM,signal.SIGINT]:signal.signal(sig,interrupted)
 try:
  plugin_dir=args.work/'runtime-plugin';plugin_dir.mkdir(mode=0o755);plugin=plugin_dir/'named_settle.vpi';plugin.write_bytes(checked(cfg['plugin']).read_bytes());plugin.chmod(0o444)
  transport=json.loads(checked(cfg['transport_profile']).read_text())
  formats={name:transport['input_formats'][name] for name in interface['inputs'] if name!='clk'}
  profile=cycle.compile_model(accepted['artifacts']['functional.v']['path'],checked(cfg['cell_model']),interface,args.work/'compile',compiler=checked(cfg['compiler']),vvp=checked(cfg['vvp']),plugin=ref(plugin),clock_port='clk',timeout=cfg['compile_timeout_sec'],input_formats=formats)
  bp=args.work/'functional-binding.json';bound=binder.bind(ip,profile['compile_receipt']['path'],bp)
  plan=json.loads(checked(cfg['power_plan']).read_text());planned,_=score.validate_power_plan(plan);score.validate_power_functional_plan(plan,registry,ids)
  by_fid={r['functional_case_id']:r for r in planned.values()}
  if len(by_fid)!=len(planned):raise ValueError('one capture per fixed functional case required')
  root=checked(cfg['case_index']).parent;(args.work/'cases').mkdir()
  checker=module(cfg['input_validator'],'_jls_typed_input_validator');transport=json.loads(checked(cfg['transport_profile']).read_text())
  def one(case):
   fid=case['name'];r=records[fid];source=root/case['input'];gold=root/case['expected']
   if sha(source)!=r['raw_stimulus_sha256'] or sha(gold)!=r['oracle_gold_sha256']:raise ValueError('fixed original input/gold changed')
   kwargs={}
   if fid in by_fid:
    from decimal import Decimal
    window=by_fid[fid]['window'];kwargs={key:int(Decimal(window[field])*Decimal(str(window['time_unit_s']))*Decimal(10**15)) for key,field in [('capture_start_fs','start_tick'),('capture_end_fs','end_tick')]}
   work=args.work/'cases'/fid
   try:execution=cycle.run_case(profile,None,work,stimulus_ref=ref(source),timeout=cfg['case_timeout_sec'],uid=1002,**kwargs)
   except RuntimeError as error:
    failed=candidate_timeout_failure(work,source,gold,case,r,profile,interface,cfg,kwargs,error)
    if failed is None:raise
    return failed
   verdict=comparer.compare_native_outputs(execution['output']['path'],gold,cycle.row_outputs(interface),case['samples'])
   digest=canonical.canonical_full_input(execution['stimulus']['path'],configuration=configuration,input_format='pinput')
   if digest!=r['canonical_stimulus_sha256']:raise ValueError('actual full input differs from canonical original')
   row={'name':fid,'functional_case_id':fid,'configuration_id':'default','passed':verdict['passed'],'evaluated':True,'samples':case['samples'],'canonical_stimulus_sha256':digest,'oracle_gold_sha256':sha(gold),'oracle_comparator_sha256':registry['oracle_comparator_sha256'],'verdict':verdict,'execution':ref(work/'case-execution.json'),'actual_input':execution['stimulus'],'output':execution['output'],'functional_model_sha256':profile['model']['sha256']}
   if fid in by_fid:
    proof=checker.verify_typed_input(ref(work/'case-execution.json'),ref(bp),transport['interface'],ref(source),cfg['transport_profile'],cfg['cycle_runtime']);save(work/'typed-input-binding.json',proof)
    row.update(vcd=execution['vcd'],**kwargs,typed_input_binding=ref(work/'typed-input-binding.json'),transport_profile=cfg['transport_profile'],interface=transport['interface'],cycle_runtime=cfg['cycle_runtime'],original_stimulus=ref(source))
   save(work/'alignment.json',row);return row
  completed={}
  with concurrent.futures.ThreadPoolExecutor(max_workers=cfg['max_parallel']) as pool:
   futures={pool.submit(one,c):c['name'] for c in sorted(index['cases'],key=lambda r:-r['samples'])}
   for future in concurrent.futures.as_completed(futures):
    row=future.result();completed[row['name']]=row;save(args.work/'progress.json',{'finished':len(completed),'passed':sum(r['passed'] for r in completed.values()),'total':len(ids)})
  cases=[completed[n] for n in ids];passed=sum(r['passed'] for r in cases)
  report={'format':'chip-direct-netlist-full-functional-v1','status':'completed','configuration_id':'default','passed':passed,'total':len(ids),'score_f':passed/len(ids),'cases':cases,'case_results':{r['name']:r for r in cases},'binding_sha256':sha(bp),'ppa_functional_workload_evidence_sha256':cfg['functional_registry']['sha256'],'expected_case_ids':ids,'compiled_model':profile['model'],'compile_receipt':profile['compile_receipt'],'functional_binding_path':str(bp),'functional_binding_sha256':sha(bp),'functional_intake_path':str(ip),'functional_intake_sha256':sha(ip),'producer_source_sha256':cfg['cycle_runtime']['sha256'],'all_public_output_ports':list(interface['outputs']),'compared_row_fields':list(cycle.row_outputs(interface)),'oracle_comparator_sha256':registry['oracle_comparator_sha256'],'complete_original_case_set':True,'mapping_executed':False}
  report.update({k:v for k,v in bound['functional_binding'].items() if k!='format'});report.update(bound['ppa_fields']);save(args.output,report)
  if passed==len(ids):
   assembler=module(cfg['job_assembler'],'_jls_private_job_assembler');assembler.write_job(cfg,args.work,args.output,ip,bp,report)
  return report
 finally:
  save(args.work/'cleanup.json',manager.cancel_owned(wait=True))

def main():
 p=argparse.ArgumentParser()
 for name in ['config','submission','work','output']:p.add_argument('--'+name,type=Path,required=True)
 args=p.parse_args()
 try:result=run(args);save(args.output,result);return 0
 except BaseException as error:
  failure={'status':'infrastructure_error','error_type':type(error).__name__,'error':str(error),'score_f':None,'power':None}
  if not args.output.exists():save(args.output,failure)
  return 2
if __name__=='__main__':raise SystemExit(main())
