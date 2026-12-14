#!/usr/bin/env python3
"""Private complete model-terminal/external-port conductor partition oracle.
INPUT_DIRECTORY NEW_PROOF_JSON; immutable native pre_rc.ext/layout_f.ext/.res.ext.
No model, capacitor, or guessed name-prefix may union conductor components.
Retired well roots are identified conditionally by unique complete ownership,
not by claiming generated PW 'space' labels are physical contacts.
"""
from pathlib import Path
import argparse,collections,decimal,hashlib,json,re,shlex
TOK=re.compile(r'"(?:[^"\\]|\\.)*"|\S+')
TYPE={'p':'poly','poly':'poly','ndif':'ndiff','pdif':'pdiff','li':'locali','localli':'locali','m1':'metal1','m2':'metal2','m3':'metal3','m4':'metal4','m5':'metal5','nw':'nwell','pw':'pwell','dnw':'dnwell'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
class DSU:
 def __init__(self):self.p={}
 def find(self,n):
  self.p.setdefault(n,n)
  while n!=self.p[n]:self.p[n]=self.p[self.p[n]];n=self.p[n]
  return n
 def union(self,a,b):self.p[self.find(a)]=self.find(b)
def devices(p):
 result={}
 for num,l in enumerate(p.read_text().splitlines(),1):
  if l.startswith('fet '):raise ValueError('Legacy fet grammar not calibrated')
  if not l.startswith('device '):continue
  t=TOK.findall(l);i=7
  while i<len(t) and not t[i].startswith('"'):i+=1
  rest=t[i:];bulk=None
  if len(rest)%3==1:bulk=shlex.split(rest[0])[0];rest=rest[1:]
  if bulk=='None':bulk=None
  if len(rest)%3:raise ValueError('Native triplet grammar unsupported '+str((p,num)))
  key=tuple(t[:i]);identity=tuple(t[:7])
  if identity in result:raise ValueError('Ambiguous physical class/model/bbox identity '+str(identity))
  result[identity]=dict(parameters=list(key[7:]),bulk=bulk,terminals=[shlex.split(rest[j])[0] for j in range(0,len(rest),3)],line=num)
 return result
def read_ports(p):
 result=[]
 for l in p.read_text().splitlines():
  t=shlex.split(l)
  if t and t[0]=='port':result.append(tuple(t[1:]))
 # Multiple real contacts may repeat one port name/index. Keep every
 # physical declaration and its multiplicity; do not collapse the contacts.
 return sorted(result)
def native_equivs(p,dsu):
 count=0
 for l in p.read_text().splitlines():
  t=shlex.split(l)
  if t and t[0]=='equiv':
   if len(t)!=3:raise ValueError('Unsupported equiv declaration '+l)
   dsu.union(t[1],t[2]);count+=1
 return count
def physical_label_aliases(d):
 # Optional declarations are used only if original extracted coordinates,
 # material type, explicit force command and actual final rlabel agree.
 required=[d/'pre_rc.ext',d/'layout_f.mag',d/'pex.log']
 if not all(p.is_file() for p in required):return {},{'reason':'MAG/log unavailable; no force-label aliases inferred'}
 nodes={}
 for l in required[0].read_text().splitlines():
  t=shlex.split(l)
  if t and t[0] in ['node','substrate']:nodes[t[1]]=(t[6],int(t[4]),int(t[5]))
 labels=[]
 for l in required[1].read_text().splitlines():
  t=shlex.split(l)
  if t and t[0]=='rlabel':
   off=3 if t[2]=='s' else 2;labels.append((t[1],*[int(v) for v in t[off:off+4]],t[off+5]))
 forces=set()
 for l in required[2].read_text().splitlines():
  m=re.fullmatch(r'PEX_PHYSICAL_FORCE \{([^}]+)\} (\S+) (-?\d+) (-?\d+)',l)
  if m:forces.add((m[1],m[2],int(m[3]),int(m[4])))
 aliases={};unproved={}
 for old,(typ,x,y) in nodes.items():
  if not old.endswith('#'):continue
  new=old[:-1]
  if (new,typ,x,y) not in forces:continue
  landing=[z for z in labels if z[-1]==new and z[0]==TYPE.get(typ,typ) and z[1]<=x<=z[3] and z[2]<=y<=z[4]]
  if new not in nodes and landing:aliases[old]=dict(new=new,type=typ,coordinate=[x,y],matched_rlabels=landing)
  else:unproved[old]=dict(attempted_name=new,type=typ,coordinate=[x,y],reason='No exact physical same-material label landing, or distinct preexisting node collision. No alias union.')
 return aliases,unproved
def slots(identity,row):
 result=[]
 if row['bulk'] is not None:result.append(('B',row['bulk']))
 # Resistor gate/body recognition nodes are Pi-model extraction markers,
 # not an additional SPICE model terminal. Numeric/model R never union nets.
 start=1 if identity[1] in ['devres','rsubckt'] else 0
 for j in range(start,len(row['terminals'])):result.append(('T'+str(j),row['terminals'][j]))
 return result
def audit(directory):
 d=Path(directory);files=[d/'pre_rc.ext',d/'layout_f.ext',d/'layout_f.res.ext'];files += [p for p in [d/'layout_f.mag',d/'pex.log'] if p.is_file()];before={p.name:sha(p) for p in files}
 pre=devices(files[0]);post=devices(files[1]);overlay=devices(files[2]);ports=read_ports(files[0]);postports=read_ports(files[1]);violations=[]
 if pre.keys()!=post.keys():raise ValueError('Pre/post physical model identity inventory changed')
 for k in pre:
  if pre[k]['parameters']!=post[k]['parameters']:raise ValueError('Original device parameters changed '+str(k))
 if ports!=postports:raise ValueError('External port index/location/material declaration changed')
 old_dsu=DSU();new_dsu=DSU();eq_pre=native_equivs(files[0],old_dsu);eq_post=native_equivs(files[1],new_dsu)+native_equivs(files[2],new_dsu);wire_R=0
 for l in files[2].read_text().splitlines():
  t=shlex.split(l)
  if t and t[0]=='resist':
   if len(t)!=4:raise ValueError('Unsupported native wire R '+l)
   v=decimal.Decimal(t[3])
   if not v.is_finite() or v<0:raise ValueError('Invalid physical wire R '+l)
   new_dsu.union(t[1],t[2]);wire_R+=1
 aliases,unproved=physical_label_aliases(d)
 for name,a in aliases.items():new_dsu.union(name,a['new'])
 final=post.copy()
 for k,row in overlay.items():
  if k not in pre:raise ValueError('Unknown model overlay physical identity '+str(k))
  # Overlay intentionally does not repeat original l=/w= parameters.
  final[k]=row
 old=collections.defaultdict(list);new=collections.defaultdict(list)
 for k,row in pre.items():
  a=slots(k,row);b=slots(k,final[k])
  if [s for s,n in a]!=[s for s,n in b]:raise ValueError('Device terminal role count changed '+str(k))
  identity='|'.join(k)
  for (role,node),(newrole,newnode) in zip(a,b):old[old_dsu.find(node)].append(identity+'|'+role);new[new_dsu.find(newnode)].append(identity+'|'+role)
 for declaration in ports:
  name=declaration[0];token='PORT|'+ '|'.join(declaration)
  old[old_dsu.find(name)].append(token);new[new_dsu.find(name)].append(token)
 a=collections.Counter(tuple(sorted(v)) for v in old.values());b=collections.Counter(tuple(sorted(v)) for v in new.values());missing=a-b;added=b-a
 old_by_sig={tuple(sorted(v)):n for n,v in old.items()};new_by_sig={tuple(sorted(v)):n for n,v in new.items()};ownership={n:dict(mesh_component=new_by_sig[s],complete_model_and_port_slots=list(s)) for s,n in old_by_sig.items() if s in new_by_sig and a[s]==b[s]==1}
 if {p.name:sha(p) for p in files}!=before:raise RuntimeError('Input changed during verification')
 return dict(status='passed' if a==b else 'failed',protocol='full-native-model-terminal-and-real-port-partitions-v1',model_count=len(pre),port_count=len({row[0] for row in ports}),physical_port_declarations=len(ports),old_conductor_groups=sum(a.values()),new_conductor_groups=sum(b.values()),all_model_physical_identities_and_original_parameters_preserved=True,all_external_port_index_location_material_declarations_preserved=True,roles_policy='Exact ordered native terminal slots. Unexpected S/D permutations rejected, not guessed; classify by actual PDK symmetry before any future extension.',numeric_wire_resistors=wire_R,pre_equiv_declarations=eq_pre,post_equiv_declarations=eq_post,no_model_or_C_union=True,no_name_prefix_alias_inference=True,proven_physical_label_aliases=aliases,unproved_generated_labels_NOT_aliases=unproved,missing_partitions=[dict(count=n,slots=list(k)) for k,n in missing.items()],added_partitions=[dict(count=n,slots=list(k)) for k,n in added.items()],unique_ownership_mapping=ownership,old_port_partitions={name:old[old_dsu.find(name)] for name in sorted({row[0] for row in ports})},new_port_partitions={name:new[new_dsu.find(name)] for name in sorted({row[0] for row in ports})},conditional_well_mapping_limit='Unique complete model+port ownership provides electrical identity of retired lumped well roots and native numeric mesh. It does not turn space labels into physical contacts and does not prove manufacturability, capacitance distribution, or geometric well coverage by itself.',source_directory=str(d),source_sha256=before,helper_sha256=sha(Path(__file__)))
if __name__=='__main__':
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('frozen_input_directory');ap.add_argument('new_proof_json',type=Path);args=ap.parse_args()
 if args.new_proof_json.exists():raise FileExistsError('Refusing to overwrite existing proof')
 try:report=audit(args.frozen_input_directory)
 except Exception as exc:report=dict(status='failed',protocol='full-native-model-terminal-and-real-port-partitions-v1',failure_type=type(exc).__name__,error=str(exc),helper_sha256=sha(Path(__file__)),source_directory=str(args.frozen_input_directory),no_fallback=True)
 with args.new_proof_json.open('x') as f:f.write(json.dumps(report,indent=2)+'\n')
 print(json.dumps({k:report[k] for k in ['status','model_count','port_count','old_conductor_groups','new_conductor_groups','error'] if k in report},indent=2))
 raise SystemExit(0 if report['status']=='passed' else 1)
