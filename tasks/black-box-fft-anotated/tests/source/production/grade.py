"""F-first fixed-cell netlist verifier. Structural intake never synthesizes/maps."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor,as_completed
import argparse,hashlib,json,os,signal,sys,time
from types import SimpleNamespace
sys.path[:0]=['/runtime','/runtime/icarus-target-profile','/p3','/canonical','/case-support']
import safe_snapshot,netlist_intake,functional_binding,icarus_target_profile
import bounded_runtime,canonical_input,comparator,cycle_replay,official_native
from log_guard import LogGuard
CONFIG=Path('/runtime/config.json');REGISTRY=Path('/canonical/functional-workload-evidence.json')
CID='n1024_b0_d16_c18_h64';PRIVATE=Path('/private')
def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb')as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()
def ref(path):return {'path':str(Path(path).resolve(strict=True)),'sha256':sha(path)}
def save(path,value):
 with Path(path).open('x')as f:f.write(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')
def check_execution(receipt,label):
 if receipt['timed_out']or receipt['cleanup_errors']or not receipt['owned_process_tree_reaped']:raise RuntimeError(label+' incomplete/timeout/cleanup failure')
 if receipt['exit_code']:raise RuntimeError(label+' trusted tool failed; retain original receipt')
def compile_netlist(accepted,work,manager):
 modeldir=work/'model';modeldir.mkdir(mode=0o755);os.chown(modeldir,1002,1002)
 functional=Path(accepted['artifacts']['functional.v']['path']);functional.parent.chmod(0o755)
 for p in functional.parent.iterdir():
  if p.is_file():p.chmod(0o444)
 model=Path('/runtime/cells.v');tb=Path('/runtime/replay.sv');exe=modeldir/'functional.vvp'
 argv=icarus_target_profile.compile_argv('/opt/cad/bin/iverilog',['-g2012','-DTETRAMAX','-gno-specify','-s','tb','-o',str(exe),str(functional),str(model),str(tb)])
 profile=icarus_target_profile.context_fields('/opt/cad/bin/iverilog');inputs=[{'path':str(p),'argv_path':str(p),'sha256_before':sha(p)}for p in [functional,model,tb]]
 actual=manager.run_process(argv,modeldir,600,uid=1002,stem='functional-compile',log_dir=work);check_execution(actual,'fixed-library compile')
 for r in inputs:r['sha256_after']=sha(r['path'])
 deps=[Path('/opt/cad')/p for p in profile['qualified_runtime_relative_files']]+[Path('/runtime/icarus-target-profile')/p for p in ['icarus_target_profile.py','profile.json','vvp.conf']]
 actual.update(format='chip-direct-netlist-functional-compile-v1',inputs=inputs,inputs_unchanged=all(r['sha256_before']==r['sha256_after']for r in inputs),tools=[ref('/opt/cad/bin/iverilog'),ref('/opt/cad/bin/vvp')],runtime_dependencies=[ref(p)for p in deps],compiler_profile=profile,model={**ref(exe),'argv_path':str(exe)})
 if not actual['inputs_unchanged']:raise RuntimeError('trusted compile input changed')
 save(work/'compilation.json',actual);functional_binding.bind(work/'intake-result.json',work/'compilation.json',work/'functional-binding.json');return exe

def one_case(case,model,work,manager,uid,configuration,registered):
 folder=work/'cases'/case['id'];folder.mkdir(mode=0o755);os.chown(folder,uid,uid)
 source=PRIVATE/case['stimulus'];gold=PRIVATE/case['expected']
 if sha(source)!=case['stimulus_sha256']or sha(gold)!=case['expected_sha256']:raise RuntimeError('private input/gold damaged')
 text=source.read_text('ascii');config,rows=cycle_replay.parse_stimulus(text)
 if len(rows)!=case['rows']:raise RuntimeError('private case length mismatch')
 material=folder/'input.rows';material.write_text('\n'.join(rows)+'\n');material.chmod(0o444)
 canonical=canonical_input.canonical_full_input(source,configuration=configuration,configuration_id=CID,input_format='pinput')
 transport=canonical_input.canonical_full_input(material,configuration=configuration,configuration_id=CID,input_format='raw_rows')
 if canonical!=transport or canonical!=registered['canonical_stimulus_sha256']:raise RuntimeError('input canonical/source transport mismatch')
 output=folder/'observed.txt';before={str(p):sha(p)for p in [material,model]}
 argv=['/opt/cad/bin/vvp',str(model),'+STIM='+str(material),'+OUT='+str(output)]
 for literal in [str(material),str(output)]:
  if len(literal.encode('ascii'))>511:raise RuntimeError('literal plusarg exceeds original packed path buffer')
 actual=manager.run_process(argv,folder,4500,uid=uid,stem='case-replay',log_dir=folder);check_execution(actual,'whole functional case')
 if any(sha(p)!=digest for p,digest in before.items()):raise RuntimeError('actual case inputs changed')
 observed=output.read_bytes()if output.exists()else b'';expected=gold.read_bytes();difference=comparator.compare_rows(observed,expected)
 known=expected.count(b'0')+expected.count(b'1')
 if known!=registered['oracle_defined_bits']:raise RuntimeError('independent oracle defined-bit denominator mismatch')
 result={'name':case['id'],'evaluated':True,'passed':difference is None,'detail':difference or 'matches every reference-defined bit at both original sample phases','samples':len(rows),'oracle_defined_bits':known,'defined_bits_compared':known,'cycle_exact':difference is None,'full_case_completed':observed.count(b'\n')==len(rows),'expected_trace_sha256':sha(gold),'current_reference':ref(gold),'defined_bits':known,'observed_trace_sha256':sha(output),'canonical_stimulus_sha256':canonical,'actual_transport_canonical_sha256':transport,'execution':ref(folder/'case-replay-execution.json'),'observed':ref(output),'source':ref(source),'transport':ref(material),'validity_filter':False}
 save(folder/'result.json',result);return result

def intake_rejection(code,accepted,snapshot,work):
 """Only clean, source-located submitted HDL errors may repair intake's legacy status."""
 status=accepted.get('status');runtime_path=work/'intake/yosys.log.runtime.json'
 if code==2 and status=='candidate_rejected':
  if not runtime_path.is_file():return accepted['error'],None
  runtime=json.loads(runtime_path.read_text())
  if runtime.get('exit_code')==0:return accepted['error'],None
 elif not (code==3 and status=='infrastructure_error' and accepted.get('error_type')=='MeasurementError'
           and accepted.get('error')=='tool failed (1), see yosys.log'):
  return None
 if not runtime_path.is_file():return None
 runtime=json.loads(runtime_path.read_text());config=json.loads(CONFIG.read_text());folder=work/'intake';log=folder/'yosys.log'
 clean=(type(runtime.get('exit_code'))is int and runtime['exit_code']==1
        and runtime.get('argv')==[config['yosys']['path'],'-Q','-T','-s','intake.ys']
        and runtime.get('cwd')==str(folder) and runtime.get('log')==str(log)
        and runtime.get('runtime_sha256')==sha(bounded_runtime.__file__)
        and runtime.get('status')=='failed' and runtime.get('error_type')=='RuntimeError'
        and runtime.get('error')=='trusted subprocess exited 1'
        and runtime.get('timed_out')is False and not runtime.get('cancel_signal') and not runtime.get('signals')
        and runtime.get('owned_process_tree_reaped')is True and runtime.get('owned_remaining')==[]
        and runtime.get('cleanup_errors')==[])
 diagnostics=[];sources={}
 if clean:
  for index,row in enumerate(snapshot['files']):
   copied=folder/'submitted'/(str(index)+'.v')
   if sha(row['path'])!=row['sha256'] or sha(copied)!=row['sha256']:raise RuntimeError('submitted intake snapshot changed')
   sources[str(copied)]=row
  # No broad "ERROR means candidate" rule. Trusted files and internal/resource errors stay infrastructure failures.
  import re
  with log.open(encoding='utf-8',errors='replace')as stream:
   while True:
    line=stream.readline(65537)
    if not line:break
    if len(line)>65536:diagnostics=[];break
    if 'ERROR:'not in line:continue
    match=re.fullmatch(r"(.+):([1-9][0-9]*): ERROR:\s*(Identifier `[^'\r\n]+' is implicitly declared and `default_nettype is set to none\.|syntax error(?:, [^\r\n]+)?)\n?",line)
    if match is None or match[1]not in sources:diagnostics=[];break
    line_number=int(match[2]);source=Path(match[1])
    with source.open('rb')as candidate:
     if sum(1 for _ in candidate)<line_number:diagnostics=[];break
    diagnostics.append({'source':ref(source),'snapshot_sha256':sources[match[1]]['sha256'],'line':line_number,'diagnostic':match[3]})
 if len(diagnostics)!=1:
  if status=='candidate_rejected':raise RuntimeError('unqualified trusted tool failure cannot become candidate rejection')
  return None
 proof={'format':'chip-submitted-hdl-rejection-evidence-v1','original_intake':ref(work/'intake-result.json'),
        'actual_tool_execution':ref(runtime_path),'actual_tool_log':ref(log),'clean_tool_exit_code':1,
        'diagnostics':diagnostics,'original_intake_status':status,'original_intake_exit_code':code,
        'scope':'Only a clean submitted-source syntax/undeclared-identifier diagnostic. No successful graph or scoring/PPA behavior changed.'}
 return diagnostics[0]['diagnostic'],proof

def grade(args):
 output=Path(args.out);guard=LogGuard(str(output));guard.engage();manager=bounded_runtime.RunManager();work=output.parent/'netlist-work';report=None
 def cancel(sig,frame):
  manager.cancel_owned(wait=False)
  raise RuntimeError('owned functional stage interrupted '+str(sig))
 previous={s:signal.signal(s,cancel)for s in [signal.SIGTERM,signal.SIGINT]}
 try:
  if output.exists()or work.exists():raise RuntimeError('fresh immutable functional report/work required')
  work.mkdir(mode=0o755);manifest=json.loads(Path(args.cases).read_text());registry=json.loads(REGISTRY.read_text());ids=[c['id']for c in manifest['cases']]
  if ids!=registry['expected_case_ids']or len(ids)!=len(set(ids)):raise RuntimeError('independent full F denominator mismatch')
  try:snapshot=safe_snapshot.snapshot_netlist(args.submission,work/'snapshot',reader_uid=1000,timeout_sec=120,limits=None)
  except safe_snapshot.CandidateError as error:
   report={'status':'candidate_rejected','score':0.0,'total':len(ids),'passed':0,'reason':str(error)};return report
  save(work/'snapshot-result.json',snapshot)
  with official_native.attach_ad_manager(SimpleNamespace(intake=netlist_intake),manager):
   code=netlist_intake.intake(CONFIG,[Path(r['path'])for r in snapshot['files']],work/'intake',work/'intake-result.json',source_root=Path(snapshot['source_root']))
  accepted=json.loads((work/'intake-result.json').read_text())
  rejection=intake_rejection(code,accepted,snapshot,work)
  if rejection is not None:
   reason,evidence=rejection;report={'status':'candidate_rejected','score':0.0,'total':len(ids),'passed':0,'reason':reason,'intake':ref(work/'intake-result.json')}
   if evidence is not None:save(work/'candidate-rejection-evidence.json',evidence);report['classification_evidence']=ref(work/'candidate-rejection-evidence.json')
   return report
  if code or accepted['status']!='accepted' or accepted['mapping_executed']is not False:raise RuntimeError('trusted structural intake unavailable')
  model=compile_netlist(accepted,work,manager);binding=json.loads((work/'functional-binding.json').read_text());modelbefore=sha(model)
  configuration=canonical_input.load_configuration(configuration_id=CID,task_kind='vhdl_fft',descriptor_path='/canonical/configuration.private.json');registered={r['functional_case_id']:r for r in registry['cases']};(work/'cases').mkdir(mode=0o755)
  cases=sorted(manifest['cases'],key=lambda c:-c['rows']);results={}
  with ThreadPoolExecutor(max_workers=min(args.jobs,len(cases)))as pool:
   pending=[pool.submit(one_case,c,model,work,manager,1100+i,configuration,registered[c['id']])for i,c in enumerate(cases)]
   for future in as_completed(pending):
    row=future.result();results[row['name']]=row
  if sha(model)!=modelbefore:raise RuntimeError('compiled functional model changed')
  fields={'design_sha256':binding['hardware_graph']['sha256'],'hardware_graph_sha256':binding['hardware_graph']['sha256'],'hardware_graph_format':'json','functional_sim_sha256':binding['functional_simulation']['sha256'],'hardware_sim_binding_sha256':sha(work/'functional-binding.json'),'functional_compile_receipt_sha256':binding['compiler_receipt']['sha256'],'functional_model_sha256':binding['compiled_model']['sha256']}
  report={'format':'chip-direct-netlist-full-functional-v1','status':'graded','binding_sha256':sha(work/'functional-binding.json'),'case_results':{cid:results[cid]for cid in ids},'cases':[results[cid]for cid in ids],'score':sum(r['passed']for r in results.values())/len(ids),'total':len(ids),'passed':sum(r['passed']for r in results.values()),'ppa_functional_workload_evidence_sha256':sha(REGISTRY),'intake':ref(work/'intake-result.json'),'functional_binding':ref(work/'functional-binding.json'),'compilation':ref(work/'compilation.json'),'mapping_executed':False}
  report.update({'ppa_'+k:v for k,v in fields.items()});return report
 finally:
  cleanup=manager.cancel_owned(wait=True)
  try:
   if cleanup['supervisors_remaining']:raise RuntimeError('functional supervisor remains')
   if report is not None:
    report['cleanup_errors']=[];report['process_cleanup']=cleanup;save(output,report)
  finally:
   for s,h in previous.items():signal.signal(s,h)
   guard.restore()

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--submission',required=True);parser.add_argument('--cases',default='/private/cases.json');parser.add_argument('--out',required=True);parser.add_argument('--jobs',type=int,default=8);args=parser.parse_args()
 if not 1<=args.jobs<=8:raise ValueError('jobs outside trusted verifier cap')
 result=grade(args);print(json.dumps({k:result.get(k)for k in ['status','score','passed','total']}))
if __name__=='__main__':main()
