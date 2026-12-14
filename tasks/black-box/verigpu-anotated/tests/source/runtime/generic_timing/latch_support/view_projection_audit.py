"""Exact trusted timing-view AST and rise/fall constraint projection audit."""
from pathlib import Path
import hashlib,re,collections,math
from . import structural_verilog as syntax
SYNTAX=Path(syntax.__file__)
def ref(p):
 with Path(p).open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(p),'sha256':h}

def wire(v):return ('name','n'+str(v)) if isinstance(v,int) else ('number',"1'b"+v)

def check(led,text,tcl):
 parsed=syntax.Parser(text,'analysis-view').modules()
 if len(parsed)!=1 or parsed[0]['name']!='view':raise ValueError('wrong view module')
 m=parsed[0];starts=led['starts'];ends=led['endpoint_groups'];expected_ports={r['port'] for r in starts.values()}|{r['port'] for r in ends}
 if m['ports']!=expected_ports or m['parameters']:raise ValueError('view ports/parameters differ')
 actual_dirs=collections.Counter(re.findall(r'(?m)^(input|output) (\w+);$',text));expected_dirs=collections.Counter([('input',r['port']) for r in starts.values()]+[('output',r['port']) for r in ends])
 if actual_dirs!=expected_dirs:raise ValueError('start/endpoint direction differs')
 instances=[{'type':i['type'],'name':i['name'],'parameters':[],'named_ports':list(i['connections']),'positional_port_count':0} for i in led['instances']]
 if m['instances']!=instances:raise ValueError('actual rendered instance/type/pins differ from ledger')
 expressions=[]
 for bit,r in starts.items():expressions.extend([(wire(int(bit)),True),(('name',r['port']),False)])
 for r in ends:expressions.extend([(('name',r['port']),True),(wire(r['bit']),False)])
 for instance in led['instances']:
  for pin,values in instance['connections'].items():expressions.append((wire(values[0]),False))
 if m['connections']!=expressions:raise ValueError('actual aliases/instance connections differ')
 loads=re.findall(r'(?m)^set_load -(rise|fall) (\S+) \[get_ports (\w+)\]$',tcl)
 if len(loads)!=2*len(ends) or len(loads)!=len(re.findall(r'(?m)^set_load\b',tcl)):raise ValueError('load command count differs')
 expected={(rf,r['port']):r['load_'+rf+'_pf'] for r in ends for rf in ['rise','fall']};seen=set()
 for rf,val,port in loads:
  v=float(val);key=(rf,port)
  if not math.isfinite(v) or v<0 or key not in expected or key in seen or not math.isclose(v,expected[key],rel_tol=1e-12,abs_tol=1e-15):raise ValueError('actual native set_load differs from exact RF caps')
  seen.add(key)
 if re.search(r'(?m)^\s*(create_clock|create_generated_clock|set_disable_timing|set_false_path)\b',tcl):raise ValueError('unexpected clock/cut constraint')
 return {'instances':len(instances),'port_count':len(expected_ports),'load_commands':len(loads),'connections_and_aliases':len(expressions),'no_periodic_G_or_false_path':True}
