"""Timing-only structural instance expansion of already mapped fixed-cell JSON.
No RTL, synthesis, optimization, state substitution or physical graph mutation.
"""
from collections import Counter
import copy

def expand(document,top,metadata,expected_cells):
 modules=document['modules'];parents={'0':'0','1':'1'};leaves=[];aliases=[];bindings=[];used=[]
 def find(x):
  if x not in parents:parents[x]=x
  root=x
  while parents[root]!=root:root=parents[root]
  while parents[x]!=x:old=parents[x];parents[x]=root;x=old
  return root
 def union(a,b):
  a=find(a);b=find(b)
  if a==b:return
  if a in ('0','1') and b in ('0','1'):raise ValueError('conflicting structural constants across port alias')
  if b in ('0','1'):a,b=b,a
  parents[b]=a
 def key(path,bit):
  if isinstance(bit,int):return find((path,bit))
  if bit in ('0','1'):return bit
  raise ValueError('unknown signal constant in mapped hierarchy')
 def visit(name,path,stack):
  if name not in modules:raise ValueError('unknown hierarchy module')
  if name in stack:raise ValueError('recursive module hierarchy')
  if len(stack)>=256:raise ValueError('hierarchy depth unsupported')
  m=modules[name];attrs=m.get('attributes',{})
  flags=[attrs.get(k,0) for k in ['blackbox','whitebox']]
  for flag in flags:
   if isinstance(flag,(bool,int)):active=bool(flag)
   elif isinstance(flag,str) and set(flag)<={'0','1'} and flag:active=bool(int(flag,2))
   else:raise ValueError('invalid module blackbox flag')
   if active:raise ValueError('blackbox/whitebox module in timing input')
  if m.get('memories') or m.get('processes'):raise ValueError('unmapped memory/process in timing hierarchy')
  used.append({'path':list(path),'module':name})
  ports={p:[key(path,v) for v in d['bits']] for p,d in m['ports'].items()}
  for net,desc in m.get('netnames',{}).items():aliases.append((path,net,copy.deepcopy(desc),[key(path,v) for v in desc['bits']]))
  for n,c in sorted(m.get('cells',{}).items()):
   conns={p:[key(path,v) for v in values] for p,values in c['connections'].items()}
   if c['type'] in metadata:leaves.append((path,n,copy.deepcopy(c),conns));continue
   if c['type'] not in modules:raise ValueError('unknown fixed-library leaf '+c['type'])
   if c.get('parameters'):raise ValueError('unresolved structural hierarchy instance parameters')
   child=visit(c['type'],path+(n,),stack+(name,))
   if set(conns)-set(child):raise ValueError('unknown module port')
   for p,bits in child.items():
    actual=conns.get(p,[])
    if not actual:continue
    if len(actual)!=len(bits):raise ValueError('hierarchy port width mismatch')
    for a,z in zip(actual,bits):union(a,z);bindings.append({'parent_instance_path':list(path+(n,)),'port':p,'parent':repr(a),'child':repr(z)})
  return ports
 rootports=visit(top,(),())
 ids={};nextbit=2
 def mapped(x):
  nonlocal nextbit
  root=find(x)
  if root in ('0','1'):return root
  if root not in ids:ids[root]=nextbit;nextbit+=1
  return ids[root]
 flat={'attributes':{},'ports':{},'cells':{},'netnames':{}};origins={}
 for p,desc in modules[top]['ports'].items():flat['ports'][p]={**copy.deepcopy(desc),'bits':[mapped(v) for v in rootports[p]]}
 for index,(path,n,c,conns) in enumerate(leaves):
  name='__latch_leaf_'+str(index);c['connections']={p:[mapped(v) for v in vs] for p,vs in conns.items()};flat['cells'][name]=c;origins[name]={'instance_path':list(path+(n,)),'type':c['type']}
 for i,(path,n,desc,bits) in enumerate(aliases):desc['bits']=[mapped(v) for v in bits];flat['netnames']['__latch_alias_'+str(i)]=desc
 counts=Counter(c['type'] for c in flat['cells'].values())
 if counts!=Counter(expected_cells):raise ValueError('expanded fixed-leaf multiplicities disagree with physical graph')
 proof={'format':'chip-latch-timing-structural-expansion-v1','top':top,'modules_instantiated':used,'expanded_leaf_counts':dict(sorted(counts.items())),'leaf_origins':origins,'explicit_port_alias_bindings':bindings,'wire_equivalence':[{'source_path':list(k[0]),'source_bit':k[1],'flat_bit':mapped(k)} for k in list(parents) if isinstance(k,tuple)],'source_net_attributes_preserved_per_instance':True,'all_state_instances_separate_except_explicit_wires':True,'fixed_leaf_cells_parameters_pins_clocks_constants_preserved':True,'no_logic_optimization_or_mapping':True,'physical_source_graph_unchanged':True}
 return flat,proof
