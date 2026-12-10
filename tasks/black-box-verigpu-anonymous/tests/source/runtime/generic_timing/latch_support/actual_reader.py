"""Independent strict boundary/reachability/raw STA reader; no EDA or graph edits."""
import collections,math

def require(ok,reason):
 if not ok:raise ValueError(reason)
def finite(text,positive=False):
 x=float(text);require(math.isfinite(x) and (x>0 if positive else x>=0),'non-finite/negative or missing-positive STA value');return x

def boundaries(module,metadata,view):
 led=view['ledger'];cut=led['selected_held_latch'];starts={};edges=collections.defaultdict(set);pinbits={};portbits={}
 for name,p in module['ports'].items():
  if p['direction']=='input':
   for i,bit in enumerate(p['bits']):
    require(bit not in starts,'duplicate PI start');starts[bit]={'port':'s'+str(bit),'origin':'PI/'+name+'/'+str(i)}
 for name,cell in module['cells'].items():
  iscut='ff' in metadata[cell['type']] or name==cut
  for pin,direction in cell['port_directions'].items():
   bit=cell['connections'][pin][0]
   if iscut and direction=='output':
    require(bit not in starts,'duplicate sequential output start');starts[bit]={'port':'s'+str(bit),'origin':name+'/'+pin}
   if not iscut:pinbits[name+'/'+pin]=bit
  if not iscut:
   for pin,direction in cell['port_directions'].items():
    if direction=='input':
     bit=cell['connections'][pin][0]
     if isinstance(bit,int):
      for out,od in cell['port_directions'].items():
       if od=='output':edges[bit].add(cell['connections'][out][0])
 require(led['starts']==starts,'exact PI/FF/selected-held-Q starts mismatch')
 reachable=set(starts);queue=list(starts)
 for bit in queue:
  for nxt in edges.get(bit,[]):
   if nxt not in reachable:reachable.add(nxt);queue.append(nxt)
 for group in led['endpoint_groups']:require(group['expected_active']==(group['bit'] in reachable),'expected_active reachability forged')
 for bit,row in starts.items():portbits[row['port']]=bit
 for row in led['endpoint_groups']:
  require(row['port'] not in portbits,'duplicate virtual boundary name');portbits[row['port']]=row['bit']
 return starts,reachable,{**pinbits,**portbits}

def read(module,metadata,view,rows):
 starts,reach,pinbits=boundaries(module,metadata,view);led=view['ledger'];ends={r['port']:r for r in led['endpoint_groups']};snames={r['port'] for r in starts.values()};active={n for n,r in ends.items() if r['expected_active']};seen={};cover=[];witness=[];slews={}
 def trace(text):
  points=text.split(',');require(points[0] in snames,'actual path unknown start');require(points[-1] in ends,'actual path unknown endpoint')
  for p in points:require(p in pinbits,'actual path unknown pin '+p)
  for a,b in zip(points,points[1:]):
   if pinbits[a]==pinbits[b]:continue
   require('/' in a and '/' in b,'invalid actual boundary/wire jump');ca,pa=a.rsplit('/',1);cb,pb=b.rsplit('/',1);require(ca==cb,'actual path jumps between unrelated nets/cells')
   cell=module['cells'][ca];require(cell['port_directions'][pa]=='input' and cell['port_directions'][pb]=='output','invalid input/output cell arc')
   if 'latch' in metadata[cell['type']]:require(pa in ['D','G','GN'] and pb=='Q','unsupported latch transition')
  return points
 for row in rows:
  if row[0]=='coverage':require(len(row)==2 and row[1] in ['0','1'],'bad coverage flag');cover.append(row[1])
  elif row[0]=='path':
   require(len(row)==5,'bad path row');name=row[1];require(name in active and name not in seen,'unexpected/duplicate/inactive endpoint path');value=finite(row[2]);pts=trace(row[4]);require(row[3] in snames and pts[0]==row[3] and pts[-1]==name,'actual path start/end identity differs');seen[name]={'delay_ns':value,'start':row[3],'points':row[4]}
  elif row[0]=='native_cell':
   require(len(row)==3 and row[2].isdigit() and int(row[2])>0,'bad native view cell count')
  elif row[0]=='slew':
   require(len(row)==4 and row[1] in active and row[1] not in slews,'bad/duplicate slew endpoint');slews[row[1]]=[finite(row[2]),finite(row[3])]
  elif row[0]=='witness':
   require(len(row)==4,'bad witness');pts=trace(row[3]);require(row[1]+'/'+row[2] in pts and row[1]+'/Q' in pts,'through-latch witness missing pins');witness.append(row)
  elif row[0]=='arc':
   require(len(row)==8,'bad arc row');finite(row[6]);finite(row[7])
  else:raise ValueError('unknown raw observation row')
 require(len(cover)==1,'missing/duplicate native coverage check');require(set(seen)==active and set(slews)==active,'actual endpoint/slew coverage differs from exact reachability')
 inactive=set(ends)-active
 # A view with no source path to an endpoint is not assigned a zero delay.
 # Its endpoint is retained in the union and must be observed in another view.
 if cover[0]=='0':require(bool(inactive),'unexplained native unconstrained endpoint')
 return {'paths':seen,'active_endpoint_count':len(active),'phase_inactive_endpoints':sorted(inactive),'native_coverage_flag':cover[0],'start_count':len(starts),'actual_starts_used':sorted({x['start'] for x in seen.values()}),'witnesses':witness,'endpoint_slews_ns':slews,'phase_inactive_is_not_a_zero_measurement':True}
