"""Original Liberty native single-cell report_dcalc comparisons, never clocks.
The reference query uses precisely the clone-reported propagated input slew and
actual output net load; it does not ask a sequential-latch search for a whole
chain path or compare its unpropagated downstream zero slew.
"""
from pathlib import Path
import json,re,math,hashlib

def num(x,positive=False):
 v=float(x)
 if not math.isfinite(v) or (v<=0 if positive else v<0):raise ValueError('invalid actual model numeric value')
 return v

def parse(log,tagged=True):
 sections=re.findall(r'DCALC_BEGIN (\S+) (\S+)\n(.*?)DCALC_END \1 \2',log,re.S) if tagged else [('ref','both',log)];records=[]
 for cell,pin,body in sections:
  matches=list(re.finditer(r'(?m)^(\w+) ([\^v]) -> (\w+) ([\^v])\s*$',body))
  for i,m in enumerate(matches):
   block=body[m.end():matches[i+1].start() if i+1<len(matches) else len(body)];data={}
   for key,pattern in [('input_slew_ns',r'input_net_transition = (\S+)'),('load_ff',r'total_output_net_capacitance = (\S+)'),('delay_ns',r'(?m)^Delay = (\S+)'),('slew_ns',r'(?m)^Slew = (\S+)')]:
    values=[num(x,key in ['delay_ns','slew_ns']) for x in re.findall(pattern,block)]
    if not values or max(values)-min(values)>1e-9:raise ValueError('missing/ambiguous original model record '+key)
    data[key]=values[0]
   data.update(cell=cell,pin=m[1],source_edge={'^':'rise','v':'fall'}[m[2]],output=m[3],dest_edge={'^':'rise','v':'fall'}[m[4]]);records.append(data)
 if not records:raise ValueError('actual dcalc record missing')
 return records

def reference(records,typ,library,root,run,cache):
 # Query only the four real source arcs for one actual latch instance.
 expected={('D','rise','rise'),('D','fall','fall')};gate='GN' if typ.startswith('DLL') else 'G';edge='fall' if gate=='GN' else 'rise';expected|={(gate,edge,'rise'),(gate,edge,'fall')}
 keyed={(r['pin'],r['source_edge'],r['dest_edge']):r for r in records}
 if len(records)!=4 or set(keyed)!=expected:raise ValueError('clone dcalc source transition mismatch')
 slews={};loads={}
 for r in records:
  key=(r['pin'],r['source_edge'])
  if key in slews and abs(slews[key]-r['input_slew_ns'])>1e-9:raise ValueError('source slew inconsistent')
  slews[key]=r['input_slew_ns'];dest=r['dest_edge']
  if dest in loads and abs(loads[dest]-r['load_ff'])>1e-6:raise ValueError('actual load inconsistent across source arcs')
  loads[dest]=r['load_ff']
 definition={'type':typ,'slews':{p+'/'+e:v for (p,e),v in slews.items()},'loads_ff':loads,'no_clock':True};key=hashlib.sha256(json.dumps(definition,sort_keys=True).encode()).hexdigest()
 if key not in cache:
  directory=Path(root)/key[:16];directory.mkdir();(directory/'query.json').write_text(json.dumps(definition,indent=2,sort_keys=True)+'\n');(directory/'view.v').write_text('module view(input d,input g,output q);'+typ+' L(.D(d),.'+gate+'(g),.Q(q));endmodule\n')
  lines=[f'read_liberty {{{library}}}','read_verilog view.v','link_design view','set_cmd_units -time ns -capacitance pF','set_max_delay 1 -from [all_inputs] -to [all_outputs]']
  for pin,port in [('D','d'),(gate,'g')]:
   for rf in ['rise','fall']:lines.append(f'set_input_transition -{rf} {slews.get((pin,rf),.05)!r} [get_ports {port}]')
  for rf in ['rise','fall']:lines.append(f'set_load -{rf} {loads[rf]/1000!r} [get_ports q]')
  lines += ['set ignored [find_timing_paths -to [all_outputs] -path_delay max -group_path_count 1]',f'report_dcalc -from [get_pins L/D] -to [get_pins L/Q] -max -digits 9',f'report_dcalc -from [get_pins L/{gate}] -to [get_pins L/Q] -max -digits 9']
  (directory/'measure.tcl').write_text('if {[catch {\n'+'\n'.join(lines)+'\n} err]} {puts stderr "TINY_ERROR: $err";exit 2}\nexit\n');raw=run(directory);out=parse(raw,False);mapped={(r['pin'],r['source_edge'],r['dest_edge']):r for r in out}
  if len(out)!=4 or set(mapped)!=expected:raise ValueError('original query exact transitions missing')
  cache[key]={'root':str(directory),'records':mapped}
 answer=cache[key];comparisons=[]
 for ident,a in keyed.items():
  z=answer['records'][ident]
  for field in ['input_slew_ns','load_ff','delay_ns','slew_ns']:
   tol=1e-6 if field=='load_ff' else 1e-7
   if abs(a[field]-z[field])>tol:raise ValueError('original/clone actual model mismatch '+repr((ident,field,a[field],z[field])))
  comparisons.append({'transition':ident,'clone':a,'original':z})
 return {'original_query':answer['root'],'definition':definition,'comparisons':comparisons,'scope':'Original native single-cell model calculation with exact propagated slew/load; not original whole-latch-chain path coverage and no clock invented.'}
