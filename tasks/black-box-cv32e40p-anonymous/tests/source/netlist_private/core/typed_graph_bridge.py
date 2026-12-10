#!/usr/bin/env python3
"""Read-only native hardware graph / functional simulation lineage checks.

All manifests and receipts are emitted by the trusted frontend, never accepted
from a candidate package. No HDL synthesis or simulation is run here.
"""
import argparse
import ast
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import re

FORMAT='chip-ppa-typed-graph-binding-v1'
class BindingError(RuntimeError):pass

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb') as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()

def artifact(path,**metadata):
 p=Path(path).resolve()
 return dict(path=str(p),sha256=sha(p),bytes=p.stat().st_size,**metadata)

def checked(ref):
 if not isinstance(ref,dict) or not re.fullmatch('[0-9a-f]{64}',ref.get('sha256','')):raise BindingError('artifact requires a SHA256')
 p=Path(ref.get('path',''))
 if not p.is_absolute() or not p.is_file():raise BindingError('artifact missing or not absolute: '+str(p))
 if sha(p)!=ref['sha256']:raise BindingError('artifact SHA mismatch: '+str(p))
 if 'bytes' in ref and p.stat().st_size!=ref['bytes']:raise BindingError('artifact size mismatch')
 return p

def pointer(value,path):
 if path=='':return value
 if not isinstance(path,str) or not path.startswith('/'):raise BindingError('receipt field must use JSON pointer')
 try:
  for key in path[1:].split('/'):
   key=key.replace('~1','/').replace('~0','~')
   value=value[int(key)] if isinstance(value,list) else value[key]
 except (KeyError,IndexError,TypeError,ValueError) as exc:raise BindingError('receipt pointer missing: '+path) from exc
 return value

def json_checked(ref):return json.loads(checked(ref).read_text())

def check_native_graph(ref):
 p=checked(ref);kind=ref.get('format')
 if kind not in ('rtlil','json'):raise BindingError('PPA hardware graph must be native RTLIL or JSON')
 # This is a diagnostic guard, not a substitute for trusted frontend lineage.
 with p.open('rb') as f:
  for line in f:
   if (kind=='rtlil' and re.match(rb'\s*(?:cell|module) \\?synthesized_ram_cell(?:\s|$)',line)) or (kind=='json' and re.search(rb'"type"\s*:\s*"synthesized_ram_cell"',line)):
    raise BindingError('PPA graph contains the portable RAM simulation helper')
 return p

def check_execution(stage):
 record=json_checked(stage['execution']);script=checked(stage['script'])
 if record.get('exit_code')!=0 or record.get('timed_out',False) or record.get('script_unchanged') is not True:raise BindingError('export execution did not finish cleanly')
 if record.get('script_sha256')!=sha(script):raise BindingError('executed export script changed')
 return script.read_text()

def audit_native_export(binding):
 d=binding['derivation'];receipt=json_checked(d['receipt'])
 if receipt.get('format')!='chip-ppa-native-graph-export-v1':raise BindingError('wrong native export receipt format')
 if receipt.get('hardware_graph_sha256')!=binding['hardware_graph']['sha256'] or receipt.get('functional_sim_sha256')!=binding['functional_simulation']['sha256']:raise BindingError('native export graph/simulation hash mismatch')
 if receipt.get('simulation_model_reimported') is not False or receipt.get('candidate_reimported_after_graph') is not False:raise BindingError('native export must derive from the retained graph')
 script=check_execution(d)
 mode=receipt.get('mode')
 if mode=='read_native_graph_then_export':
  reader='read_rtlil' if binding['hardware_graph']['format']=='rtlil' else 'read_json'
  if not re.search(r'(?m)^\s*'+reader+r'\b',script) or re.search(r'(?m)^\s*read_(?:verilog|slang|vhdl)\b',script):raise BindingError('export stage did not read only native graph')
 elif mode=='same_design_snapshot':
  if receipt.get('no_mutating_pass_between_graph_and_sim_writes') is not True:raise BindingError('native outputs must come from one unchanged design snapshot')
  writer='write_rtlil' if binding['hardware_graph']['format']=='rtlil' else 'write_json'
  if not re.search(r'(?m)^\s*'+writer+r'\b',script):raise BindingError('native graph writer missing')
 else:raise BindingError('unknown native export mode')
 if not re.search(r'(?m)^\s*write_verilog\b',script):raise BindingError('functional Verilog writer missing')
 return {'strategy':d['strategy'],'receipt_sha256':d['receipt']['sha256'],'trusted_producer_receipt':True,'formal_equivalence_claim':False}

def audit_portable_ram(binding):
 d=binding['derivation'];r=json_checked(d['receipt']);a=d['artifacts'];graph=checked(binding['hardware_graph'])
 if binding['hardware_graph']['format']!='rtlil' or r.get('format')!='generic-ram-portable-v2':raise BindingError('portable RAM bridge requires original typed RTLIL')
 hashes={'original_ir_sha256':binding['hardware_graph']['sha256'],'input_json_sha256':a['graph_json']['sha256'],'retargeted_ir_sha256':a['retargeted_ir']['sha256']}
 for key,value in hashes.items():
  if r.get(key)!=value:raise BindingError('RAM receipt artifact mismatch: '+key)
 for ref in a.values():checked(ref)
 if r.get('only_ram_type_tokens_changed') is not True or r.get('reverse_retyping_restores_entire_original_ir') is not True or r.get('reversed_ir_sha256')!=hashes['original_ir_sha256']:raise BindingError('RAM retarget audit incomplete')
 edits={int(x['ir_line']):x for x in r['ram_type_changes']}
 if len(edits)!=len(r['ram_type_changes']):raise BindingError('duplicate RAM edit line')
 observed=0
 with graph.open('rb') as old,checked(a['retargeted_ir']).open('rb') as new:
  for ordinal,(left,right) in enumerate(itertools.zip_longest(old,new),1):
   if left is None or right is None:raise BindingError('retarget changed file line count')
   if ordinal not in edits:
    if left!=right:raise BindingError('non-RAM RTLIL bytes changed')
   else:
    edit=edits[ordinal]
    if hashlib.sha256(left).hexdigest()!=edit['original_header_sha256'] or hashlib.sha256(right).hexdigest()!=edit['retargeted_header_sha256']:raise BindingError('RAM header hash mismatch')
    if not left.startswith(b'  cell $mem_v2 ') or right!=left.replace(b'  cell $mem_v2 ',b'  cell \\synthesized_ram_cell ',1):raise BindingError('retarget changed something other than the RAM type token')
    observed+=1
 if observed!=len(edits):raise BindingError('RAM edits missing')
 audit=r['graph_metadata_audit']
 for key in ('passed','port_wire_attributes_and_init_unchanged','named_wire_alias_bijection_verified','all_cell_connections_parameters_attributes_unchanged','all_non_ram_cells_unchanged'):
  if audit.get(key) is not True:raise BindingError('prior full graph metadata audit failed: '+key)
 if audit.get('input_json_sha256')!=a['graph_json']['sha256'] or audit.get('observed_json_sha256')!=a['retargeted_json']['sha256']:raise BindingError('prior metadata audit hashes changed')
 script=check_execution(d)
 if re.search(r'(?m)^\s*read_(?:verilog|slang|vhdl)\b',script) or not re.search(r'(?m)^\s*read_rtlil\b',script):raise BindingError('RAM export read simulation model/candidate instead of retargeted native graph')
 serial=r['serialization'];serializer=Path(__file__).resolve().parent/'literal_chunks.py'
 if serial['literal_serializer_sha256']!=sha(serializer):raise BindingError('literal serializer version differs from the audited bridge')
 spec=importlib.util.spec_from_file_location('_trusted_literal_chunks',serializer);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 expression=checked(a['expression_simulation'])
 if serial['expression_source_sha256']!=sha(expression):raise BindingError('expression export changed')
 serialized,_=module.rewrite(expression.read_text(),max_digit_chars=serial['max_literal_digit_chars'],chunk_bits=serial['literal_chunk_bits'])
 if serial['ram_library_appended']:
  library=checked(d['simulation_library'])
  if sha(library)!=serial['ram_library_sha256']:raise BindingError('RAM simulation library changed')
  serialized+='\n'+library.read_text()+'\n'
 reconstructed=hashlib.sha256(serialized.encode()).hexdigest()
 if reconstructed!=binding['functional_simulation']['sha256'] or reconstructed!=serial['simulation_source_sha256']:raise BindingError('functional simulation is not exact graph export+lossless serialization+fixed library')
 return {'strategy':d['strategy'],'ram_type_tokens_verified':observed,'whole_other_IR_bytes_identical':True,'prior_full_metadata_audit_bound':True,'functional_sim_reconstructed_sha256':reconstructed,'formal_equivalence_claim':False}

def audit_compilation(binding):
 c=binding.get('functional_compilation')
 if c is None:return {'status':'not_attached'}
 r=json_checked(c['receipt']);fields=c['receipt_fields'];model=checked(c['model'])
 if 'role' in r and r['role']!=c.get('role','functional_case_replay'):raise BindingError('compiler role differs from its actual receipt')
 if pointer(r,fields['passed']) is not True or pointer(r,fields['exit_code'])!=0:raise BindingError('functional compiler did not pass')
 if pointer(r,fields['simulation_sha256'])!=binding['functional_simulation']['sha256'] or pointer(r,fields['model_sha256'])!=sha(model):raise BindingError('compiled model/simulation receipt mismatch')
 argv=pointer(r,fields['argv'])
 if not isinstance(argv,list):raise BindingError('actual compiler argv missing')
 if c.get('output_argv_path') is not None:
  if c['output_argv_path'] not in argv:raise BindingError('model output not in actual compiler argv')
 elif c.get('output_mode')!='compiler_default_with_receipt_path' or not isinstance(pointer(r,c['receipt_model_path']),str):raise BindingError('default compiler output lacks an actual receipt path')
 inputs=c['input_artifacts']
 if not inputs or not any(ref['sha256']==binding['functional_simulation']['sha256'] for ref in inputs):raise BindingError('actual compiler inputs omit functional simulation')
 for ref in inputs:
  checked(ref)
  if ref['argv_path'] not in argv:raise BindingError('compiler source artifact not in actual argv')
 return {'status':'bound','receipt_sha256':c['receipt']['sha256'],'model_sha256':sha(model),'role':c.get('role','functional_case_replay')}

def canonicalization_script(source_graph,source_format,output_ir,output_json):
 """Metadata/name normalization only, starting from native graph, never simulation HDL."""
 if source_format not in ('rtlil','json'):raise BindingError('canonicalizer needs native RTLIL/JSON')
 for path in (source_graph,output_ir,output_json):
  if any(c in str(path) for c in ('\n','\r','\x00')):raise BindingError('unsafe canonicalization path')
 q=lambda value:json.dumps(str(value))
 reader='read_rtlil' if source_format=='rtlil' else 'read_json'
 return '\n'.join([reader+' '+q(source_graph),'select *','delete t:$scopeinfo','setattr -unset src','setattr -mod -unset src','setattr -unset hdlname','setattr -mod -unset hdlname','rename -enumerate -pattern __chip_graph_%','check -assert','write_rtlil '+q(output_ir),'write_json '+q(output_json),''])


def audit_canonicalization(binding):
 ref=binding.get('canonicalization')
 if ref is None:return binding,None
 receipt=json_checked(ref)
 if receipt.get('format')!='chip-ppa-native-graph-canonicalization-v1':raise BindingError('unknown graph canonicalization policy')
 source=receipt['source_graph'];check_native_graph(source)
 for key in ('output_ir','output_json'):checked(receipt[key])
 if receipt.get('removed_attributes')!=['src','hdlname'] or receipt.get('private_name_pattern')!='__chip_graph_%':raise BindingError('unreviewed canonicalization policy')
 outer=binding['hardware_graph'];expected=receipt['output_ir'] if outer['format']=='rtlil' else receipt['output_json']
 if expected['sha256']!=outer['sha256']:raise BindingError('PPA input is not the canonicalizer output')
 script=check_execution(receipt)
 logical=receipt['script_paths']
 if script!=canonicalization_script(logical['source_graph'],source['format'],logical['output_ir'],logical['output_json']):raise BindingError('canonicalization executed a transform outside the metadata-only whitelist')
 original=dict(binding);original['hardware_graph']=source
 return original,{'hardware_graph_source_sha256':source['sha256'],'hardware_graph_canonicalization_sha256':ref['sha256'],'canonicalization_semantics':'only src/hdlname, built-in scope metadata and private names; all hardware attributes/params preserved by trusted native passes','byte_parity_claim':False}


def record_canonicalization(output,*,source_graph,source_format,output_ir,output_json,script,execution,script_paths=None):
 source=artifact(source_graph,format=source_format);ir=artifact(output_ir,format='rtlil');js=artifact(output_json,format='json')
 logical=script_paths or {'source_graph':str(source_graph),'output_ir':str(output_ir),'output_json':str(output_json)}
 receipt={'format':'chip-ppa-native-graph-canonicalization-v1','source_graph':source,'output_ir':ir,'output_json':js,'script':artifact(script),'execution':artifact(execution),'script_paths':logical,'removed_attributes':['src','hdlname'],'private_name_pattern':'__chip_graph_%','preserved':'init, all memory/clock/blackbox/keep attributes, cell parameters, widths and connectivity; no optimizer/memory lowering/HDL frontend'}
 target=Path(output)
 if target.exists():raise BindingError('canonicalization receipt output exists')
 target.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
 return artifact(target)

def validate_binding(path,*,require_compile=False):
 path=Path(path);binding=json.loads(path.read_text())
 if binding.get('format')!=FORMAT:raise BindingError('wrong typed graph binding format')
 check_native_graph(binding['hardware_graph']);checked(binding['functional_simulation']);frontend=json_checked(binding['frontend_receipt'])
 frontend_pass=pointer(frontend,binding.get('frontend_pass_pointer','/passed'))
 if frontend_pass is not True:raise BindingError('trusted hardware frontend receipt did not pass')
 if binding.get('top')!='dut':raise BindingError('only trusted dut top is supported')
 original,canonical=audit_canonicalization(binding)
 kind=binding['derivation']['strategy']
 if kind=='portable_ram_v2':derivation=audit_portable_ram(original)
 elif kind=='native_yosys_export':derivation=audit_native_export(original)
 else:raise BindingError('unsupported graph/export lineage strategy')
 compilation=audit_compilation(binding)
 if require_compile and compilation['status']!='bound':raise BindingError('actual functional compile receipt required')
 metadata={'hardware_graph_sha256':binding['hardware_graph']['sha256'],'hardware_graph_format':binding['hardware_graph']['format'],'functional_sim_sha256':binding['functional_simulation']['sha256'],'hardware_sim_binding_sha256':sha(path),'configuration_id':binding.get('configuration_id','default'),'derivation_audit':derivation,'compilation_audit':compilation}
 if canonical:metadata.update(canonical)
 metadata['typed_graph_bridge_sha256']=sha(Path(__file__))
 metadata['binding_policy_context_id']=hashlib.sha256(json.dumps({'format':FORMAT,'bridge_sha256':sha(Path(__file__)),'literal_serializer_sha256':sha(Path(__file__).with_name('literal_chunks.py'))},sort_keys=True,separators=(',',':')).encode()).hexdigest()
 if compilation['status']=='bound':metadata.update(functional_compile_receipt_sha256=compilation['receipt_sha256'],functional_model_sha256=compilation['model_sha256'])
 return metadata

def write_binding(path,document):
 """Trusted producer only. Record existing artifacts; never read candidate HDL again."""
 target=Path(path)
 if target.exists():raise BindingError('binding output must not exist')
 target.parent.mkdir(parents=True,exist_ok=True)
 target.write_text(json.dumps(dict(document,format=FORMAT),indent=2,sort_keys=True)+'\n')
 try:result=validate_binding(target)
 except Exception:
  target.unlink();raise
 target.chmod(0o444)
 return result

def _canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def constraints_fingerprint(constraints):return hashlib.sha256(_canonical(constraints)).hexdigest()

def _check_ad_context(ad,config,engine_ref):
 checked(engine_ref)
 normalized=json.loads(json.dumps(config))
 tool_hashes={key:config[key]['sha256'] for key in ('yosys','abc','sta','liberty')}
 tool_hashes.update({'dependency_'+str(i):item['sha256'] for i,item in enumerate(config.get('pinned_files',[]))})
 for key in ('yosys','abc','sta','liberty'):normalized[key]={'sha256':config[key]['sha256']}
 normalized['pinned_files']=[{'sha256':item['sha256']} for item in config.get('pinned_files',[])]
 # Read a literal serialization-method constant from the already SHA-checked
 # trusted runner. Never import/execute runner code while validating metadata.
 tree=ast.parse(checked(engine_ref).read_text())
 values=[]
 for node in tree.body:
  if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='METHOD' for t in node.targets):
   if not isinstance(node.value,ast.Constant) or not isinstance(node.value.value,str):raise BindingError('runner METHOD must be a literal approved serialization namespace')
   values.append(node.value.value)
 if len(values)!=1 or values[0] not in {'fixed-liberty-yosys-abc-opensta-domain-v2','fixed-liberty-yosys-abc-opensta-reset-state-domain-v4'}:raise BindingError('unapproved or ambiguous A/D context serialization method')
 checked(engine_ref)
 method=values[0]+('-operating-profiles-v1' if 'operating_profiles' in config else '')
 expected=hashlib.sha256(_canonical({'method':method,'runner_sha256':engine_ref['sha256'],'config':normalized,'tool_hashes':tool_hashes})).hexdigest()
 if expected!=ad['context_id']:raise BindingError('A/D context does not match its actual config and fixed engine bytes')


def ad_owner(ad_path,ad_config_path,ad_engine_path,binding_path):
 """Validate untouched raw A/D + actual config/engine and return reusable owner metadata."""
 metadata=validate_binding(binding_path,require_compile=True);ad_path=Path(ad_path);ad=json.loads(ad_path.read_text());engine_ref=artifact(ad_engine_path)
 if ad.get('status')!='measured' or ad.get('design_sha256')!=metadata['hardware_graph_sha256']:raise BindingError('A/D did not measure the bound native hardware graph')
 if ad.get('measurement_id')!=hashlib.sha256(_canonical({k:v for k,v in ad.items() if k!='measurement_id'})).hexdigest():raise BindingError('raw A/D measurement ID does not bind its exact fields')
 if not re.fullmatch('[0-9a-f]{64}',ad.get('mapped_netlist_sha256','')):raise BindingError('own mapped netlist SHA missing')
 config=json.loads(Path(ad_config_path).read_text());_check_ad_context(ad,config,engine_ref);checked(config['liberty'])
 if config.get('input_format','verilog')!=metadata['hardware_graph_format']:raise BindingError('A/D reader format differs from native graph')
 expected_constraints=({'operating_profiles':[{'profile_id':row['profile_id'],'constraints':row['constraints']} for row in config['operating_profiles']]} if 'operating_profiles' in config else config['constraints'])
 if expected_constraints!=ad['constraints']:raise BindingError('raw A/D constraints do not match measured config/profile set')
 return dict(metadata,format='chip-ppa-ad-owner-v1',design_sha256=ad['design_sha256'],mapped_netlist_sha256=ad['mapped_netlist_sha256'],mapped_json_sha256=ad.get('artifacts',{}).get('mapped.json') or ad.get('coverage',{}).get('mapped_json_sha256'),ad_metric_sha256=sha(ad_path),ad_measurement_id=ad['measurement_id'],ad_context_id=ad['context_id'],ad_config_sha256=sha(ad_config_path),ad_engine_sha256=engine_ref['sha256'],ad_library_sha256=config['liberty']['sha256'],ad_constraints_sha256=constraints_fingerprint(ad['constraints']))


def annotate_ad_metric(ad_path,binding_path,output,*,ad_config_path,ad_engine_ref):
 """Preserve original A/D report; create a distinct record with dual artifact lineage."""
 checked(ad_engine_ref);owner=ad_owner(ad_path,ad_config_path,ad_engine_ref['path'],binding_path)
 result=dict(json.loads(Path(ad_path).read_text()),**{k:v for k,v in owner.items() if k!='format'})
 result['measurement_id']=hashlib.sha256(_canonical({k:v for k,v in result.items() if k!='measurement_id'})).hexdigest()
 target=Path(output)
 if target.resolve()==Path(ad_path).resolve() or target.exists():raise BindingError('annotated output must be new; frozen A/D report stays unchanged')
 target.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n')
 return result

def record_functional_compilation(output,*,argv,input_artifacts,model_path,simulation_sha256,exit_code,role='functional_case_replay',output_argv_path=None):
 """After the existing compiler returns, record actual argv and pre-hashed inputs.

 Capture input_artifacts with artifact() before compilation; this rejects any
 changed input afterwards. No lowering, compilation or simulation is run here.
 """
 if role not in ('functional_case_replay','legality_only'):raise BindingError('unknown compiler role')
 for ref in input_artifacts:
  checked(ref)
  if ref.get('argv_path') not in argv:raise BindingError('compiled input absent from actual compiler argv')
 if not any(ref['sha256']==simulation_sha256 for ref in input_artifacts):raise BindingError('compiled inputs do not bind functional simulation')
 model=artifact(model_path)
 receipt={'format':'chip-ppa-functional-compile-receipt-v1','argv':list(argv),'passed':exit_code==0,'exit_code':exit_code,'simulation_sha256':simulation_sha256,'input_artifacts':input_artifacts,'model':model,'role':role}
 target=Path(output)
 if target.exists():raise BindingError('compile receipt output exists')
 target.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
 descriptor={'role':role,'receipt':artifact(target),'model':model,'receipt_fields':{'passed':'/passed','exit_code':'/exit_code','simulation_sha256':'/simulation_sha256','model_sha256':'/model/sha256','argv':'/argv'},'input_artifacts':input_artifacts}
 if output_argv_path is not None:descriptor['output_argv_path']=output_argv_path
 else:descriptor.update(output_mode='compiler_default_with_receipt_path',receipt_model_path='/model/path')
 return descriptor

def native_snapshot_binding(directory,*,hardware_graph,graph_format,functional_simulation,frontend_receipt,export_script,export_execution,mode='same_design_snapshot',compilation=None,configuration_id='default',frontend_pass_pointer='/passed'):
 """Common producer hook after a successful trusted export; never runs a tool.

 The caller supplies actual stage script/execution receipts from its one
 frontend pipeline. It must retain both outputs before temporary cleanup.
 """
 directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
 graph=artifact(hardware_graph,format=graph_format);simulation=artifact(functional_simulation,format='verilog')
 receipt={'format':'chip-ppa-native-graph-export-v1','hardware_graph_sha256':graph['sha256'],'functional_sim_sha256':simulation['sha256'],'mode':mode,'simulation_model_reimported':False,'candidate_reimported_after_graph':False,'no_mutating_pass_between_graph_and_sim_writes':mode=='same_design_snapshot'}
 receipt_path=directory/'native-export-receipt.json'
 if receipt_path.exists():raise BindingError('native export receipt output exists')
 receipt_path.write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n')
 document={'format':FORMAT,'top':'dut','configuration_id':configuration_id,'hardware_graph':graph,'functional_simulation':simulation,'frontend_receipt':artifact(frontend_receipt),'frontend_pass_pointer':frontend_pass_pointer,'derivation':{'strategy':'native_yosys_export','receipt':artifact(receipt_path),'script':artifact(export_script),'execution':artifact(export_execution)}}
 if compilation is not None:document['functional_compilation']=compilation
 binding=directory/'hardware-sim-binding.json';metadata=write_binding(binding,document)
 return binding,metadata

def functional_binding_fields(path):
 metadata=validate_binding(path,require_compile=True)
 if metadata['compilation_audit']['role']!='functional_case_replay':raise BindingError('legality compilation cannot authorize functional/PPA scoring')
 return {'ppa_design_sha256':metadata['hardware_graph_sha256'],'ppa_hardware_graph_sha256':metadata['hardware_graph_sha256'],'ppa_hardware_graph_format':metadata['hardware_graph_format'],'ppa_input_format':metadata['hardware_graph_format'],'ppa_functional_sim_sha256':metadata['functional_sim_sha256'],'ppa_hardware_sim_binding_sha256':metadata['hardware_sim_binding_sha256'],'ppa_functional_compile_receipt_sha256':metadata['functional_compile_receipt_sha256'],'ppa_functional_model_sha256':metadata['functional_model_sha256']}

if __name__=='__main__':
 parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--binding',required=True,type=Path);parser.add_argument('--require-compile',action='store_true');parser.add_argument('--report',required=True,type=Path);args=parser.parse_args()
 try:result={'format':'chip-ppa-typed-graph-audit-v1','status':'bound','metadata':validate_binding(args.binding,require_compile=args.require_compile)};code=0
 except Exception as exc:result={'format':'chip-ppa-typed-graph-audit-v1','status':'failed','error':str(exc)};code=2
 args.report.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');raise SystemExit(code)
