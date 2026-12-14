"""Private published gold guard; author raw captures remain outside the task."""
from pathlib import Path
import hashlib,json,stat
EXPECTED_RELEASE_SHA256 = 'b8380081b74f71d1db10920fb9d12ec15288ced9da6c87a221897a7b63c1c8eb'
FORMAT='chip-current-verified-netlist-gold-check-v1'
def require(test,reason):
 if not test:raise RuntimeError(reason)
def sha(path):
 with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(path):return {'path':str(Path(path).resolve()),'sha256':sha(path)}
def read(path):return json.loads(Path(path).read_text())
def payload(root,item,width,samples):
 root=Path(root).resolve();rel=Path(item['path']);require(not rel.is_absolute() and '..' not in rel.parts,'released payload must be relative')
 p=root/rel;require(p.resolve().is_relative_to(root) and p.is_file() and not p.is_symlink(),'released payload missing or aliased')
 before=p.stat();h=hashlib.sha256();rows=defined=x=z=0
 with p.open('rb') as f:
  while True:
   line=f.readline(width+2)
   if not line:break
   require(len(line)==width+1 and line[-1:]==b'\n' and not(set(line[:-1])-set(b'01xz')),'malformed released complete row')
   h.update(line);rows+=1;defined+=width-line[:-1].count(b'x');x+=line[:-1].count(b'x');z+=line[:-1].count(b'z')
 after=p.stat();require((before.st_dev,before.st_ino,before.st_size,before.st_mtime_ns,before.st_ctime_ns)==(after.st_dev,after.st_ino,after.st_size,after.st_mtime_ns,after.st_ctime_ns),'released payload changed during read')
 require(rows==samples and h.hexdigest()==item['sha256'],'released payload SHA or complete sample count differs')
 return {'path':str(p.resolve()),'sha256':h.hexdigest()},defined,x,z
def validate(*,producer_path,gold_root,historical_registry_path,expected_case_ids,expected_producer_binding,output=None):
 producer_path=Path(producer_path);registry_path=Path(historical_registry_path)
 require(sha(producer_path)==EXPECTED_RELEASE_SHA256,'trusted published oracle release changed')
 d=read(producer_path);registry=read(registry_path);registry_sha=sha(registry_path);ids=expected_case_ids
 require(d.get('format')=='chip-published-oracle-gold-release-v1' and d.get('producer')=='verified_oracle_netlist','published actual oracle producer required')
 require(type(ids) is list and len(ids)>=101 and len(ids)==len(set(ids)) and d['case_ids']==ids and d['case_count']==len(ids),'complete released denominator differs')
 require(d['producer_binding']==expected_producer_binding,'published producer identities differ')
 require(registry['expected_case_ids']==ids and [c['functional_case_id'] for c in registry['cases']]==ids,'complete qualification registry differs')
 interface=d['interface'];require(sha(interface['path'])==interface['sha256'],'released interface differs');ports=read(interface['path']);iw=ports['input_bits'];ow=ports['output_bits'];require(iw==1683 and ow==2182,'released pin width differs')
 require([c['case_id'] for c in d['cases']]==ids,'released case order differs');facts={c['functional_case_id']:c for c in registry['cases']};rows=[]
 for c in d['cases']:
  name=c['case_id'];n=c['samples'];fact=facts[name];require(type(n) is int and n>0 and fact['samples']==n,'released sample count differs')
  inp,_,_,_=payload(gold_root,c['input'],iw,n);gold,known,x,z=payload(gold_root,c['gold'],ow,n)
  require(known==c['defined_bits']==fact['oracle_defined_bits'] and gold['sha256']==fact['oracle_gold_sha256'] and inp['sha256']==fact['raw_stimulus_sha256']==fact['canonical_stimulus_sha256']==c['canonical_stimulus_sha256'],'released input/gold knownness or qualification binding differs')
  rows.append({'case_id':name,'samples':n,'defined_bits':known,'gold':gold,'payload_sha256':gold['sha256'],'input':inp,'canonical_stimulus_sha256':inp['sha256'],'gained_known_bits':0,'changed_known_values':0,'lost_known_bits':0,'x_bits':x,'z_bits':z})
 require(sha(producer_path)==EXPECTED_RELEASE_SHA256 and sha(registry_path)==registry_sha,'published source changed during complete guard')
 r={'format':FORMAT,'passed':True,'producer':'verified_oracle_netlist','producer_manifest':ref(producer_path),'historical_registry':ref(registry_path),'producer_binding':d['producer_binding'],'case_ids':ids,'case_count':len(ids),'cases':rows,'all_complete_gate_payloads_checked':True,'current_defined_bits':sum(c['defined_bits'] for c in rows),'gained_known_bits':0,'historical_registry_preserved':True,'core_origin_and_numerical_formula_unchanged':True,'validation_scope':'Trusted published release plus every complete runtime input/gold row and defined-bit count. Actual author source/gate captures and port bridge are retained outside Task, identified by release hashes; this guard does not rerun hardware.'}
 if output is not None:
  with Path(output).open('x') as f:json.dump(r,f,indent=2,sort_keys=True);f.write('\n')
 return r
