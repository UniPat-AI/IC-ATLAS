"""Private path-only projection of an already trusted typed transport profile.

No new task/source/protocol admission; no F/P simulation or semantic rewrite.
"""
import copy,hashlib,json
from pathlib import Path
ROLES=('interface','original_testbench','protocol_source_evidence')
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def ref(path):return {'path':str(Path(path).resolve(strict=True)),'sha256':sha(path)}
def checked(value):
 p=Path(value['path']).resolve(strict=True)
 if sha(p)!=value['sha256']:raise ValueError('profile/source projection artifact changed')
 return p
def same_profile(source,target):
 if source.get('format')!='chip-typed-static-cycle-transport-profile-v1' or target.get('format')!=source['format']:raise ValueError('trusted original typed profile format required')
 restored=copy.deepcopy(target)
 for role in ROLES:
  original=source[role];current=target[role]
  if set(original)!={'path','sha256'} or set(current)!={'path','sha256'} or current['sha256']!=original['sha256']:raise ValueError('profile role bytes/shape changed: '+role)
  if not Path(current['path']).is_absolute():raise ValueError('actual projected path must be absolute')
  checked(current)
  restored[role]['path']=original['path']
 if restored!=source:raise ValueError('profile projection changed protocol/order/width/initialization or other metadata')
def rebind_transport_profile(source_profile_ref,locations,new_profile_path,new_receipt_path):
 source_path=checked(source_profile_ref);source=json.loads(source_path.read_text())
 if not isinstance(locations,dict)or set(locations)!=set(ROLES):raise ValueError('only exact three source artifact path locations may be projected')
 target=copy.deepcopy(source)
 for role in ROLES:
  p=Path(locations[role]).resolve(strict=True)
  target[role]['path']=str(p)
 same_profile(source,target)
 out=Path(new_profile_path);receipt=Path(new_receipt_path)
 if out.exists()or receipt.exists()or out.resolve()==receipt.resolve()or out.resolve()==source_path or receipt.resolve()==source_path:raise ValueError('profile and projection receipt must be fresh separate files')
 out.write_text(json.dumps(target,indent=2,sort_keys=True)+'\n')
 result={'format':'chip-typed-transport-profile-location-projection-v1','qualified':True,'source_profile':dict(source_profile_ref),'transport_profile':ref(out),'preserved_role_sha256':{role:source[role]['sha256']for role in ROLES},'profile_semantics_changed':False,'new_origin_or_task_admission_granted':False,'checker_sha256':sha(__file__),'scope':'Exactly three source artifact path locations changed; same trusted source bytes and every other profile field remain identical. Source profile must already be independently trusted.'}
 receipt.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');return result
def verify_profile_projection(receipt_ref):
 result=json.loads(checked(receipt_ref).read_text())
 if (result.get('format')!='chip-typed-transport-profile-location-projection-v1'or result.get('qualified')is not True
     or result.get('checker_sha256')!=sha(__file__)or result.get('profile_semantics_changed')is not False
     or result.get('new_origin_or_task_admission_granted')is not False):raise ValueError('wrong profile location projection source/qualification')
 source=json.loads(checked(result['source_profile']).read_text());target=json.loads(checked(result['transport_profile']).read_text());same_profile(source,target)
 if result.get('preserved_role_sha256')!={role:source[role]['sha256']for role in ROLES}:raise ValueError('projection source role SHA bookkeeping differs')
 return result
