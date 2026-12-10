"""File/process primitives only; all numerical policy comes from the shared scorer."""
import hashlib

def _container_memory_bytes(fallback):
    """Container memory limit (cgroup v2 / v1), set by the harness from task.toml; sealed value only as fallback."""
    for _path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            _value = open(_path).read().strip()
        except OSError:
            continue
        if _value.isdigit() and 0 < int(_value) < (1 << 60):
            return int(_value)
    return fallback

import importlib.util
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import time

HERE=Path(__file__).resolve().parent

def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()

def canonical(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def identity(value):return hashlib.sha256(canonical(value)).hexdigest()
def dump(path,value):Path(path).write_text(json.dumps(value,indent=2,sort_keys=True,allow_nan=False)+'\n')
def load(path,name):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def scorer(path=None):
    p=Path(path) if path else HERE/'ppa_scoring.py'
    return load(p,'power_shared_scorer')

def resolve(base,value):return (Path(base)/value).resolve()
def pinned(base,item):
    path=resolve(base,item['path'])
    if sha(path)!=item['sha256']:raise ValueError('pinned file SHA mismatch: '+str(path))
    return path

def run(argv,cwd,log,limits):
    started=time.monotonic();cwd=Path(cwd)
    def bound():
        memory=_container_memory_bytes(int(limits['memory_mb'])*1048576);resource.setrlimit(resource.RLIMIT_AS,(memory,memory));resource.setrlimit(resource.RLIMIT_CORE,(0,0));os.sched_setaffinity(0,sorted(os.sched_getaffinity(0))[:int(limits['cpus'])])
    with Path(log).open('wb') as out:
        proc=subprocess.Popen(list(map(str,argv)),cwd=cwd,stdout=out,stderr=subprocess.STDOUT,start_new_session=True,preexec_fn=bound,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',YOSYS_MAX_THREADS=str(limits['cpus']),GOMAXPROCS=str(limits['cpus'])))
        try:code=proc.wait(timeout=limits['timeout_sec'])
        finally:
            try:os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError:pass
            proc.wait()
    receipt={'argv':list(map(str,argv)),'cwd':str(cwd),'log':str(log),'exit_code':code,'seconds':time.monotonic()-started,'owned_process_group_reaped':True}
    if code:raise RuntimeError('trusted subprocess failed: '+str(log))
    return receipt
