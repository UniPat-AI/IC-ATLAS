"""Install one qualified manager on every dynamically loaded event base module."""
import hashlib
from pathlib import Path
EVENTS={'7aa594c4869e9fc88497a96caa6b7793ab1a70b5be18a0d616af6b2177c3f702','4dbd8c9a105f3b379474cdca86be3af57aed064742a108b5fc25b1a09c51bbab','7f61f0166ce7dc972673e0ccf45053ee0ec40b1e29a1df8b21e59818a21713aa'}
RUNTIMES={'a8b2ffc134d04db97428f42933adb7795054e7ff0b61ab1a1823905ba20fd34f','f3da541ff130f719fe6a1379bc76fef780e387ffa4997df42bf1d28b4d44437c'}
def sha(p):
 with Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def install_event_manager(event_module,manager,event_source_ref,runtime_ref):
 """Load event_module and manager once per grade; cancel/join at job owner."""
 source=Path(event_source_ref['path']).resolve(strict=True);runtime=Path(runtime_ref['path']).resolve(strict=True)
 if event_source_ref['sha256']not in EVENTS or sha(source)!=event_source_ref['sha256']or Path(event_module.__file__).resolve()!=source:raise ValueError('exact frozen event producer required')
 if runtime_ref['sha256']not in RUNTIMES or sha(runtime)!=runtime_ref['sha256']:raise ValueError('qualified isolated process runtime required')
 for name in ('run','run_process','cancel_owned'):
  method=getattr(manager,name,None);fn=getattr(method,'__func__',None)
  if getattr(method,'__self__',None)is not manager or fn is not getattr(type(manager),name,None)or Path(fn.__code__.co_filename).resolve()!=runtime:raise ValueError('one original-source RunManager required')
 prior=getattr(event_module,'_chip_owned_event_manager',None)
 if prior is not None:
  if prior is not manager:raise ValueError('cannot replace a grade-owned manager')
  return
 original=event_module.runtime
 def owned_runtime(*args,**kwargs):
  base=original(*args,**kwargs);base.run_process=manager.run_process;return base
 event_module.runtime=owned_runtime
 event_module._chip_owned_event_manager=manager
