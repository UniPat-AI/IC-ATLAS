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


def stop_tree(proc, observed=None, *, deadline=None):
    """Freeze before traversal, bind every PID to its kernel start time, kill."""
    deadline = time.monotonic() + 5 if deadline is None else deadline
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
    while True:
        live=[v for v in tracked.values() if (current:=_same(v)) and current['state']!='Z']
        if not live or time.monotonic()>=deadline:break
        for item in live:_signal(item,signal.SIGKILL)
        time.sleep(.02)
    return {'tracked':list(tracked.values()),'live_after':live,'passed':not live,
            'identity_binding':'PID plus kernel start ticks','separate_sessions_included':True,
            'scope':'Trusted runner waits for native children. Timeout freezes live descendants; normal exit closes observed descendants. No claim for arbitrary immediate orphan-before-observation behavior.'}


def run_bounded(command, *, timeout, cleanup_seconds=5, **kwargs):
    """Run one phase, then share one cleanup deadline across all cleanup work."""
    if timeout <= 0 or cleanup_seconds <= 0:
        raise ValueError('Execution and cleanup budgets must be positive')
    proc=subprocess.Popen(command,start_new_session=True,**kwargs)
    observed={};root=_identity(proc.pid)
    if root:observed[proc.pid]=root
    stopped=threading.Event()
    lock=threading.Lock()

    def observe():
        while not stopped.is_set():
            with lock:
                pending=list(observed.values())
            while pending:
                owner=pending.pop()
                for child in _children(owner):
                    with lock:
                        if child['pid'] not in observed:
                            observed[child['pid']]=child;pending.append(child)
            stopped.wait(.1)
    observer=threading.Thread(target=observe,daemon=True);observer.start()
    failure=None
    stdout=stderr=None
    try:
        stdout,stderr=proc.communicate(timeout=timeout)
    except BaseException as error:
        failure=error
    cleanup_start=time.monotonic()
    cleanup_deadline=cleanup_start+cleanup_seconds
    stopped.set()
    observer.join(timeout=min(.2,max(0,cleanup_deadline-time.monotonic())))
    with lock:
        snapshot=dict(observed)
    cleanup=stop_tree(proc,snapshot,deadline=cleanup_deadline)
    try:
        # Reaping/draining and observer shutdown share the same five seconds;
        # no additional 10/5/2-second waits can extend this phase's cleanup.
        stdout,stderr=proc.communicate(timeout=max(0,cleanup_deadline-time.monotonic()))
    except subprocess.TimeoutExpired:
        cleanup['passed']=False
        cleanup['reap_or_pipe_drain_incomplete']=True
        for stream in (proc.stdout,proc.stderr):
            if stream is not None:stream.close()
    observer.join(timeout=max(0,cleanup_deadline-time.monotonic()))
    cleanup['observer_stopped']=not observer.is_alive()
    cleanup['passed']=cleanup['passed'] and cleanup['observer_stopped'] and proc.poll() is not None
    cleanup['budget_seconds']=cleanup_seconds
    cleanup['elapsed_seconds']=time.monotonic()-cleanup_start
    if isinstance(failure,subprocess.TimeoutExpired):
        failure.cleanup=cleanup
        failure.output=stdout
        failure.stderr=stderr
    if not cleanup['passed']:
        raise RuntimeError('Runner descendant cleanup did not close: '+repr(cleanup)) from failure
    if failure is not None:
        raise failure
    result=subprocess.CompletedProcess(command,proc.returncode,stdout,stderr)
    result.descendant_cleanup=cleanup
    return result
