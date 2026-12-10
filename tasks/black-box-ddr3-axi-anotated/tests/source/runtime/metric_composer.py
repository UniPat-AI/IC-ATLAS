"""Read-only composition of actual fixed-graph F, AD and own-VCD receipts."""
from pathlib import Path
import hashlib,json
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def canon(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def read(ref):
 p=Path(ref['path']);assert sha(p)==ref['sha256'];return json.loads(p.read_text())
POWER_STATE_KEYS=('format','rule','fill','seed','scoring_rule_view','functional_view_sha256','power_view_sha256',
 'official_model_sha256','power_cells_sha256','private_catalog_sha256','helper_sha256',
 'determinized_state_instances','udp_initial_values','determinized_via_INIT_Q','notifier_assignments','external_storage_determinized_bits')
def power_initial_state(m,intake,power_rule,cells,stimulus_rule,stimulus_roles,stimulus,fcomp,driver_sha256):
 """Independently rederive P view/UDP clone bytes and all actual compile inputs."""
 functional=Path(intake['artifacts']['functional.v']['path'])
 assert sha(functional)==intake['artifacts']['functional.v']['sha256']==intake['functional_netlist_sha256']
 view,clone,expected=power_rule.derive(functional,cells,fill='0')
 assert expected['rule']=='chip-power-only-official-udp-initial-state-estimate-v1'==power_rule.RULE
 assert expected['scoring_rule_view']is True and expected['determinized_via_INIT_Q']==0 and expected['notifier_assignments']==0
 assert expected['external_storage_determinized_bits']==0 and expected['official_model_sha256']==sha(cells)
 import gzip,tempfile
 with tempfile.TemporaryDirectory() as tmp:
  raw=Path(tmp)/'prepared.txt'
  with gzip.open(stimulus['file'],'rb') as a,raw.open('xb') as b:
   while chunk:=a.read(1<<20):b.write(chunk)
  assert sha(raw)==stimulus['raw_stimulus_sha256']
  derived=stimulus_rule.derive(raw,stimulus_roles,Path(tmp)/'power.txt',fill='0')
 assert derived['rule']=='chip-power-only-declared-storage-X-estimate-v1'==stimulus_rule.RULE
 assert derived['fill']=='0'and derived['scoring_rule_view']is True and derived['known_input_bits_unchanged']is True
 assert read(m['power_stimulus'])==derived and m['stimulus_sha256']==derived['power_stimulus_sha256']
 summary={k:expected[k]for k in POWER_STATE_KEYS};state=m['power_initial_state']
 assert state==dict(summary,external_storage_estimated_bits=derived['estimated_bits'])and read(m['power_initial_state_receipt'])==expected
 assert m['functional_view']==intake['artifacts']['functional.v']
 assert m['power_view']['sha256']==hashlib.sha256(view).hexdigest()==expected['power_view_sha256']
 assert Path(m['power_view_file']['path']).read_bytes()==view and sha(m['power_view_file']['path'])==expected['power_view_sha256']
 assert Path(m['power_clone_cells']['path']).read_bytes()==clone and sha(m['power_clone_cells']['path'])==expected['power_cells_sha256']
 power_rule.verify(functional,cells,m['power_view_file']['path'],m['power_clone_cells']['path'],m['power_initial_state_receipt']['path'],fill='0')
 assert m['power_rule_module']['sha256']==sha(power_rule.__file__)and m['power_private_catalog']['sha256']==expected['private_catalog_sha256']
 compiled=read(m['own_wave_compilation']);inputs=compiled['inputs'];first=inputs[0]
 assert first['sha256_before']==first['sha256_after']==expected['power_view_sha256']and compiled['inputs_unchanged']is True
 assert inputs[1]['sha256_before']==inputs[1]['sha256_after']==expected['official_model_sha256']
 assert inputs[-1]['sha256_before']==inputs[-1]['sha256_after']==expected['power_cells_sha256']and compiled['power_clone_cells']==m['power_clone_cells']
 # Exactly one controlled P clone source beyond the existing passive observer.
 # Recheck the actual F compile and every source, tool, flag, and root.
 import importlib.util
 spec=importlib.util.spec_from_file_location('independent_official_observer',Path(power_rule.__file__).parent/'observer.py')
 observer=importlib.util.module_from_spec(spec);spec.loader.exec_module(observer)
 fi=fcomp['inputs'];assert len(fi)==3 and len(inputs)==5
 assert [x['sha256_before'] for x in fi]==[expected['functional_view_sha256'],expected['official_model_sha256'],driver_sha256]
 assert all(x['sha256_before']==x['sha256_after']==sha(x['path']) for x in fi+inputs)
 assert inputs[2]['sha256_before']==driver_sha256 and inputs[2]['path']==fi[2]['path']
 assert inputs[1]['path']==fi[1]['path'] and inputs[3]['sha256_before']==observer.source_sha256('tb/u',1000)
 assert compiled['tools']==fcomp['tools'] and compiled['runtime_dependencies']==fcomp['runtime_dependencies']==[]
 assert all(sha(x['path'])==x['sha256'] for x in compiled['tools'])
 assert compiled['compiler_uid']==fcomp['compiler_uid'] and fcomp['power_clone_cells'] is None
 prefix=[fcomp['argv'][0],'-g2012','-gno-strict-declaration','-gno-specify','-DTETRAMAX','-s','tb']
 assert fcomp['argv']==prefix+['-o',fcomp['model']['path']]+[x['path'] for x in fi]
 assert compiled['argv']==prefix+['-s','chip_own_wave_observer','-o',compiled['model']['path']]+[x['path'] for x in inputs]
 profile=compiled['functional_profile'];assert profile==fcomp['functional_profile']
 assert profile['original_model_sha256']==expected['official_model_sha256']and profile['public_profile_sha256']==sha(Path(power_rule.__file__).parent/'simulation.json')and profile['defines']==['TETRAMAX']and profile['undefined']==['NTC','RECREM']and profile['specify_enabled']is False and profile['sdf_annotation']is False
 assert compiled['model']['sha256']==m['power_simulation_model_sha256']
 return state
def compose(raw,*,plan,registry,score,ad_config,ad_engine,driver_sha256,power_rule,cells,stimulus_rule,stimulus_roles,hidden):
 binding=raw['functional_binding']['functional_binding'];score.validate_functional_binding(binding)
 bound=read({'path':raw['functional_binding']['binding_path'],'sha256':raw['functional_binding']['binding_sha256']});fcomp=read(bound['compiler_receipt'])
 assert bound['compiled_model']['sha256']==binding['functional_model_sha256']==fcomp['model']['sha256']
 intake=read(raw['intake']);ad=read(raw['area_delay'])
 assert intake['status']=='accepted' and intake['mapping_executed'] is False and ad['mapping_executed'] is False
 assert ad['hardware_graph_sha256']==binding['hardware_graph_sha256']==intake['hardware_graph_sha256']
 assert ad['mapped_netlist_sha256']==intake['physical_netlist_sha256'] and ad['mapped_json_sha256']==intake['hardware_graph_sha256']
 assert ad['context_id']==raw['ad_context_id'] and raw['power_context_id']==plan['power_context_id']
 assert ad['library_sha256']==plan['library_sha256']
 assert canon(ad['constraints'])==plan['constraints_sha256'], 'canonical actual AD constraint object changed'
 owner=dict(binding,mapped_netlist_sha256=ad['mapped_netlist_sha256'],mapped_json_sha256=ad['mapped_json_sha256'],ad_metric_sha256=raw['area_delay']['sha256'],ad_context_id=ad['context_id'],ad_library_sha256=ad['library_sha256'],ad_constraints_sha256=canon(ad['constraints']),ad_config_sha256=ad_config['sha256'],ad_engine_sha256=ad_engine['sha256'],ad_measurement_id=ad['measurement_id'])
 rows=[];facts={x['functional_case_id']:x for x in registry['cases']};planned={x['id']:x for x in plan['cases']}
 assert len(raw['power_cases'])==len(planned)
 for p in raw['power_cases']:
  native=read(p['result']);m=read(p['manifest']);comparison=p['source_qualification'];current=p['current_gate_validation'];target=planned[p['case']];fact=facts[target['functional_case_id']]
  stim=next(c for c in json.loads((Path(hidden)/'cases.json').read_text())['cases'] if c['name']==target['functional_case_id'])
  prep=target['preparation']
  assert prep==m['preparation']==p['preparation']
  assert stim['raw_stimulus_sha256']==prep['parent_raw_stimulus_sha256'] and target['stimulus_sha256']==prep['raw_stimulus_sha256'] and target['power_stimulus_sha256']==m['stimulus_sha256']
  assert sha(prep['stimulus']['path'])==prep['stimulus']['sha256'] and sha(prep['expected']['path'])==prep['expected']['sha256']
  state=power_initial_state(m,intake,power_rule,cells,stimulus_rule,stimulus_roles,dict(prep,file=Path(prep['stimulus']['path'])),fcomp,driver_sha256)
  assert p['power_initial_state']==state and p['power_simulation_model_sha256']==m['power_simulation_model_sha256']
  assert {k:v for k,v in state.items() if not k.startswith('external_storage')}=={k:v for k,v in raw['power_initial_state_netlist'].items() if not k.startswith('external_storage')}
  assert native['status']=='ok' and native['activity_consumption']['qualified'] and native['activity_consumption']['default_activity_used'] is False
  assert native['bindings']['netlist']==m['netlist_sha256']==owner['mapped_netlist_sha256'] and native['bindings']['vcd']==m['vcd_sha256']
  assert comparison['passed'] and comparison['samples']==prep['samples'] and comparison['defined_bits_compared']==prep['defined_bits']
  assert current['passed'] and current['samples']==prep['samples'] and current['defined_bits']==prep['defined_bits'] and current['target_sha256']==p['current_gate_target_sha256']==prep['oracle_gold_sha256']
  parent=p['parent_validation'];assert parent==m['parent_full_cycle_comparison'] and parent['passed'] and parent['cycles']==fact['samples'] and parent['defined_bits_compared']==fact['oracle_defined_bits']
  duration=(target['window']['end_tick']-target['window']['start_tick'])*target['window']['time_unit_s']
  assert abs(duration-p['duration_s'])<=duration*1e-12
  receipt={'format':'chip-ppa-power-oracle-validation-v1','kind':'oracle_reference_defined','full_case_completed':True,'passed':True,'cycle_exact':True,'functional_case_id':fact['functional_case_id'],'canonical_stimulus_sha256':fact['canonical_stimulus_sha256'],'reference_sha256':fact['oracle_gold_sha256'],'samples':fact['samples'],'oracle_defined_bits':fact['oracle_defined_bits'],'canonical_stimulus_policy_sha256':registry['canonical_stimulus_policy_sha256'],'comparator_sha256':registry['oracle_comparator_sha256'],'output_trace_sha256':p['actual_output_sha256'],'driver_request_sha256':m['stimulus_sha256'],'replay_sha256':driver_sha256,'vcd_sha256':m['vcd_sha256'],'mapped_netlist_sha256':owner['mapped_netlist_sha256'],'output_sample_offset':prep['prefix_samples'],'role':'Complete original parent suffix; separately bound full prepared-run qualification includes all defined warmup bits.'}
  prepared_validation={'format':'chip-real-pin-prepared-power-output-validation-v1','passed':True,'full_case_completed':True,'cycle_exact':True,'samples':prep['samples'],'oracle_defined_bits':prep['defined_bits'],'stimulus_sha256':prep['raw_stimulus_sha256'],'executed_power_stimulus_sha256':m['stimulus_sha256'],'reference_sha256':prep['oracle_gold_sha256'],'prefix_samples':prep['prefix_samples'],'output_trace_sha256':p['actual_output_sha256'],'vcd_sha256':m['vcd_sha256'],'mapped_netlist_sha256':owner['mapped_netlist_sha256']}
  rows.append({'id':target['id'],'stimulus_sha256':target['stimulus_sha256'],'window_sha256':score.window_identity(target['window'])[0],'mapped_netlist_sha256':owner['mapped_netlist_sha256'],'ad_metric_sha256':owner['ad_metric_sha256'],'vcd_sha256':m['vcd_sha256'],'measurement_id':canon({'native_power_result':p['result'],'native_manifest':p['manifest']}),'duration_s':duration,'energy_j':native['power']['total_w']*duration,'oracle_output_validation':receipt,'prepared_output_validation':prepared_validation,'current_verified_netlist_output_validation':current,'actual_power_result':p['result'],'actual_power_manifest':p['manifest']})
 evidence=dict(owner,format='chip-ppa-power-evidence-v1',default_activity_used=False,cases=rows)
 summary=score.reduce_power_evidence(plan,evidence,owner)
 result=dict(owner,format='chip-ppa-metrics-v2',status='measured',stage='post_synthesis',area=ad['area'],delay=ad['delay'],power=summary['power_w'],area_unit='um^2',delay_unit='ns',power_unit='W',context_id=ad['context_id'],power_status='measured',power_quality='actual_mapped_gate_vcd',power_context_id=plan['power_context_id'],library_sha256=plan['library_sha256'],constraints_sha256=plan['constraints_sha256'],workload_sha256=score.canonical_sha256(plan),power_evidence=evidence,power_measurement_ids=summary['measurement_ids'],power_energy_j=summary['energy_j'],power_duration_s=summary['duration_s'],configuration_id='default',mapping_executed=False,actual_raw_same_graph_metric=raw,knownness_policy='Complete current gate gold; source-defined subset additionally checked for legacy typed metadata.')
 result['measurement_id']=canon(result)
 score.validate_metrics(result,binding,plan,functional_workload_evidence=registry,expected_functional_case_ids=registry['expected_case_ids'])
 return result
