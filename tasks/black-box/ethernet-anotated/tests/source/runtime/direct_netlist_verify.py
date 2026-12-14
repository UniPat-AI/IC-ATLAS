"""Trusted direct-netlist F grader with exact typed original inputs."""
import hashlib,importlib.util,json,os,signal,sys,time
from concurrent.futures import ThreadPoolExecutor,as_completed
from pathlib import Path
HERE=Path(__file__).resolve().parent
HELPER=HERE/'netlist_helpers';ENGINE=HERE/'netlist_engine';TYPED=HERE/'typed_cycle'
PRIVATE=Path('/opt/private_power');HIDDEN=Path('/opt/grader');OUT=Path('/logs/verifier/native')
sys.path[:0]=[str(HERE),str(HELPER),str(ENGINE),str(TYPED)]
import cycle_replay,functional_binding,safe_snapshot,netlist_intake,bounded_runtime
import sample_compare,input_binding,official_direct
import verified_gold_guard
from types import SimpleNamespace
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb')as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def ref(p):return {'path':str(Path(p).resolve()),'sha256':sha(p)}
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,sort_keys=True)+'\n')
def rejected(ids,reason,**extra):
 return dict(status='candidate_rejected',score=0.0,total=len(ids),passed=0,cases=[dict(name=n,passed=False,evaluated=True)for n in ids],reason=reason,**extra)
def grade(package):
 OUT.mkdir(parents=True,exist_ok=True);assert not any(OUT.iterdir()),'fresh private F epoch required'
 Path('/logs').chmod(0o755);OUT.parent.chmod(0o755);OUT.chmod(0o755)
 started=time.monotonic();interface=json.loads((HERE/'interface.json').read_text());suite=json.loads((HIDDEN/'cases.json').read_text())['cases'];ids=[c['name']for c in suite];registry=json.loads((PRIVATE/'functional-workload-evidence.json').read_text());facts={r['functional_case_id']:r for r in registry['cases']}
 current_gold=verified_gold_guard.check(PRIVATE,HIDDEN,ids);save(OUT/'current-gold-check.json',current_gold)
 assert len(ids)==len(set(ids))and set(ids)==set(facts)
 cfg=PRIVATE/'direct-config.json';limits=json.loads((PRIVATE/'direct-functional-limits.json').read_text());deadline=started+limits['whole_timeout_sec']
 manager=bounded_runtime.RunManager();cycle_replay.install_run_manager(manager,ref(HELPER/'bounded_runtime.py'))
 def stop(sig,frame):
  manager.cancel_owned()
  raise InterruptedError('verifier interrupted '+str(sig))
 for sig in (signal.SIGTERM,signal.SIGINT):signal.signal(sig,stop)
 try:
  try:
   snapshot=safe_snapshot.snapshot_netlist(package,OUT/'submission',reader_uid=1000,timeout_sec=min(120,max(1,deadline-time.monotonic())));save(OUT/'submission-snapshot.json',snapshot)
  except safe_snapshot.CandidateError as exc:return rejected(ids,str(exc))
  intake_path=OUT/'intake-result.json'
  with official_direct.attach_ad_manager(SimpleNamespace(intake=netlist_intake),manager):
   rc=netlist_intake.intake(cfg,[Path(r['path'])for r in snapshot['files']],OUT/'intake',intake_path,source_root=snapshot['source_root'])
  intake=json.loads(intake_path.read_text())
  if rc==2:return rejected(ids,intake.get('error','structural netlist rejected'),intake=ref(intake_path))
  if rc or intake['status']!='accepted':raise RuntimeError('trusted structural intake failed')
  config=json.loads(cfg.read_text());source=OUT/'compile-input';source.mkdir(mode=0o755);functional=source/'functional.v';functional.write_bytes(Path(intake['artifacts']['functional.v']['path']).read_bytes());functional.chmod(0o444);assert sha(functional)==intake['functional_netlist_sha256']
  tp=json.loads((PRIVATE/'typed-transport-profile.json').read_text());formats={x:tp['input_formats'][x]for x in tp['input_format_order']}
  profile=cycle_replay.compile_model(functional,config['functional_model']['path'],interface,OUT/'compiled',compiler='/opt/ppa-cad/bin/iverilog',vvp='/opt/ppa-cad/bin/vvp',plugin=ref(HELPER/'named_settle.vpi'),input_formats=formats,timeout=min(limits['compile_timeout_sec'],max(1,deadline-time.monotonic())),uid=1002)
  binding=functional_binding.bind(intake_path,OUT/'compiled/functional-compile-receipt.json',OUT/'functional-binding.json')
  plan_path=PRIVATE/'direct-power-plan.json';plan=json.loads(plan_path.read_text());planned={r['functional_case_id']:r for r in plan['cases']};assert len(planned)==len(plan['cases'])
  (OUT/'cases').mkdir(mode=0o755)
  def one(case):
   name=case['name'];work=OUT/'cases'/name;gold=HIDDEN/case['gold']['file'];stimulus=HIDDEN/case['input']['file'];assert sha(stimulus)==case['input']['sha256']and sha(gold)==case['gold']['sha256']==facts[name]['oracle_gold_sha256']
   pc=planned.get(name);capture={}
   if pc is not None:
    from decimal import Decimal
    w=pc['window'];a=Decimal(w['start_tick'])*Decimal(str(w['time_unit_s']))/Decimal('1e-15');b=Decimal(w['end_tick'])*Decimal(str(w['time_unit_s']))/Decimal('1e-15');assert a==int(a)and b==int(b);capture=dict(capture_start_fs=int(a),capture_end_fs=int(b))
   run=cycle_replay.run_case(profile,None,work,stimulus_ref=ref(stimulus),timeout=min(limits['case_timeout_sec'],max(1,deadline-time.monotonic())),uid=1002,**capture)
   result=sample_compare.compare_samples(gold,run['output']['path'],interface,case['cycles']);assert result['defined_bits_compared']==facts[name]['oracle_defined_bits']
   alignment={'format':'chip-direct-netlist-original-comparator-transport-v1','functional_case_id':name,'case_result':result,'original_function_executed_unmodified':True,'cycle_exact':True,'comparator_sha256':sha(HERE/'sample_compare.py'),'comparator_locator':'compare_samples','reference_sha256':sha(gold),'observed':run['output'],'samples':case['cycles'],'oracle_defined_bits':result['defined_bits_compared'],'defined_bits_compared':result['defined_bits_compared'],'native_full_case_completed':True};save(work/'alignment.json',alignment)
   proof=input_binding.verify_typed_input(ref(work/'case-execution.json'),ref(OUT/'functional-binding.json'),ref(HERE/'interface.json'),ref(stimulus),ref(PRIVATE/'typed-transport-profile.json'),ref(TYPED/'cycle_replay.py'));save(work/'input-proof.json',proof)
   record=dict(name=name,**result,evaluated=True,gold_sha256=sha(gold),comparison_transport=alignment,actual_execution=ref(work/'case-execution.json'),input_proof=ref(work/'input-proof.json'));save(work/'result.json',record)
   if pc is not None:save(work/'power-case.json',{'format':'chip-direct-netlist-power-case-v1','functional_case_id':name,'power_case_id':pc['id'],'execution':ref(work/'case-execution.json'),'alignment':ref(work/'alignment.json'),'scope':profile['scope'],'window_exact':pc['window'],'original_stimulus':ref(stimulus),'replay_driver_sha256':sha(TYPED/'cycle_replay.py'),'testcase_manifest_sha256':sha(plan_path)})
   return name,record,result
  records={};results={}
  with ThreadPoolExecutor(max_workers=limits['case_workers'])as pool:
   pending=[pool.submit(one,c)for c in sorted(suite,key=lambda c:-c['cycles'])]
   try:
    for future in as_completed(pending):name,row,result=future.result();records[name]=row;results[name]=result
   except BaseException:
    manager.cancel_owned()
    for future in pending:future.cancel()
    raise
  passed=sum(r['passed']is True for r in records.values());full=dict(format='chip-direct-netlist-full-functional-v1',binding_sha256=ref(OUT/'functional-binding.json')['sha256'],case_results=results,cases=[records[n]for n in ids],ppa_functional_workload_evidence_sha256=sha(PRIVATE/'functional-workload-evidence.json'));save(OUT/'full-functional.json',full)
  report=dict(status='graded',score=passed/len(ids),passed=passed,total=len(ids),cases=[records[n]for n in ids],intake=ref(intake_path),submitted_netlist_sha256=intake['submitted_netlist_sha256'],mapping_executed=False,full_functional_result=ref(OUT/'full-functional.json'),direct_functional_binding=ref(OUT/'functional-binding.json'),seconds=time.monotonic()-started,ppa_functional_workload_evidence_sha256=sha(PRIVATE/'functional-workload-evidence.json'),verifier_producer_sha256=sha(__file__))
  report.update(current_gold_origin='verified_oracle_netlist',current_gold_production=ref(OUT/'current-gold-check.json'),historical_registry_role='Immutable qualified final release; exact raw producer/source validation is retained at author/seal time. Runtime authenticates final gold, complete canonical inputs and descriptor.')
  if passed==len(ids):report.update(binding['ppa_fields'])
  return report
 finally:
  save(OUT/'lifecycle.json',manager.cancel_owned(wait=True))
def main():
 code=0
 try:report=grade(Path('/app/submission'))
 except BaseException as exc:report=dict(status='infrastructure_failure',infrastructure_failure=True,error=type(exc).__name__+': '+str(exc));code=1
 OUT.mkdir(parents=True,exist_ok=True);save(OUT/'report.json',report);print(json.dumps(dict(status=report['status'],score=report.get('score'))),flush=True);return code
if __name__=='__main__':raise SystemExit(main())

