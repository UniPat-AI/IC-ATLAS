"""Bounded cleanup of a trusted runner and descendants in separate sessions."""
import os
from pathlib import Path
import signal
import subprocess
import threading
import time


def _identity(pid):
    try:
        fields=Path('/proc',str(pid),'stat').read_text().rsplit(')',1)[1].split()
        return {'pid':pid,'ppid':int(fields[1]),'start_ticks':int(fields[19]),'state':fields[0]}
    except (FileNotFoundError,ProcessLookupError,PermissionError):
        return None


def _same(identity):
    actual=_identity(identity['pid'])
    return actual if actual and actual['start_ticks']==identity['start_ticks'] else None


def _signal(identity, sig):
    actual=_same(identity)
    if actual and actual['state']!='Z':
        try:os.kill(identity['pid'],sig)
        except ProcessLookupError:pass


def _children(identity):
    actual=_same(identity)
    if actual is None or actual['state']=='Z':return []
    children=[]
    try:
        threads=list(Path('/proc',str(identity['pid']),'task').iterdir())
    except (FileNotFoundError,ProcessLookupError):return []
    for thread in threads:
        try:pids=(thread/'children').read_text().split()
        except (FileNotFoundError,ProcessLookupError):continue
        for pid in pids:
            child=_identity(int(pid))
            if child and child['ppid']==identity['pid'] and _same(identity):children.append(child)
    return children


def stop_tree(proc, observed=None):
    """Freeze before traversal, bind every PID to its kernel start time, kill."""
    tracked=dict(observed or {})
    root=_same(tracked[proc.pid]) if proc.pid in tracked else (_identity(proc.pid) if proc.returncode is None else None)
    if root is not None:
        tracked[proc.pid]=root;_signal(root,signal.SIGSTOP)
    for item in tracked.values():_signal(item,signal.SIGSTOP)
    for _ in range(6):
        added=[]
        for owner in list(tracked.values()):
            for item in _children(owner):
                if item['pid'] not in tracked:
                    tracked[item['pid']]=item;added.append(item);_signal(item,signal.SIGSTOP)
        if not added:break
    for pid,item in reversed(list(tracked.items())):
        if pid!=proc.pid:_signal(item,signal.SIGKILL)
    if root is not None:_signal(root,signal.SIGKILL)
    deadline=time.monotonic()+5
    while True:
        live=[v for v in tracked.values() if (current:=_same(v)) and current['state']!='Z']
        if not live or time.monotonic()>=deadline:break
        for item in live:_signal(item,signal.SIGKILL)
        time.sleep(.02)
    return {'tracked':list(tracked.values()),'live_after':live,'passed':not live,
            'identity_binding':'PID plus kernel start ticks','separate_sessions_included':True,
            'scope':'Trusted runner waits for native children. Timeout freezes live descendants; normal exit closes observed descendants. No claim for arbitrary immediate orphan-before-observation behavior.'}


def run_bounded(command, *, timeout, **kwargs):
    proc=subprocess.Popen(command,start_new_session=True,**kwargs)
    observed={};root=_identity(proc.pid)
    if root:observed[proc.pid]=root
    stopped=threading.Event()

    def observe():
        while not stopped.is_set():
            pending=list(observed.values())
            while pending:
                owner=pending.pop()
                for child in _children(owner):
                    if child['pid'] not in observed:
                        observed[child['pid']]=child;pending.append(child)
            stopped.wait(.1)
    observer=threading.Thread(target=observe,daemon=True);observer.start()
    try:
        stdout,stderr=proc.communicate(timeout=timeout)
        stopped.set();observer.join(timeout=2)
        cleanup=stop_tree(proc,observed)
        if not cleanup['passed']:raise RuntimeError('Live descendants after completed runner')
        result=subprocess.CompletedProcess(command,proc.returncode,stdout,stderr)
        result.descendant_cleanup=cleanup
        return result
    except BaseException as error:
        stopped.set();observer.join(timeout=2)
        cleanup=stop_tree(proc,observed)
        try:proc.communicate(timeout=10)
        except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=5)
        if isinstance(error,subprocess.TimeoutExpired):error.cleanup=cleanup
        if not cleanup['passed']:
            raise RuntimeError('Runner descendant cleanup did not close: '+repr(cleanup)) from error
        raise
    finally:
        stopped.set();observer.join(timeout=2)
