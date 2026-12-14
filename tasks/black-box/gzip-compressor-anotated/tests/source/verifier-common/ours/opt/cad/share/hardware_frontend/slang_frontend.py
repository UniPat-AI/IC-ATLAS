"""Bounded subprocess entry to Slang syntax normalization. No HDL text scanning."""
import json,os,signal,subprocess,sys,time
from pathlib import Path

class FrontendRejected(ValueError): pass

def sanitize_sources(sources, output, *, package_root, include_dirs=(), defines=(),
                     allow_readmem=False, automatic=False, assertions_only=False, timeout=300, uid=None, discover_only=False):
    script=Path(__file__).resolve().with_name('slang_sanitize.py')
    req=dict(sources=list(map(str,sources)),output=str(output),package_root=str(package_root),
             include_dirs=list(map(str,include_dirs)),defines=list(defines),allow_readmem=allow_readmem,
             automatic=automatic,assertions_only=assertions_only)
    if discover_only:
        req={k:v for k,v in req.items() if k in ('sources','package_root','include_dirs','defines')}
        req['discover_only']=True
    credentials={} if uid is None else dict(user=uid,group=uid,extra_groups=[])
    child=subprocess.Popen([sys.executable,'-I','-B',str(script)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE,start_new_session=True,**credentials)
    started=time.monotonic()
    try:out,err=child.communicate(json.dumps(req).encode(),timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(child.pid,signal.SIGKILL);child.communicate()
        raise FrontendRejected('package preprocessing exceeded its shared time budget')
    if child.returncode==42:
        raise FrontendRejected(json.loads(out).get('rejected','HDL rejected'))
    if child.returncode<0:
        raise FrontendRejected('package crashed or exhausted the HDL parser (signal %d)'%-child.returncode)
    if child.returncode:
        raise RuntimeError('Slang parser could not run: '+err.decode(errors='replace')[-2000:])
    result=json.loads(out);result['elapsed_seconds']=time.monotonic()-started
    return result
