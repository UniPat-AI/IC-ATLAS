"""DRAFT characterized propagation envelope. No hardware/area/function/power rewrite.
The four contract-supported DLH/DLL X1/X2 families are covered by this draft.
"""
from pathlib import Path
import hashlib,json,re,collections,importlib.util
SUPPORTED=('DLH_X1','DLH_X2','DLL_X1','DLL_X2')
def clone_name(typ):return '__chip_analysis_'+typ+'_envelope_v1'
CLONE=clone_name('DLH_X1')
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def save(p,x):Path(p).write_text(json.dumps(x,indent=2,sort_keys=True)+'\n')
def closing(text,start):
 depth=0
 for m in re.finditer(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|[{}]',text[start:],re.S):
  if m.group()=='{':depth+=1
  elif m.group()=='}':
   depth-=1
   if depth==0:return start+m.end()
 raise ValueError('unbalanced Liberty')
def clone_library(original,target,ledger):
 text=Path(original).read_text();clones=[];numerical={};families={}
 if not re.search(r'capacitive_load_unit\s*\(\s*1\s*,\s*ff\s*\)',text):raise ValueError('unqualified capacitance units')
 for typ in SUPPORTED:
  m=re.search(r'\bcell\s*\('+typ+r'\)\s*\{',text);assert m;fragment=text[m.start():closing(text,m.start())];clone=fragment
  gate='GN' if typ.startswith('DLL') else 'G';source_edge='fall' if gate=='GN' else 'rise'
  q=re.search(r'\bpin\s*\(Q\)\s*\{',fragment);qbody=fragment[q.start():closing(fragment,q.start())];arcs={}
  for m in re.finditer(r'\btiming\s*\(\s*\)\s*\{',qbody):
   group=qbody[m.start():closing(qbody,m.start())];pin=re.search(r'related_pin\s*:\s*"(\w+)"',group).group(1)
   if pin in arcs or re.search(r'\b(when|when_start|when_end|sdf_cond|mode)\b',group):raise ValueError('conditional/duplicate latch arc group unsupported')
   tables={}
   for t in ['cell_rise','cell_fall','rise_transition','fall_transition']:
    matches=list(re.finditer(r'\b'+t+r'\s*\([^)]*\)\s*\{',group))
    if len(matches)!=1:raise ValueError('missing/duplicate characterization table')
    tm=matches[0];tables[t]=group[tm.start():closing(group,tm.start())]
   arcs[pin]={'group':group,'tables':tables}
  if set(arcs)!={'D',gate}:raise ValueError('D/gate arc missing')
  if not re.search(r'timing_sense\s*:\s*positive_unate\s*;',arcs['D']['group']):raise ValueError('unsupported D sense')
  if not re.search(r'timing_type\s*:\s*'+('rising' if source_edge=='rise' else 'falling')+r'_edge\s*;',arcs[gate]['group']):raise ValueError('wrong original gate edge')
  if not re.search(r'timing_sense\s*:\s*non_unate\s*;',arcs[gate]['group']):raise ValueError('unsupported gate sense')
  # Preserve precisely two original gate transitions, without inventing a
  # falling transition for DLH or a rising transition for DLL.
  source=arcs[gate]['tables'];pieces=[]
  for dest in ['rise','fall']:
   sense='positive_unate' if source_edge==dest else 'negative_unate'
   pieces.append('timing () {\nrelated_pin : "'+gate+'";\ntiming_type : combinational_'+dest+';\ntiming_sense : '+sense+';\n'+source['cell_'+dest]+'\n'+source[dest+'_transition']+'\n}')
  clone=clone.replace(arcs[gate]['group'],'\n'.join(pieces),1)
  removals=[]
  for m in re.finditer(r'\blatch\s*\([^)]*\)\s*\{',clone):removals.append((m.start(),closing(clone,m.start())))
  for m in re.finditer(r'\btiming\s*\(\s*\)\s*\{',clone):
   group=clone[m.start():closing(clone,m.start())]
   if re.search(r'timing_type\s*:\s*(hold_(rising|falling)|setup_(rising|falling)|min_pulse_width)\s*;',group):removals.append((m.start(),closing(clone,m.start())))
  for aa,zz in sorted(removals,reverse=True):clone=clone[:aa]+clone[zz:]
  clone=re.sub(r'\bcell\s*\('+typ+r'\)',f'cell ({clone_name(typ)})',clone,count=1)
  clone=re.sub(r'\bfunction\s*:\s*"IQ"\s*;','',clone);clone=re.sub(r'\bclock\s*:\s*true\s*;','',clone)
  if re.search(r'\b(latch|ff)\s*\(|\bfunction\s*:|\bclock\s*:',clone):raise ValueError('state/function/clock leaked into clone')
  for pin,arc in arcs.items():
   for t,table in arc['tables'].items():
    if clone.count(table)!=1:raise ValueError('original numeric table changed/dropped')
    numerical[typ+'/'+pin+'/'+t]=hashlib.sha256(table.encode()).hexdigest()
  families[typ]={'clone':clone_name(typ),'gate_pin':gate,'source_gate_edge':source_edge,'gate_output_transitions':['rise','fall'],'no_added_gate_edge':True,'when_groups':0};clones.append(clone)
 addition='\n'+'\n'.join(clones)+'\n';end=text.rfind('}');derived=text[:end]+addition+text[end:];Path(target).write_text(derived)
 if derived.replace(addition,'',1)!=text:raise ValueError('physical library bytes changed')
 proof={'format':'chip-latch-timing-clone-draft-v1','source_sha256':sha(original),'derived_sha256':sha(target),'families':families,'all_original_library_bytes_preserved':True,'propagation_tables':numerical,'unconditioned_groups_only':True,'changes':['clone only removes state/Q internal function/clock and non-propagation checks','gate timing splits into output-rise and output-fall combinational groups preserving original source edge and all numeric tables'],'no_added_gate_transition':True}
 save(ledger,proof);return proof

def graph_check(m,metadata):
 drivers={};edges=collections.defaultdict(set);vertices=set()
 def drive(bit,name):
  if not isinstance(bit,int) or bit in drivers:raise ValueError('multiple/constant output driver')
  drivers[bit]=name
 for n,p in m['ports'].items():
  if p['direction']=='input':
   for bit in p['bits']:drive(bit,'PI/'+n)
  elif p['direction']!='output':raise ValueError('inout unsupported')
 for n,c in m['cells'].items():
  meta=metadata[c['type']]
  if 'latch' in meta and c['type'] not in SUPPORTED:raise ValueError('unqualified latch family')
  for p,d in c['port_directions'].items():
   if len(c['connections'][p])!=1:raise ValueError('non scalar library pin')
   if d=='output':drive(c['connections'][p][0],n)
  if 'ff' in meta:continue
  for p,d in c['port_directions'].items():
   if d!='input':continue
   bit=c['connections'][p][0]
   if bit not in ('0','1') and not isinstance(bit,int):raise ValueError('unknown signal literal')
   if not isinstance(bit,int):continue
   for op,od in c['port_directions'].items():
    if od=='output':edges[bit].add(c['connections'][op][0])
 for n,c in m['cells'].items():
  for p,d in c['port_directions'].items():
   if d=='input':
    bit=c['connections'][p][0]
    if isinstance(bit,int) and bit not in drivers:raise ValueError('undriven pin')
 vertices=set(edges)|{v for dest in edges.values() for v in dest};degree={v:0 for v in vertices}
 for dest in edges.values():
  for v in dest:degree[v]+=1
 queue=collections.deque(v for v,d in degree.items() if not d);count=0
 while queue:
  v=queue.popleft();count+=1
  for dst in edges.get(v,[]):
   degree[dst]-=1
   if not degree[dst]:queue.append(dst)
 if count!=len(vertices):raise ValueError('latch data/gate or combinational feedback cycle')
 return drivers

def build_views(m,metadata,work,output_load=.01):
 graph_check(m,metadata);work=Path(work);work.mkdir();latches=sorted(n for n,c in m['cells'].items() if 'latch' in metadata[c['type']]);result=[]
 for selected in [None,*latches]:
  root=work/('all_transparent' if selected is None else 'held_'+selected);root.mkdir();starts={};ends={};endrows=[];instances=[];caps=collections.defaultdict(float);netloads=collections.defaultdict(list);kept_latches=[]
  def start(bit,origin):
   if bit in starts:raise ValueError('duplicate start')
   starts[bit]={'port':'s'+str(bit),'origin':origin}
  def end(bit,origin,cap):
   if bit not in ends:ends[bit]={'port':'e'+str(len(ends)),'bit':bit,'load_pf':0.,'load_rise_pf':0.,'load_fall_pf':0.}
   cap=cap if isinstance(cap,dict) else {'nominal':cap,'rise':cap,'fall':cap}
   ends[bit]['load_pf']+=cap['nominal'];ends[bit]['load_rise_pf']+=cap['rise'];ends[bit]['load_fall_pf']+=cap['fall'];endrows.append({'bit':bit,'port':ends[bit]['port'],'origin':origin,'added_load_pf':cap['nominal'],'added_rise_pf':cap['rise'],'added_fall_pf':cap['fall']})
  for n,p in m['ports'].items():
   for i,bit in enumerate(p['bits']):
    if p['direction']=='input':start(bit,'PI/'+n+'/'+str(i))
    else:end(bit,'PO/'+n+'/'+str(i),output_load)
  view_edges=collections.defaultdict(set)
  for n,c in m['cells'].items():
   meta=metadata[c['type']];cut='ff' in meta or n==selected
   for pin,d in c['port_directions'].items():
    bit=c['connections'][pin][0]
    if d=='input':
     info=meta['pins'][pin];cap={k:float(info.get((k+'_capacitance') if k!='nominal' else 'capacitance',info['capacitance']))*.001 for k in ['nominal','rise','fall']}
     netloads[bit].append({'cell':n,'pin':pin,'cap_pf':cap['nominal'],'rise_pf':cap['rise'],'fall_pf':cap['fall'],'mode':'endpoint' if cut else 'real_pin'})
     if cut or 'latch' in meta:end(bit,n+'/'+pin,cap if cut else 0.)
    elif cut:start(bit,n+'/'+pin)
   if cut:continue
   typ=clone_name(c['type']) if 'latch' in meta else c['type'];instances.append({'name':n,'type':typ,'source_type':c['type'],'connections':c['connections']})
   if 'latch' in meta:kept_latches.append(n)
   for p,d in c['port_directions'].items():
    if d=='input':
     v=c['connections'][p][0]
     if isinstance(v,int):
      for op,od in c['port_directions'].items():
       if od=='output':view_edges[v].add(c['connections'][op][0])
  reachable=set(starts);todo=list(starts)
  for v in todo:
   for dst in view_edges.get(v,[]):
    if dst not in reachable:reachable.add(dst);todo.append(dst)
  for row in ends.values():row['expected_active']=row['bit'] in reachable;row['phase_inactive_or_literal']=not row['expected_active']
  wire=lambda v:'n'+str(v) if isinstance(v,int) else "1'b"+v
  allbits={v for c in m['cells'].values() for vs in c['connections'].values() for v in vs if isinstance(v,int)}|{v for p in m['ports'].values() for v in p['bits'] if isinstance(v,int)}
  ports=[r['port'] for r in starts.values()]+[r['port'] for r in ends.values()];out=['module view('+','.join(ports)+');']
  out+=['input '+r['port']+';' for r in starts.values()];out+=['output '+r['port']+';' for r in ends.values()];out+=['wire '+wire(v)+';' for v in sorted(allbits)]
  out+=['assign '+wire(v)+'='+r['port']+';' for v,r in starts.items()];out+=['assign '+r['port']+'='+wire(v)+';' for v,r in ends.items()]
  for c in instances:out.append(c['type']+' '+c['name']+'('+','.join('.'+p+'('+wire(v[0])+')' for p,v in c['connections'].items())+');')
  out.append('endmodule');(root/'view.v').write_text('\n'.join(out)+'\n')
  ledger={'selected_held_latch':selected,'starts':starts,'endpoint_groups':list(ends.values()),'endpoints':endrows,'kept_latches':kept_latches,'instances':instances,'original_sink_caps':{str(k):v for k,v in netloads.items()},'output_load_pf':output_load,'all_latch_input_loads_retained':True};save(root/'ledger.json',ledger);result.append({'name':root.name,'root':str(root),'ledger':ledger})
 if {r['ledger']['selected_held_latch'] for r in result}!={None,*latches}:raise ValueError('incomplete held/all-transparent view set')
 return result

def verify_contract(m,metadata,views,clone_proof,derived_lib):
 if sha(derived_lib)!=clone_proof['derived_sha256']:raise ValueError('derived table/library tampered')
 latches={n for n,c in m['cells'].items() if 'latch' in metadata[c['type']]};selected=[v['ledger']['selected_held_latch'] for v in views]
 if len(selected)!=len(latches)+1 or set(selected)!={None,*latches}:raise ValueError('missing/duplicate analysis view')
 for view in views:
  led=view['ledger'];cut=led['selected_held_latch']
  if set(led['kept_latches'])!=latches-({cut} if cut else set()):raise ValueError('latch cut silently lost transparency')
  actual_caps=collections.Counter((r['cell'],r['pin'],r['cap_pf']) for rs in led['original_sink_caps'].values() for r in rs)
  expected_caps=collections.Counter((n,p,float(metadata[c['type']]['pins'][p]['capacitance'])*.001) for n,c in m['cells'].items() for p,d in c['port_directions'].items() if d=='input')
  if actual_caps!=expected_caps:raise ValueError('original pin load omitted or changed')
  for n,c in m['cells'].items():
   if 'latch' in metadata[c['type']]:
    for pin in ['D',('GN' if c['type'].startswith('DLL') else 'G')]:
     if not any(r['origin']==n+'/'+pin for r in led['endpoints']):raise ValueError('latch arrival endpoint missing')
 return True

def strict_verify(m,metadata,views,proof,derived,original):
 import tempfile,math
 from . import actual_reader
 for view in views:actual_reader.boundaries(m,metadata,view)
 verify_contract(m,metadata,views,proof,derived)
 if sha(original)!=proof['source_sha256']:raise ValueError('source library changed')
 with tempfile.TemporaryDirectory(prefix='clone-proof-',dir=Path(derived).parent) as td:
  expected=Path(td)/'derived.lib';clone_library(original,expected,Path(td)/'proof.json')
  if expected.read_bytes()!=Path(derived).read_bytes():raise ValueError('clone arc/table/metadata projection differs')
 for view in views:
  led=view['ledger'];cut=led['selected_held_latch'];required=[];instances={}
  for n,p in m['ports'].items():
   if p['direction']=='output':required += [('PO/'+n+'/'+str(i),bit,led['output_load_pf'],led['output_load_pf'],led['output_load_pf']) for i,bit in enumerate(p['bits'])]
  for n,c in m['cells'].items():
   meta=metadata[c['type']];iscut='ff' in meta or n==cut
   if not iscut:instances[n]={'name':n,'type':clone_name(c['type']) if 'latch' in meta else c['type'],'source_type':c['type'],'connections':c['connections']}
   for p,d in c['port_directions'].items():
    if d=='input' and (iscut or 'latch' in meta):
     info=meta['pins'][p];caps=[float(info.get(k,info['capacitance']))*.001 if iscut else 0. for k in ['capacitance','rise_capacitance','fall_capacitance']];required.append((n+'/'+p,c['connections'][p][0],*caps))
  got=collections.Counter((r['origin'],r['bit'],r['added_load_pf'],r['added_rise_pf'],r['added_fall_pf']) for r in led['endpoints'])
  if got!=collections.Counter(required):raise ValueError('endpoint/cut physical load omitted')
  if {r['name']:r for r in led['instances']}!=instances:raise ValueError('combinational/latch instance projection changed')
  for group in led['endpoint_groups']:
   for pos,key in [(2,'load_pf'),(3,'load_rise_pf'),(4,'load_fall_pf')]:
    wanted=sum(r[pos] for r in required if r[1]==group['bit'])
    if not math.isclose(group[key],wanted,rel_tol=1e-12,abs_tol=1e-15):raise ValueError('endpoint group applied load differs')
 return True

def tcl_for_view(view,library,core_slew=.05,primary_slew=.05,native_control=False):
 led=view['ledger'];root=Path(view['root']);active=[r['port'] for r in led['endpoint_groups'] if r['expected_active']]
 # Preserve the original first-match lookup and existential DLL test.
 first_instance={}
 for instance in led['instances']:first_instance.setdefault(instance['name'],instance)
 negative_latches={i['name'] for i in led['instances'] if i['source_type'].startswith('DLL')}
 active_bits={r['bit'] for r in led['endpoint_groups'] if r['expected_active']}
 lines=[f'read_liberty {{{library}}}','read_verilog view.v','link_design view','set_cmd_units -time ns -capacitance pF','set_max_delay 1 -from [all_inputs] -to [all_outputs]',f'set_input_transition {core_slew} [all_inputs]']
 for bit,r in led['starts'].items():
  if r['origin'].startswith('PI/'):lines.append(f'set_input_transition {primary_slew} [get_ports {r["port"]}]')
 for r in led['endpoint_groups']:
  lines.append('set_load -rise '+repr(r['load_rise_pf'])+' [get_ports '+r['port']+']');lines.append('set_load -fall '+repr(r['load_fall_pf'])+' [get_ports '+r['port']+']')
 lines+=['set f [open observations.tsv w]','set coverage [check_setup -verbose -unconstrained_endpoints -loops]','puts $f "coverage\t$coverage"','set paths [find_timing_paths -to [all_outputs] -path_delay max -group_path_count [llength [all_outputs]] -endpoint_path_count 1 -unique_paths_to_endpoint]','foreach p $paths {','set points [get_property $p points]','set delta [expr {[get_property [lindex $points end] arrival]-[get_property [lindex $points 0] arrival]}]','puts $f "slew\t[get_full_name [get_property $p endpoint]]\t[get_property [get_property [lindex $points end] pin] slew_max_rise]\t[get_property [get_property [lindex $points end] pin] slew_max_fall]"','set pointnames {}','foreach pt $points {lappend pointnames [get_full_name [get_property $pt pin]]}','puts $f "path\t[get_full_name [get_property $p endpoint]]\t$delta\t[get_full_name [get_property $p startpoint]]\t[join $pointnames ,]"','}']
 for n in led['kept_latches']:
  for p in ['D',('GN' if n in negative_latches else 'G')]:
   lines += [f'set edges [get_timing_edges -from [get_pins {n}/{p}] -to [get_pins {n}/Q]]','foreach e $edges {','foreach arc [$e timing_arcs] {',f'puts $f "arc\t{n}\t{p}\t[$e role]\t[$arc from_edge]\t[$arc to_edge]\t[get_property $e delay_max_rise]\t[get_property $e delay_max_fall]"','}','}',f'puts "DCALC_BEGIN {n} {p}"',f'report_dcalc -from [get_pins {n}/{p}] -to [get_pins {n}/Q] -max -digits 9',f'puts "DCALC_END {n} {p}"']
   if n in first_instance:active_pin=first_instance[n]['connections'][p][0] in active_bits
   else:
    # Preserve the original empty-list and generator failure behavior if a
    # malformed private ledger reaches this otherwise validated renderer.
    active_pin=any(x['bit']==next(i for i in led['instances'] if i['name']==n)['connections'][p][0] and x['expected_active'] for x in led['endpoint_groups'])
   if active_pin:
    lines += [f'set witness [find_timing_paths -through [get_pins {n}/{p}] -through [get_pins {n}/Q] -to [all_outputs] -path_delay max -group_path_count 1]', 'foreach wp $witness {','set ns {}','foreach pt [get_property $wp points] {lappend ns [get_full_name [get_property $pt pin]]}',f'puts $f "witness\t{n}\t{p}\t[join $ns ,]"','}']
 lines+=['close $f','report_checks -path_delay max -group_path_count 8 -endpoint_path_count 1 -digits 9']
 (root/'measure.tcl').write_text('if {[catch {\n'+'\n'.join(lines)+'\n} err]} {puts stderr "TINY_ERROR: $err";exit 2}\nexit\n')
 return active
