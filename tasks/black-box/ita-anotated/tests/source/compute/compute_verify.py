"""Task-specific orchestration; original direct-netlist and numerical engines are unchanged."""
from pathlib import Path
import argparse,concurrent.futures,hashlib,importlib.util,json,math,os,re,shutil,signal,sys,time
HERE=Path(__file__).resolve().parent

def sha(p):
 with Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,sort_keys=True,allow_nan=False)+'\n')
def load(path,name):
 spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module

def compare(expected,observed,width,samples):
 import gzip
 n=0;known=0;first=None
 with gzip.open(expected,'rt')as a,Path(observed).open()as b:
  for e,v in zip(a,b,strict=True):
   e=e.rstrip('\n');v=v.rstrip('\n')
   if len(e)!=width or len(v)!=width or set(e+v)-set('01xz'):raise RuntimeError('malformed trace')
   for bit,(x,y)in enumerate(zip(e,v)):
    if x=='x':continue
    known+=1
    if x!=y and first is None:first=dict(row=n,packed_bit=bit,expected=x,observed=y)
   n+=1
 if n!=samples:raise RuntimeError('sample count differs')
 return dict(passed=first is None,samples=n,defined_bits=known,first_mismatch=first)

def power_context_identity(cfg):
 by_id={c['id']:c for c in cfg['cases']}
 startup=cfg['power_startup']
 document=dict(power_config_sha256=cfg['power_config']['sha256'],driver_sha256=cfg['driver']['sha256'],power_driver_sha256=startup['driver_sha256'],power_startup_rule='chip-power-input-declaration-startup-v1',power_startup_dependencies={k:startup[k]['sha256']for k in('transform','inventory','policy')},prefix_capture=bool(cfg.get('power_capture_prefix')),initial_estimation='original_official_udp_zero_before_real_events_P_only',x_to_zero_columns=cfg.get('power_x_to_zero_columns') or [],windows=[dict(id=w['id'],window_ns=w['window_ns'],original_stimulus_sha256=by_id[w['id']]['stimulus']['sha256'])for w in cfg['power_windows']])
 return hashlib.sha256(json.dumps(document,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--submission',default='/app/submission');parser.add_argument('--output',default='/logs/verifier');parser.add_argument('--baseline',action='store_true');parser.add_argument('--baseline-intake');args=parser.parse_args();root=Path(args.output).resolve();root.mkdir(parents=True,exist_ok=True);root.chmod(0o755)
 tmp=root/'tmp';tmp.mkdir(exist_ok=True);os.chown(tmp,1002,1002);tmp.chmod(0o755)
 for key in ('TMPDIR','TMP','TEMP'):os.environ[key]=str(tmp)
 reward=root/'reward.txt';reward.unlink(missing_ok=True)
 cfg=json.loads((HERE/'plan.json').read_text());start=time.monotonic();report=dict(status='running',cases=[],functional_score=None,ppa_status='not_started',reward=None)
 runtime=load('/opt/chip/bounded_runtime.py','compute_owned_runtime');manager=runtime.RunManager()
 def checked(item):
  p=Path(item['path'])
  if sha(p)!=item['sha256']:raise RuntimeError('trusted input changed: '+str(p))
  return p
 def interrupted(number,frame):manager.cancel_owned(wait=False);raise InterruptedError('verifier interrupted')
 for sig in(signal.SIGTERM,signal.SIGINT):signal.signal(sig,interrupted)
 def run(argv,work,stem,timeout):
  actual=manager.run_process([str(a)for a in argv],work,timeout,uid=1002,stem=stem)
  if actual['exit_code']!=0 or actual['timed_out']or actual['cleanup_errors']or not actual['owned_process_tree_reaped']:raise RuntimeError('trusted tool failed: '+stem)
  return actual
 def directory(p):p.mkdir();os.chown(p,1002,1002);p.chmod(0o755);return p
 try:
  for ref in cfg['pinned_files']:checked(ref)
  cases=cfg['cases'];ids=[c['id']for c in cases]
  if len(set(ids))!=len(ids)or len(ids)<101:raise RuntimeError('invalid case manifest')
  if len({c['stimulus']['sha256']for c in cases})!=len(cases):raise RuntimeError('duplicate canonical stimulus')
  interface=json.loads(checked(cfg['interface']).read_text());width=interface['output_bits'];ad_cfg=checked(cfg['ad_config']);submission=Path(args.submission).resolve();files=sorted(p for p in submission.rglob('*')if p.is_file()and p.suffix in('.v','.sv'))
  def invalid(reason):
   report.update(status='candidate_rejected',reason=reason,functional_score=0.0,ppa_status='skipped',reward=0.0);reward.write_text('0.0\n')
  if not files:invalid('no structural Verilog submitted');return 0
  # The original positive structural reader snapshots files, rejects behaviors and verifies every graph projection.
  intake_work=root/'intake-work';intake_result=root/'intake.json';intake=load('/opt/chip/netlist_engine/netlist_intake.py','compute_original_intake')
  if args.baseline_intake:
   if not args.baseline:raise RuntimeError('cached intake is allowed only for trusted baseline authoring')
   intake_result=Path(args.baseline_intake);cached=load('/opt/chip/netlist_engine/direct_ad.py','cached_baseline_binding').verify_intake(intake_result)
   if cached['config_sha256']!=sha(ad_cfg) or sorted(sha(p)for p in files)!=sorted(x['sha256']for x in cached['source_files']):raise RuntimeError('cached oracle intake differs from actual configuration or submitted files')
   report['reused_actual_baseline_intake']=dict(path=str(intake_result),sha256=sha(intake_result),original_status=cached['status']);code=0
  else:code=intake.intake(ad_cfg,[str(x)for x in files],intake_work,intake_result,submission)
  if code==2:invalid(json.loads(intake_result.read_text()).get('error'));return 0
  if code:raise RuntimeError('original netlist intake infrastructure error')
  accepted=json.loads(intake_result.read_text());functional=checked(accepted['artifacts']['functional.v']);physical=checked(accepted['artifacts']['physical.v']);modelroot=directory(root/'build');model=modelroot/'model.vvp';driver=checked(cfg['driver']);cells=Path(json.loads(ad_cfg.read_text())['functional_model']['path']);base_cmd=['/opt/ppa-cad/bin/iverilog','-B','/opt/ppa-cad/lib/ivl','-g2012','-gno-specify','-DTETRAMAX','-s','pin_replay']
  compiled_source=modelroot/'functional.v';shutil.copyfile(functional,compiled_source);compiled_source.chmod(0o444)
  compilation=run(base_cmd+['-o',model,compiled_source,cells,driver],modelroot,'compile',1200);save(modelroot/'compile-receipt.json',dict(actual=compilation,inputs=[dict(path=str(p),sha256=sha(p))for p in[functional,cells,driver]],model=dict(path=str(model),sha256=sha(model))))
  froot=directory(root/'functional')
  def functional_case(case):
   work=directory(froot/case['id']);stim=checked(case['stimulus']);gold=checked(case['gold']);out=work/'observed.bits';t=time.monotonic();execution=run(['/opt/ppa-cad/bin/vvp','-n',model,'+INPUT='+str(stim),'+OUTPUT='+str(out)],work,'replay',cfg['case_timeout_sec']);row=dict(id=case['id'],cycles=case['cycles'],seconds=time.monotonic()-t,execution=execution,**compare(gold,out,width,case['samples']));save(work/'RESULT.json',row);return row
  with concurrent.futures.ThreadPoolExecutor(max_workers=cfg['functional_workers'])as ex:
   for row in ex.map(functional_case,cases):report['cases'].append(row);save(root/'functional-progress.json',dict(completed=len(report['cases']),total=len(cases),passed=sum(x['passed']for x in report['cases'])))
  total=sum(c['cycles']for c in cases);passed=sum(c['cycles']for c in report['cases']if c['passed']);F=passed/total;report.update(status='functional_complete',functional_score=F,passed=sum(c['passed']for c in report['cases']),total=len(cases),passed_cycle_weight=passed,total_cycle_weight=total,driver_sha256=sha(driver),oracle_sha256=cfg['oracle_sha256']);save(root/'functional-result.json',report)
  if report['passed']!=report['total']:
   report.update(status='graded',ppa_status='skipped',reward=.5*F);reward.write_text(str(report['reward'])+'\n');return 0
  ad=load('/opt/chip/netlist_engine/direct_ad.py','compute_original_direct_ad');code=ad.measure_direct(ad_cfg,intake_result,root/'ad-work',root/'ad.json')
  if code:raise RuntimeError('original direct area/timing unavailable')
  ad_result=json.loads((root/'ad.json').read_text());proot=directory(root/'power');init=load('/opt/chip/power_init/official_power_init.py','compute_original_P_initial_estimate')
  init.write(functional,cells,proot/'power-view.v',proot/'power-cells.v',proot/'power-init.json',fill='0')
  startup=cfg['power_startup'];startup_rule=load(checked(startup['transform']),'compute_P_driver_startup');pdriver=proot/'power-driver.v';startup_receipt=proot/'power-startup.json'
  startup_rule.write(driver,checked(startup['inventory']),checked(startup['policy']),pdriver,startup_receipt)
  if sha(pdriver)!=startup['driver_sha256']:raise RuntimeError('regenerated P driver differs from its pinned startup inventory')
  pdriver.chmod(0o444);startup_receipt.chmod(0o444)
  pmodel=proot/'model.vvp';psources=[proot/'power-view.v',cells,proot/'power-cells.v',pdriver];receipt=run(base_cmd+['-o',pmodel,*psources],proot,'compile',1200);save(proot/'compile-receipt.json',dict(actual=receipt,inputs=[dict(path=str(p),sha256=sha(p))for p in psources],power_startup=dict(path=str(startup_receipt),sha256=sha(startup_receipt)),model_sha256=sha(pmodel)))
  header=ad.generate_sta_header(ad_cfg,accepted['artifacts']['hardware.json']['path'],physical,proot/'header');header_text=checked(header['header_tcl']).read_text();by_id={c['id']:c for c in cases}
  def power_case(window):
   case=by_id[window['id']];work=directory(proot/case['id']);stim=checked(case['stimulus']);gold=checked(case['gold']);wave=work/'own.vcd';out=work/'observed.bits';lo,hi=window['window_ns'];power_samples=case['samples']
   if cfg.get('power_capture_prefix'):
    import gzip
    count=min(case['samples'],math.ceil(hi/25)+2);short_stim=work/'power-prefix.bits';short_gold=work/'power-prefix-gold.gz'
    with stim.open('rb')as source,short_stim.open('wb')as target:
     for _ in range(count):
      line=source.readline()
      if not line:raise RuntimeError('functional stimulus shorter than selected power prefix')
      target.write(line)
    with gzip.open(gold,'rb')as source,gzip.GzipFile(filename=str(short_gold),mode='wb',mtime=0)as target:
     for _ in range(count):
      line=source.readline()
      if not line:raise RuntimeError('functional gold shorter than selected power prefix')
      target.write(line)
    save(work/'prefix-binding.json',dict(rule='unchanged_prefix_of_complete_functionally_verified_case',original_stimulus=case['stimulus'],original_gold=case['gold'],prefix_rows=count,prefix_stimulus_sha256=sha(short_stim),prefix_gold_sha256=sha(short_gold),window_ns=[lo,hi],unchanged_initial_inputs_and_event_schedule=True))
    stim,gold,power_samples=short_stim,short_gold,count
   zero=cfg.get('power_x_to_zero_columns') or [];replaced=0
   if zero:
    # Power only: recorded SRAM read data that is x/z (unwritten words) is applied as 0, like the initial state.
    view=work/'power-stimulus.bits'
    with stim.open('rb')as source,view.open('wb')as target:
     for line in source:
      row=bytearray(line)
      for first,last in zero:
       part=bytes(row[first:last]);unknown=part.count(b'x')+part.count(b'z')
       if unknown:row[first:last]=part.replace(b'x',b'0').replace(b'z',b'0');replaced+=unknown
      target.write(row)
    save(work/'power-x-to-zero.json',dict(rule='recorded_sram_read_data_x_or_z_applied_as_0_for_power_only',columns=zero,replaced_bits=replaced,source_stimulus_sha256=sha(stim),power_stimulus_sha256=sha(view)))
    stim=view
   execution=run(['/opt/ppa-cad/bin/vvp','-n',pmodel,'+INPUT='+str(stim),'+OUTPUT='+str(out),'+WAVE='+str(wave),'+CAPTURE_START='+str(lo),'+CAPTURE_END='+str(hi)],work,'capture',cfg['case_timeout_sec'])
   if not compare(gold,out,width,power_samples)['passed']:raise RuntimeError('P-only estimation changes reference-defined functional output')
   manifest=dict(format='chip-power-test-manifest-v1',case_ids=[case['id']],netlist_sha256=sha(physical),vcd_sha256=sha(wave),scope='pin_replay/model',window_ns=[lo,hi],testcase_manifest_sha256=sha(HERE/'plan.json'),stimulus_sha256=sha(stim),simulation_model_sha256=sha(cells),replay_driver_sha256=sha(pdriver),functional_driver_sha256=sha(driver),power_startup_receipt_sha256=sha(startup_receipt));save(work/'manifest.json',manifest)
   core=load('/opt/chip/power_core/power_core.py','compute_original_numeric_'+case['id']);core.sta_header=lambda config,netlist:header_text
   powercfg=checked(cfg['power_config']);limits=json.loads(powercfg.read_text())['limits']
   def native(sta,script,cwd,stem,timeout):
    path=Path(cwd)/(stem+'.tcl');path.write_text(script);manager.run([sta,'-no_init','-exit',str(path)],cwd,Path(cwd)/(stem+'.log'),dict(limits,timeout_sec=timeout));text=(Path(cwd)/(stem+'.log')).read_text(errors='replace')
    if re.search(r'(?m)^\s*(?:Error(?:\s+\d+|:)|POWER_ERROR:)',text):raise core.Unavailable('native STA error')
    return text
   core.run=native
   from types import SimpleNamespace
   metric=core.measure(SimpleNamespace(config=str(powercfg),manifest=str(work/'manifest.json'),netlist=str(physical),vcd=str(wave),scope='pin_replay/model',start_ns=lo,end_ns=hi,work=str(work/'native'),output=str(work/'power.json')))
   if metric['status']!='ok':raise RuntimeError('strict own-activity power unavailable: '+str(metric.get('reason')))
   row=dict(id=case['id'],duration_ns=hi-lo,x_to_zero_bits=replaced,power_w=metric['power']['total_w'],energy_j=metric['power']['total_w']*(hi-lo)*1e-9,metric_sha256=sha(work/'power.json'),capture=execution);save(work/'SUMMARY.json',row);return row
  with concurrent.futures.ThreadPoolExecutor(max_workers=cfg['power_workers'])as ex:power=list(ex.map(power_case,cfg['power_windows']))
  duration=sum(c['duration_ns']for c in power);P=sum(c['energy_j']for c in power)/(duration*1e-9);metrics=dict(area=ad_result['area'],delay=ad_result['delay'],power=P,ad_context_id=ad_result['context_id'],power_context_sha256=power_context_identity(cfg),delay_definition=ad_result['delay_definition'],power_cases=power,ad_sha256=sha(root/'ad.json'),netlist_sha256=sha(physical),intake_sha256=sha(intake_result),configuration_sha256=sha(HERE/'plan.json'),delay_metric=ad_result['delay_metric']);save(root/'metrics.json',metrics)
  if args.baseline:report.update(status='baseline_measured',ppa_status='measured',metrics=metrics);return 0
  baseline=json.loads(checked(cfg['reference_metrics']).read_text())
  if baseline['ad_context_id']!=metrics['ad_context_id'] or baseline['power_context_sha256']!=metrics['power_context_sha256']:raise RuntimeError('candidate/reference measurement context differs')
  ratios={k:baseline[k]/metrics[k]for k in('power','area','delay')}
  if not all(math.isfinite(x)and x>=0 for x in ratios.values()):raise RuntimeError('invalid PPA ratios')
  S=math.prod(ratios.values());report.update(status='graded',ppa_status='measured',optimization_score=S,ratios=ratios,metrics=metrics,reward=.5+.5*S);reward.write_text(str(report['reward'])+'\n');return 0
 except Exception as exc:
  report.update(status='infrastructure_error',error_type=type(exc).__name__,error=str(exc),reward=None);return 1
 finally:
  cleanup=manager.cancel_owned(wait=True);report.update(seconds=time.monotonic()-start,cleanup=cleanup);save(root/'report.json',report)
if __name__=='__main__':raise SystemExit(main())
