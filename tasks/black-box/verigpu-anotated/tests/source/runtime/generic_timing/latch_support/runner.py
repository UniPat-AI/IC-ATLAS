"""Generic explicit latch propagation envelope over accepted fixed-cell graphs.
No task, graph, cell-count, functional-case, design or role whitelist.
"""
from pathlib import Path
import collections,hashlib,json,math,re,threading
from concurrent.futures import ThreadPoolExecutor
from . import latch_envelope as projection
from . import actual_reader,reference_queries,view_projection_audit,structure,runtime_adapter
NAME='maximum_latch_propagation_envelope_ns'
CONSTRAINT_REFERENCE='all_latch_envelope_explicit_max_delay_v1'

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def artifact(path):return {'path':str(Path(path).resolve()),'sha256':projection.sha(path)}
def normalize(value):
 if isinstance(value,dict):
  if 'path' in value and 'sha256' in value:return {'sha256':value['sha256']}
  return {k:normalize(v) for k,v in value.items()}
 if isinstance(value,list):return [normalize(v) for v in value]
 return value

def validate_profile(config):
 profile=config.get('measurement_profile')
 if config.get('timing_policy')!=NAME or not isinstance(profile,dict) or profile.get('name')!=NAME:raise ValueError('explicit matching latch timing_policy and measurement_profile required')
 if profile.get('version')!=1 or profile.get('constraint_reference')!=CONSTRAINT_REFERENCE or profile.get('register_boundary')!='output_pin_fixed_slew' or profile.get('latch_boundary')!='all_transparent_plus_each_single_held_Q':raise ValueError('unknown latch envelope definition')
 slew=profile.get('register_output_transition_ns')
 if isinstance(slew,bool) or not isinstance(slew,(int,float)) or not math.isfinite(slew) or slew<=0:raise ValueError('invalid prescribed register-output transition')
 for field in ['input_transition_ns','output_load_pf']:
  value=config['constraints'][field]
  if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0:raise ValueError('invalid latch envelope IO constraint')
 runtime_adapter.validate_runtime(config)
 return profile

def run_time_mapped(api,config,work,source,module,cells,constant_outputs,result):
 """Private core adapter. Public engine entry retains its seven arguments."""
 work=Path(work);profile=validate_profile(config);Unsupported=api['UnsupportedDesign'];Error=api['MeasurementError'];commands=[];logs=[];record_lock=threading.Lock()
 before={name:projection.sha(work/name) for name in ['mapped.v','mapped.json'] if (work/name).is_file()}
 def launch(directory):
  directory=Path(directory);argv=[config['sta']['path'],'-no_init','-exit','measure.tcl'];log=directory/'sta.log'
  text=api['launch'](argv,directory,log,config['limits'])
  command={'argv':argv,'cwd':str(directory.resolve()),'log':artifact(log),'script':artifact(directory/'measure.tcl'),'exit_code':0,'return_status':'selected_qualified_launch_returned_success_requires_exit_zero','runtime_receipts':[artifact(p) for p in [log.with_suffix(log.suffix+'.runtime.json'),log.with_suffix(log.suffix+'.child-limits.json')] if p.is_file()]}
  with record_lock:logs.append(text);commands.append(command)
  if re.search(r'(?mi)^\s*(?:TINY_ERROR:|PPA_ERROR:|Error:|Error\s+\d)',text):raise Error('native latch envelope STA error; see '+str(log))
  return text
 try:
  metadata=api['liberty_metadata'](Path(config['liberty']['path']).read_text())
  if module.get('memories') or module.get('processes'):raise ValueError('unmapped memory/process in timing input')
  expansion=None
  if any(c['type'] not in metadata for c in module['cells'].values()) or collections.Counter(c['type'] for c in module['cells'].values())!=collections.Counter(cells):
   document=json.loads((work/'mapped.json').read_text());module,expansion=structure.expand(document,config['top'],metadata,cells);projection.save(work/'latch-structural-expansion.json',expansion);projection.save(work/'latch-structural-view.json',{'modules':{config['top']:module}})
  if collections.Counter(c['type'] for c in module['cells'].values())!=collections.Counter(cells):raise ValueError('complete physical leaf multiplicities differ')
  derived=work/'latch-analysis.lib';proof=projection.clone_library(config['liberty']['path'],derived,work/'latch-clone-proof.json')
  if projection.sha(derived)!=profile['analysis_library_sha256'] or projection.sha(work/'latch-clone-proof.json')!=profile['clone_arc_definition_sha256']:raise Error('derived clone/arc definition differs from pinned shared profile')
  views=projection.build_views(module,metadata,work/'latch-views',output_load=config['constraints']['output_load_pf']);projection.strict_verify(module,metadata,views,proof,derived,config['liberty']['path']);observations=[]
  def measure_view(view):
   root=Path(view['root']);projection.tcl_for_view(view,derived,core_slew=profile['register_output_transition_ns'],primary_slew=config['constraints']['input_transition_ns'])
   text=(root/'measure.tcl').read_text();inventory='set native_counts {}\nforeach inst [get_cells -hierarchical *] {dict incr native_counts [get_property $inst ref_name]}\ndict for {typ count} $native_counts {puts $f "native_cell\t$typ\t$count"}\n'
   text=text.replace('close $f\nreport_checks',inventory+'close $f\nwrite_sdc -no_timestamp -digits 9 constraints.sdc\nreport_checks',1);(root/'measure.tcl').write_text(text)
   view_projection_audit.check(view['ledger'],(root/'view.v').read_text(),text);launch(root)
   rows=[r.split('\t') for r in (root/'observations.tsv').read_text().splitlines()]
   for row in rows:
    if row[0]=='arc':
     for i in [4,5]:
      if row[i] not in ['^','v','rise','fall']:raise ValueError('unknown native transition label')
      row[i]={'^':'rise','v':'fall'}.get(row[i],row[i])
   checked=actual_reader.read(module,metadata,view,rows);arcs=[r for r in rows if r[0]=='arc']
   native_rows=[r for r in rows if r[0]=='native_cell'];native=collections.Counter({r[1]:int(r[2]) for r in native_rows})
   expected_native=collections.Counter(r['type'] for r in view['ledger']['instances'])
   if len(native_rows)!=len(native) or native!=expected_native:raise ValueError('actual native view cell counts differ from full projected structure')
   checked['native_cell_counts']=dict(sorted(native.items()))
   arcs_by_pin=collections.defaultdict(list)
   for row in arcs:arcs_by_pin[(row[1],row[2])].append(row)
   active_bits={r['bit'] for r in view['ledger']['endpoint_groups'] if r['expected_active']}
   witness_pins={(r[1],r[2]) for r in checked['witnesses']}
   for latch in view['ledger']['kept_latches']:
    gate='GN' if module['cells'][latch]['type'].startswith('DLL') else 'G'
    for pin in ['D',gate]:
     expected={('rise','rise'),('fall','fall')} if pin=='D' else ({('fall','rise'),('fall','fall')} if gate=='GN' else {('rise','rise'),('rise','fall')});selected=arcs_by_pin[(latch,pin)]
     if len(selected)!=len(expected) or {(r[4],r[5]) for r in selected}!=expected or any(r[3]!='combinational' for r in selected):raise ValueError('native latch propagation source/destination edge coverage differs')
     bit=module['cells'][latch]['connections'][pin][0];active=bit in active_bits
     if active:
      for r in selected:actual_reader.finite(r[6 if r[5]=='rise' else 7],True)
      if (latch,pin) not in witness_pins:raise ValueError('active latch propagation lacks native through-Q witness')
   return {'view':view['name'],**checked,'arcs':arcs}
  workers=min(len(views),getattr(api['launch'],'parallel_view_workers',1))
  if workers==1:observations=[measure_view(view) for view in views]
  else:
   pool=ThreadPoolExecutor(max_workers=workers,thread_name_prefix='latch-view');futures=[]
   try:
    futures=[pool.submit(measure_view,view) for view in views]
    observations=[future.result() for future in futures]
   except BaseException:
    for future in futures:future.cancel()
    api['launch'].cancel_owned(wait=True)
    raise
   finally:pool.shutdown(wait=True,cancel_futures=True)
  # Completion order is operational only; retain the original deterministic view order.
  order={str(Path(view['root']).resolve()):i for i,view in enumerate(views)}
  ordered=sorted(zip(commands,logs),key=lambda pair:order[pair[0]['cwd']])
  commands[:]=[pair[0] for pair in ordered];logs[:]=[pair[1] for pair in ordered]
  # Nonliteral endpoints are either observed in at least one phase or rejected;
  # a phase with no structural launch never receives a fabricated zero value.
  for endpoint in views[0]['ledger']['endpoints']:
   if isinstance(endpoint['bit'],int) and not any(endpoint['port'] in r['paths'] for r in observations):raise ValueError('original endpoint missing from actual view union')
  query_root=work/'latch-original-primitive-queries';query_root.mkdir();cache={};comparisons=[]
  for view in views:
   data=reference_queries.parse((Path(view['root'])/'sta.log').read_text()) if view['ledger']['kept_latches'] else []
   by_cell=collections.defaultdict(list)
   for row in data:by_cell[row['cell']].append(row)
   for latch in view['ledger']['kept_latches']:
    comparisons.append({'view':view['name'],'cell':latch,**reference_queries.reference(by_cell[latch],module['cells'][latch]['type'],config['liberty']['path'],query_root,launch,cache)})
  paths=[{'view':r['view'],'endpoint':name,**path} for r in observations for name,path in r['paths'].items()]
  if not paths:raise ValueError('no actual propagation path; no zero is awarded')
  worst=max(paths,key=lambda r:r['delay_ns']);actual_reader.finite(worst['delay_ns'],True)
  for name,digest in before.items():
   if projection.sha(work/name)!=digest:raise ValueError('timing projection changed original physical mapped bytes')
 except ValueError as exc:raise Unsupported(str(exc)) from exc
 # These root files are explicitly indexes, never represented as executed Tcl
 # or as constraints applied to a single original design. Actual scripts/SDCs
 # and argv/cwd/log receipts are recursive artifacts below.
 (work/'measure.tcl').write_text('# Latch propagation profile index; NOT EXECUTED.\n# See latch-executions.json and each per-view/native-query measure.tcl.\n')
 (work/'constraints.sdc').write_text('# Latch propagation constraints INDEX, NOT a single-design SDC.\n'+''.join('# '+str(Path(v['root'])/'constraints.sdc')+'\n' for v in views))
 (work/'sta.log').write_text('Explicit multi-view latch envelope; actual process receipts in latch-executions.json.\n'+'\n'.join(logs))
 (work/'sta.tsv').write_text('coverage_ok\t1\n'+''.join('latch_envelope\t'+r['view']+'\t'+name+'\t'+repr(path['delay_ns'])+'\t'+path['start']+'\n' for r in observations for name,path in r['paths'].items()))
 projection.save(work/'latch-executions.json',commands);projection.save(work/'latch-envelope-observations.json',observations);projection.save(work/'latch-original-model-comparisons.json',comparisons)
 recursive=[artifact(p) for root in [work/'latch-views',query_root] for p in sorted(root.rglob('*')) if p.is_file()]
 recursive += [artifact(work/n) for n in ['latch-structural-expansion.json','latch-structural-view.json'] if (work/n).is_file()]
 recursive += [artifact(work/n) for n in ['latch-analysis.lib','latch-clone-proof.json','latch-executions.json','latch-envelope-observations.json','latch-original-model-comparisons.json']]
 result.update(delay=worst['delay_ns'],delay_metric=NAME,delay_definition='Maximum fixed-slew/full-original-rise-fall-load characterized propagation over all-transparent D/G→Q and each single-held-Q phase. Excludes FF clock-to-Q, schedules, setup/hold, borrowing, Fmax and functional waiting/latency bounds.',measurement_profile=profile,latch_envelope_worst_path=worst,latch_envelope_executions=commands,latch_envelope_artifacts=recursive,latch_envelope_root_artifact_roles={'measure.tcl':'index_not_executed','constraints.sdc':'index_not_single_design_SDC','sta.log':'actual_native_logs_concatenated_with_explicit_multi_process_index','sta.tsv':'actual_per_view_endpoint_measurements_index'},coverage={'status':'complete_latch_propagation_envelope','mapped_physical_cell_count':sum(cells.values()),'view_count':len(views),'latch_count':sum('latch' in metadata[c['type']] for c in module['cells'].values()),'FF_count':sum('ff' in metadata[c['type']] for c in module['cells'].values()),'all_input_clock_async_and_latch_D_G_endpoints_included':True,'active_endpoint_witnesses':sum(r['active_endpoint_count'] for r in observations),'views':[{'view':r['view'],'exact_start_count':r['start_count'],'active_endpoints':r['active_endpoint_count'],'phase_inactive_endpoints':r['phase_inactive_endpoints'],'native_coverage_flag':r['native_coverage_flag']} for r in observations],'original_characterized_arc_comparisons':sum(len(r['comparisons']) for r in comparisons),'missing_endpoints':[],'physical_mapped_bytes_unchanged':True,'timing_only_structural_expansion':expansion is not None,'proven_constant_output_bits':constant_outputs,'scope':'Characterized propagation envelope under explicit fixed slew/load, no periodic gate assumption or latch closure claim'})
 result.setdefault('limitations',[]).append('Explicit latch envelope is a fixed-slew/load propagation proxy, not Fmax, latch borrowing, metastability/glitch safety, functional latency or arbitrary enable-waiting bound. Root Tcl/SDC files are indexes; real multi-process argv/cwd/script/log/constraint receipts are preserved recursively.')
 return '\n'.join(logs)
