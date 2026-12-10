"""Mechanical metadata from immutable original comparator/execution receipts."""
import hashlib,json
from pathlib import Path

def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(p):return {'path':str(Path(p).resolve()),'sha256':sha(p)}
def save(p,d):Path(p).write_text(json.dumps(d,indent=2,sort_keys=True,allow_nan=False)+'\n')
def write_job(cfg,work,fullpath,intake,binding,full):
 registry=json.loads(Path(cfg['functional_registry']['path']).read_text());records={r['functional_case_id']:r for r in registry['cases']};index=json.loads(Path(cfg['case_index']['path']).read_text());gold={r['name']:Path(cfg['case_index']['path']).parent/r['expected'] for r in index['cases']};plan=json.loads(Path(cfg['power_plan']['path']).read_text());items=[]
 for planned in plan['cases']:
  fid=planned['functional_case_id'];actual=full['case_results'][fid];r=records[fid];execution=json.loads(Path(actual['execution']['path']).read_text());alignment=work/(planned['id']+'-derived-alignment.json')
  if actual['verdict']['defined_reference_bits']!=r['oracle_defined_bits']:raise ValueError('original full comparator and independent registry differ')
  save(alignment,{'format':'chip-direct-netlist-original-comparator-alignment-v1','derived_from':ref(work/'cases'/fid/'alignment.json'),'source_full_functional_result':ref(fullpath),'no_new_execution_or_comparison':True,'functional_case_id':fid,'observed':execution['output'],'case_result':actual,'original_function_executed_unmodified':True,'cycle_exact':True,'native_full_case_completed':True,'reference_sha256':sha(gold[fid]),'comparator_sha256':registry['oracle_comparator_sha256'],'samples':actual['samples'],'oracle_defined_bits':r['oracle_defined_bits'],'defined_bits_compared':r['oracle_defined_bits']})
  provenance={key:actual[key] for key in ['interface','transport_profile','cycle_runtime']};provenance['gold']=ref(gold[fid]);case=work/(planned['id']+'-power-case.json')
  save(case,{'format':'chip-direct-netlist-power-case-v1','power_case_id':planned['id'],'functional_case_id':fid,'execution':actual['execution'],'alignment':ref(alignment),'original_stimulus':actual['original_stimulus'],'scope':execution['vcd']['scope'],'window_exact':planned['window'],'replay_driver_sha256':cfg['cycle_runtime']['sha256'],'testcase_manifest_sha256':cfg['power_plan']['sha256'],'input_provenance':provenance})
  items.append({'id':planned['id'],'case_record':ref(case),'input_provenance':provenance})
 job=dict(cfg['production_job']);job.update(format='chip-direct-netlist-typed-cycle-production-ppa-job-v1',intake=ref(intake),functional_binding=ref(binding),full_functional_result=ref(fullpath),functional_workload_evidence=cfg['functional_registry'],expected_functional_case_ids=cfg['expected_case_ids'],power_plan=cfg['power_plan'],power_cases=items)
 save(Path(cfg['production_job_path']),job)
