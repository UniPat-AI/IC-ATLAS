"""Private typed PPA job writer; fixed independent inputs and same compiled graph."""
import hashlib,importlib.util,json,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
PRIVATE=Path('/opt/private_power');HIDDEN=Path('/opt/grader');F=Path('/logs/verifier/native')
HELPER=HERE/'netlist_helpers';sys.path[:0]=[str(HELPER),str(HERE/'typed_cycle'),str(HERE/'netlist_engine')]
import official_direct
import verified_gold_guard
import bounded_runtime,cycle_replay,input_binding,sample_compare,typed_power_capture
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def ref(p):return {'path':str(Path(p).resolve()),'sha256':sha(p)}
def save(p,v):Path(p).write_text(json.dumps(v,indent=2,sort_keys=True)+'\n')
def capture_power(plan, suite):
 from decimal import Decimal
 cfg=json.loads((PRIVATE/'direct-config.json').read_text());limits=json.loads((PRIVATE/'direct-functional-limits.json').read_text());interface=json.loads((HERE/'interface.json').read_text())
 byid={c['name']:c for c in suite};fixed=[]
 for pc in plan['cases']:
  c=byid[pc['functional_case_id']];window=pc['window'];unit=Decimal(str(window['time_unit_s']))/Decimal('1e-15')
  start=Decimal(window['start_tick'])*unit;end=Decimal(window['end_tick'])*unit
  if start!=int(start) or end!=int(end):raise ValueError('power window must resolve to exact fs')
  fixed.append(dict(id=pc['id'],functional_case_id=c['name'],f_record=F/'cases'/c['name']/'power-case.json',stimulus=HIDDEN/c['input']['file'],gold=HIDDEN/c['gold']['file'],capture_start_fs=int(start),capture_end_fs=int(end),cycles=c['cycles']))
 def compare(gold,output,case):
  result=sample_compare.compare_samples(gold,output['path'],interface,case['cycles'])
  return dict(passed=result['passed'],oracle_defined_bits=result['defined_bits_compared'],samples=case['cycles'],comparator_sha256=sha(HERE/'sample_compare.py'),result=result)
 def check(execution,binding,stimulus):
  return input_binding.verify_typed_input(execution,binding,ref(HERE/'interface.json'),stimulus,ref(PRIVATE/'typed-transport-profile.json'),ref(HERE/'typed_cycle/cycle_replay.py'))
 def align(original,run,comparison,case,proof):
  result=dict(original);result['observed']=run['output'];result['power_input_proof']=proof;return result
 records,summary=typed_power_capture.capture(root=F.parent/'native-power-capture',config=cfg,binding_path=F/'functional-binding.json',cases=fixed,cycle=cycle_replay,input_check=check,compare=compare,align=align,compile_timeout=limits['compile_timeout_sec'],case_timeout=limits['case_timeout_sec'],replay_uid=1002)
 save(F.parent/'native-power-capture-summary.json',summary)
 return dict(records)

def build_job():
 registry=json.loads((PRIVATE/'functional-workload-evidence.json').read_text());facts={r['functional_case_id']:r for r in registry['cases']}
 plan_path=PRIVATE/'direct-power-plan.json';plan=json.loads(plan_path.read_text());suite=json.loads((HIDDEN/'cases.json').read_text())['cases'];cases={r['name']:r for r in suite}
 canonical,configuration=verified_gold_guard.frozen_configuration(PRIVATE)
 items=[]
 for pc in plan['cases']:
  case=cases[pc['functional_case_id']];original=HIDDEN/case['input']['file'];gold=HIDDEN/case['gold']['file'];fact=facts[case['name']]
  assert sha(original)==case['input']['sha256']==pc['stimulus_sha256']==fact['raw_stimulus_sha256']
  assert sha(gold)==case['gold']['sha256']==pc['oracle_gold_sha256']==fact['oracle_gold_sha256']
  assert canonical.canonical_full_input(original,configuration=configuration,input_format='pinput')==pc['canonical_stimulus_sha256']==fact['canonical_stimulus_sha256']
  items.append({'id':pc['id'],'case_record':ref(F/'cases'/case['name']/'power-case.json'),'input_provenance':{'interface':ref(HERE/'interface.json'),'transport_profile':ref(PRIVATE/'typed-transport-profile.json'),'cycle_runtime':ref(HERE/'typed_cycle/cycle_replay.py'),'gold':ref(gold)}})
 captured=capture_power(plan,suite)
 for item in items:item['case_record']=ref(captured[item['id']])
 cfg=PRIVATE/'direct-config.json'
 job={'format':'chip-direct-netlist-typed-cycle-production-ppa-job-v1','composer':ref(HELPER/'direct_scoring.py'),'scorer':ref(HELPER/'ppa_scoring.py'),'binding_validator':ref(HELPER/'functional_binding.py'),'power_core':ref(HELPER/'power_core.py'),'input_validator':ref(HERE/'typed_cycle/input_binding.py'),'intake':ref(F/'intake-result.json'),'functional_binding':ref(F/'functional-binding.json'),'full_functional_result':ref(F/'full-functional.json'),'functional_workload_evidence':ref(PRIVATE/'functional-workload-evidence.json'),'expected_functional_case_ids':registry['expected_case_ids'],'ad_config':ref(cfg),'ad_engine':ref(HERE/'netlist_engine/direct_ad.py'),'power_config':ref(cfg),'power_adapter':ref(HELPER/'direct_power.py'),'power_plan':ref(plan_path),'power_cases':items}
 path=F.parent/'typed-production-job.json';save(path,job);return path
def main():
 manager=bounded_runtime.RunManager();cycle_replay.install_run_manager(manager,ref(HELPER/'bounded_runtime.py'))
 try:
  job=build_job();official_direct.run(job,F.parent/'ppa',F.parent/'ppa-metrics.json')
  return 0
 finally:save(F.parent/'native-power-capture-lifecycle.json',manager.cancel_owned(wait=True))
if __name__=='__main__':raise SystemExit(main())

