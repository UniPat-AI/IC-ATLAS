"""Bounded tool execution in an isolated, owned subreaper process.

The tool retains the established AS/core/affinity/thread policy. Only process
supervision changes. No hardware, numerical, scoring or nohard policy lives here.
"""
import argparse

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

import ctypes
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import stat as file_stat
import fcntl
import signal
import subprocess
import sys
import time
import tempfile
import threading
import contextlib

HERE = Path(__file__).resolve().parent
CLEANUP_SECONDS = 8.0


class BoundedRuntimeError(RuntimeError):
    pass


class RuntimeCancelled(BaseException):
    pass


def atomic(path, value):
    descriptor, name = tempfile.mkstemp(prefix=path.name+'.', suffix='.tmp', dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write('\n')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def stat(pid):
    try:
        fields = Path('/proc/' + str(pid) + '/stat').read_text().rsplit(')', 1)[1].split()
        return {'pid': pid, 'ppid': int(fields[1]), 'start': int(fields[19]), 'state': fields[0]}
    except (OSError, ValueError, IndexError):
        return None


def process_table():
    result = {}
    for path in Path('/proc').iterdir():
        if path.name.isdigit():
            row = stat(int(path.name))
            if row:
                result[row['pid']] = row
    return result


def pin(pid, start):
    """A pidfd prevents PID reuse between our identity check and signal."""
    before = stat(pid)
    if not before or before['start'] != start:
        return None
    try:
        fd = os.pidfd_open(pid)
    except ProcessLookupError:
        return None
    after = stat(pid)
    if not after or after['start'] != start:
        os.close(fd)
        return None
    return fd


def check_limits(limits, mode="bounded_common_v1"):
    if mode == "inherited_file_stdio_v1":
        seconds=limits.get("timeout_sec")
        if isinstance(seconds,bool) or not isinstance(seconds,(int,float)) or not math.isfinite(seconds) or seconds<=0:
            raise BoundedRuntimeError("positive finite inherited timeout required")
        if not hasattr(os,"pidfd_open") or not hasattr(signal,"pidfd_send_signal"):
            raise BoundedRuntimeError("Linux pidfd signaling required")
        return
    if mode != "bounded_common_v1":raise BoundedRuntimeError("unknown trusted execution policy")
    for name in ('cpus', 'memory_mb'):
        value = limits.get(name)
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise BoundedRuntimeError('positive integer required: ' + name)
    seconds = limits.get('timeout_sec')
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds <= 0:
        raise BoundedRuntimeError('positive finite timeout_sec required')
    if limits.get('runtime_mode') == 'no_task_hard_limits':
        raise BoundedRuntimeError('bounded adapter cannot implement nohard policy')
    if not hasattr(os, 'pidfd_open') or not hasattr(signal, 'pidfd_send_signal'):
        raise BoundedRuntimeError('Linux pidfd signaling required')


def env_for(limits, mode='bounded_common_v1'):
    if mode=='inherited_file_stdio_v1':
        return dict(os.environ,PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    return dict(os.environ, PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1',
                OPENBLAS_NUM_THREADS='1', YOSYS_MAX_THREADS=str(limits['cpus']),
                GOMAXPROCS=str(limits['cpus']))


def stdin_snapshot(fd):
    before=os.fstat(fd)
    if not file_stat.S_ISREG(before.st_mode):raise BoundedRuntimeError('stdin must be a regular file')
    offset=os.lseek(fd,0,os.SEEK_CUR);h=hashlib.sha256();position=0
    while True:
        block=os.pread(fd,1048576,position)
        if not block:break
        h.update(block);position+=len(block)
    after=os.fstat(fd)
    keys=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
    if any(getattr(before,k)!=getattr(after,k) for k in keys) or position!=before.st_size:
        raise BoundedRuntimeError('stdin changed during descriptor hashing')
    if os.lseek(fd,0,os.SEEK_CUR)!=offset:raise BoundedRuntimeError('stdin audit moved actual descriptor offset')
    return dict(device=before.st_dev,inode=before.st_ino,size_bytes=before.st_size,mode=before.st_mode,nlink=before.st_nlink,descriptor_flags=fcntl.fcntl(fd,fcntl.F_GETFL),mtime_ns=before.st_mtime_ns,ctime_ns=before.st_ctime_ns,offset=offset,payload_sha256=h.hexdigest(),hashed_bytes=position)


def open_stdin_file(ref):
    if not isinstance(ref,dict) or not isinstance(ref.get('path'),str) or not Path(ref['path']).is_absolute():
        raise BoundedRuntimeError('absolute trusted stdin file ref required')
    identity=ref.get('sha256')
    if not isinstance(identity,str) or len(identity)!=64 or set(identity)-set('0123456789abcdef'):
        raise BoundedRuntimeError('stdin expected SHA256 required')
    fd=os.open(ref['path'],os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK)
    try:
        if not file_stat.S_ISREG(os.fstat(fd).st_mode):raise BoundedRuntimeError('stdin must be a regular file')
        fcntl.fcntl(fd,fcntl.F_SETFL,fcntl.fcntl(fd,fcntl.F_GETFL)&~os.O_NONBLOCK)
        before=stdin_snapshot(fd)
        if before['payload_sha256']!=identity or before['offset']!=0:raise BoundedRuntimeError('stdin descriptor bytes differ from expected immutable payload')
        return fd,dict(kind='file',source_path=str(Path(ref['path']).absolute()),expected_sha256=identity,opened_device=before['device'],opened_inode=before['inode'],sha256_before=identity,payload_sha256=identity,offset_before=0,before=before,open_policy='O_RDONLY|O_NOFOLLOW|O_CLOEXEC; nonblocking open only rejects special files without waiting, cleared before passing regular FD; pread hash does not consume bytes')
    except BaseException:
        os.close(fd);raise


def finish_stdin_file(fd,binding):
    after=stdin_snapshot(fd);binding=dict(binding);binding.update(after=after,offset_after=after['offset'],sha256_after=after['payload_sha256'])
    pathfd=None
    try:
        pathfd=os.open(binding['source_path'],os.O_RDONLY|os.O_NOFOLLOW|os.O_CLOEXEC|os.O_NONBLOCK);path=stdin_snapshot(pathfd)
    finally:
        if pathfd is not None:os.close(pathfd)
    keys=('device','inode','size_bytes','mode','nlink','mtime_ns','ctime_ns','payload_sha256','hashed_bytes')
    binding.update(path_after=path,inputs_unchanged=all(binding['before'][k]==after[k]==path[k] for k in keys),same_open_file_description_to_tool_stdin=True,semantic_consumption_claim='Offsets are actual OS file offsets, not a claim that the DUT semantically used every buffered byte.')
    return binding


class RunManager:
    """Per-grader cancellation registry, never a global process-tree scanner.

    The caller may invoke cancel_owned() from its main signal/finally path.
    Each registered supervisor then reaps its own adopted descendants. A new
    manager is needed after cancellation; no later case silently restarts work.
    SIGKILL of the supervisor itself still needs outer owned-cgroup cleanup.
    """
    def __init__(self):
        self._lock = threading.RLock()
        self._calls = {}
        self._cancelled = False

    def _register(self, process):
        row = stat(process.pid)
        handle = pin(process.pid, row['start']) if row else None
        with self._lock:
            self._calls[process.pid] = (process, row, handle)
            cancelled = self._cancelled
        if cancelled and handle is not None:
            try: signal.pidfd_send_signal(handle, signal.SIGTERM)
            except ProcessLookupError: pass

    def _unregister(self, process):
        with self._lock:
            value = self._calls.pop(process.pid, None)
            if value is not None and value[2] is not None: os.close(value[2])

    def cancel_owned(self, wait=False):
        """Cancel only this manager's exact live supervisor PID/start handles."""
        rows = []
        with self._lock:
            self._cancelled = True
            for pid, (process, identity, handle) in self._calls.items():
                if process.poll() is not None: continue
                sent = False
                if handle is not None:
                    try: signal.pidfd_send_signal(handle, signal.SIGTERM); sent = True
                    except ProcessLookupError: pass
                rows.append({'supervisor_pid':pid, 'start':identity['start'] if identity else None, 'TERM_sent':sent})
        if wait:
            deadline = time.monotonic()+CLEANUP_SECONDS+2
            while time.monotonic()<deadline:
                with self._lock:
                    if all(p.poll() is not None for p, row, fd in self._calls.values()): break
                time.sleep(0.025)
        with self._lock:
            remaining = [pid for pid,(p,row,fd) in self._calls.items() if p.poll() is None]
        return {'cancelled_registered_supervisors':rows, 'supervisors_remaining':remaining,
                'scope':'Only this manager registered exact PID/start pidfds. Descendant cleanup is proven by each worker receipt; SIGKILL requires outer owned cgroup.'}

    def run(self, argv, cwd, log, limits):
        with self._lock:
            if self._cancelled: raise RuntimeCancelled('this run manager was cancelled')
        return _run(argv, cwd, log, limits, self)

    def run_process(self, argv, cwd, timeout, *, uid=None, stem='process', log_dir=None, stdin_file_ref=None):
        """Drop-in frozen cycle/event file-stdio runner; inherit its resources."""
        with self._lock:
            if self._cancelled: raise RuntimeCancelled('this run manager was cancelled')
        argv=list(map(str,argv));cwd=Path(cwd).resolve()
        if not argv or not Path(argv[0]).is_absolute():raise BoundedRuntimeError('absolute actual tool argv0 required')
        if uid is not None and (isinstance(uid,bool) or not isinstance(uid,int) or uid<0):raise BoundedRuntimeError('invalid trusted tool UID')
        if not stem or Path(stem).name!=stem:raise BoundedRuntimeError('simple private artifact stem required')
        transport=cwd if log_dir is None else Path(log_dir).resolve()
        if not transport.is_dir():raise BoundedRuntimeError('existing private log transport directory required')
        out=transport/(stem+'.stdout');err=transport/(stem+'.stderr');legacy=transport/(stem+'-execution.json')
        if legacy.exists():raise BoundedRuntimeError('new execution receipt required')
        stdin_fd=None;stdin_binding=None
        try:
            previous_mask=signal.pthread_sigmask(signal.SIG_BLOCK,{signal.SIGTERM,signal.SIGINT})
            try:
                if stdin_file_ref is not None:stdin_fd,stdin_binding=open_stdin_file(stdin_file_ref)
            finally:signal.pthread_sigmask(signal.SIG_SETMASK,previous_mask)
            receipt=_run(argv,cwd,out,{'timeout_sec':timeout},self,mode='inherited_file_stdio_v1',uid=uid,stderr_log=err,stdin_fd=stdin_fd,stdin_binding=stdin_binding)
        finally:
            if stdin_fd is not None:os.close(stdin_fd)
        result={'argv':argv,'cwd':str(cwd),'compiler_uid':os.geteuid() if uid is None else uid,
                'exit_code':receipt['exit_code'],'timed_out':receipt['timed_out'],
                'cleanup_errors':receipt['cleanup_errors'],'elapsed_seconds':receipt['parent_observed_seconds'],
                'stdout_sha256':hashlib.sha256(out.read_bytes()).hexdigest(),
                'stderr_sha256':hashlib.sha256(err.read_bytes()).hexdigest(),
                'cleanup_scope':'isolated per-call supervisor/subreaper and exact owned PID/start/pidfd subtree; outer cgroup required if supervisor SIGKILL',
                'owned_process_tree_reaped':receipt['owned_process_tree_reaped'],
                'runtime_receipt':{'path':str(out.with_suffix(out.suffix+'.runtime.json')),
                                   'sha256':hashlib.sha256(out.with_suffix(out.suffix+'.runtime.json').read_bytes()).hexdigest()},
                'runtime_source_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        if stdin_file_ref is not None:result['stdin_binding']=receipt['stdin_binding'];result['stdin_policy']='immutable_regular_file_descriptor'
        else:result['stdin_policy']='DEVNULL'
        atomic(legacy,result)
        if result['exit_code']<0 and not result['timed_out']:
            raise BoundedRuntimeError('trusted tool signal '+str(result['exit_code'])+'; actual receipt '+str(legacy))
        return result


default_manager = RunManager()


def run(argv, cwd, log, limits):
    return default_manager.run(argv, cwd, log, limits)


def cancel_owned(wait=False):
    return default_manager.cancel_owned(wait=wait)


def run_process(argv,cwd,timeout,*,uid=None,stem='process',log_dir=None,stdin_file_ref=None):
    return default_manager.run_process(argv,cwd,timeout,uid=uid,stem=stem,log_dir=log_dir,stdin_file_ref=stdin_file_ref)


def _run(argv, cwd, log, limits, manager, *, mode="bounded_common_v1", uid=None, stderr_log=None, stdin_fd=None, stdin_binding=None):
    """Drop-in common.run API; each call gets a dedicated supervisor process."""
    check_limits(limits, mode)
    began = time.monotonic()
    cwd, log = Path(cwd).resolve(), Path(log).resolve()
    request_path = log.with_suffix(log.suffix + '.runtime-request.json')
    receipt_path = log.with_suffix(log.suffix + '.runtime.json')
    supervisor_log = log.with_suffix(log.suffix + '.supervisor.log')
    for path in (request_path, receipt_path, supervisor_log, log, *([Path(stderr_log)] if stderr_log is not None else [])):
        if path.exists():
            raise BoundedRuntimeError('new log/runtime artifact paths required: ' + str(path))
    parent = stat(os.getpid())
    if parent is None:
        raise BoundedRuntimeError('parent process identity unavailable')
    request = {'format': 'chip-bounded-subtree-request-v1', 'argv': list(map(str, argv)),
               'cwd': str(cwd), 'log': str(log), 'limits': dict(limits),
               'parent_pid': parent['pid'], 'parent_start': parent['start'],
               'execution_policy':mode, 'tool_uid':uid, 'stderr_log':str(Path(stderr_log).resolve()) if stderr_log is not None else None,
               'receipt': str(receipt_path), 'cleanup_seconds': CLEANUP_SECONDS,
               'runtime_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               'original_signal_mask': sorted(map(int, signal.pthread_sigmask(signal.SIG_BLOCK, set())))}
    if stdin_fd is not None:
        if mode!='inherited_file_stdio_v1' or stdin_binding is None:raise BoundedRuntimeError('file stdin is only supported by inherited run_process')
        request['stdin_fd']=stdin_fd;request['stdin_binding']=stdin_binding
    # Exclusive creation keeps another call from replacing a live request.
    descriptor = os.open(request_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, 'w') as stream:
        json.dump(request, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
    worker_argv = [sys.executable, '-I', '-B', str(Path(__file__).resolve()), '--worker', str(request_path)]
    process, worker_fd, pending = None, None, None
    cleanup_handlers = {}
    with supervisor_log.open('xb') as diagnostic:
        try:
            # Inherit the caller group: an external TERM can reach this
            # supervisor; its actual tool still starts its own session.
            previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGTERM, signal.SIGINT})
            try:
                process = subprocess.Popen(worker_argv, cwd=cwd, stdout=diagnostic,
                                           stderr=subprocess.STDOUT, env=env_for(limits, mode),pass_fds=(() if stdin_fd is None else (stdin_fd,)))
                manager._register(process)
                row = stat(process.pid)
                if row:
                    worker_fd = pin(process.pid, row['start'])
            finally:
                # Pending main-thread Python cancellation can now interrupt:
                # process/manager and its exact handle have already been set.
                signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)
            process.wait(timeout=float(limits['timeout_sec']) + CLEANUP_SECONDS + 10)
        except BaseException as exc:
            pending = exc
            # The first cancellation has already reached the caller. Repeated
            # TERM/INT must not interrupt its bounded supervisor reap below.
            # Python only permits changing handlers in the main thread; pool
            # workers receive cancellation through their shared RunManager.
            if threading.current_thread() is threading.main_thread():
                for sig in (signal.SIGTERM, signal.SIGINT):
                    cleanup_handlers[sig] = signal.signal(sig, signal.SIG_IGN)
            if process is not None and process.poll() is None:
                if worker_fd is not None:
                    try:
                        signal.pidfd_send_signal(worker_fd, signal.SIGTERM)
                    except ProcessLookupError:
                        pass
                try:
                    process.wait(timeout=CLEANUP_SECONDS + 2)
                except subprocess.TimeoutExpired:
                    # Never claim that killing the supervisor cleaned its tree.
                    # The enclosing sole-owned cgroup remains the final boundary.
                    pending = BoundedRuntimeError('supervisor cleanup deadline expired; outer owned-cohort cleanup required')
        finally:
            try:
                if process is not None and process.poll() is not None:
                    manager._unregister(process)
                if worker_fd is not None:
                    os.close(worker_fd)
            finally:
                for sig, handler in cleanup_handlers.items():
                    signal.signal(sig, handler)
    if pending is not None:
        raise pending
    if not receipt_path.is_file():
        raise BoundedRuntimeError('missing supervisor receipt; see ' + str(supervisor_log))
    receipt = json.loads(receipt_path.read_text())
    if receipt.get('runtime_sha256') != request['runtime_sha256'] or receipt.get('argv') != request['argv']:
        raise BoundedRuntimeError('supervisor receipt identity mismatch')
    if not receipt.get('owned_process_tree_reaped') or receipt.get('cleanup_errors'):
        raise BoundedRuntimeError('incomplete owned-subtree cleanup; see ' + str(receipt_path))
    if receipt.get('timed_out') and mode=='bounded_common_v1':
        raise subprocess.TimeoutExpired(request['argv'], limits['timeout_sec'])
    if receipt.get('cancel_signal'):
        raise RuntimeCancelled('supervisor cancelled by signal ' + str(receipt['cancel_signal']))
    if mode=='bounded_common_v1' and (process.returncode or receipt.get('status') != 'passed'):
        raise RuntimeError('trusted subprocess failed: ' + str(log))
    if mode=='inherited_file_stdio_v1' and not isinstance(receipt.get('exit_code'),int):
        raise BoundedRuntimeError('actual tool did not execute; see '+str(receipt_path))
    if stdin_fd is not None and receipt.get('stdin_binding',{}).get('inputs_unchanged')is not True:
        raise BoundedRuntimeError('actual stdin descriptor/path payload integrity failed; see '+str(receipt_path))
    receipt['parent_observed_seconds'] = time.monotonic() - began
    return receipt


def worker(request_path):
    request = json.loads(Path(request_path).read_text())
    limits = request['limits'];mode=request.get('execution_policy','bounded_common_v1')
    check_limits(limits,mode)
    if hashlib.sha256(Path(__file__).read_bytes()).hexdigest() != request['runtime_sha256']:
        raise BoundedRuntimeError('runtime source changed before supervisor startup')
    libc = ctypes.CDLL(None, use_errno=True)
    # Set PDEATHSIG before spawning any tool and check the race where the
    # original parent already died. No other /proc subtree is adopted by us.
    if libc.prctl(1, signal.SIGTERM, 0, 0, 0) != 0:
        raise BoundedRuntimeError('PDEATHSIG setup failed')
    parent = stat(os.getppid())
    if parent is None or parent['pid'] != request['parent_pid'] or parent['start'] != request['parent_start']:
        raise BoundedRuntimeError('original parent exited before supervisor startup')
    if libc.prctl(36, 1, 0, 0, 0) != 0:
        raise BoundedRuntimeError('subreaper setup failed')
    began = time.monotonic()
    receipt_path = Path(request['receipt'])
    record = dict(format='chip-bounded-subtree-runtime-v1', status='starting',
                  argv=request['argv'], cwd=request['cwd'], log=request['log'],
                  runtime_sha256=request['runtime_sha256'], supervisor_pid=os.getpid(),
                  supervisor_start=stat(os.getpid())['start'],
                  inherited_parent_pid=request['parent_pid'], limits=limits,
                  subreaper_isolated_per_call=True, execution_policy=mode, tool_uid=request.get('tool_uid'), exit_code=None, timed_out=False,
                  owned_remaining=[], cleanup_errors=[], signals=[],
                  owned_process_tree_reaped=False, owned_process_group_reaped=False)
    owned, handles, process, failure = {}, {}, None, None
    stdin_fd=request.get('stdin_fd');stdin_binding=request.get('stdin_binding')
    if stdin_fd is not None:record['stdin_binding']=dict(stdin_binding)

    def checkpoint():
        record['seconds'] = time.monotonic() - began
        record['last_checkpoint_unix'] = time.time()
        record['owned_pid_start_ticks'] = {str(pid): start for pid, start in owned.items()}
        atomic(receipt_path, record)

    def cancelled(sig, frame):
        record['cancel_signal'] = sig
        raise RuntimeCancelled('supervisor received signal ' + str(sig))

    def capture():
        rows = process_table()
        family = {os.getpid()}
        changed = True
        while changed:
            changed = False
            for pid, row in rows.items():
                if row['ppid'] in family and pid not in family:
                    family.add(pid)
                    owned[pid] = row['start']
                    changed = True
        for pid, start in list(owned.items()):
            if pid not in handles:
                handle = pin(pid, start)
                if handle is not None:
                    handles[pid] = handle
        return rows

    def live(rows):
        return [pid for pid, start in owned.items() if rows.get(pid, {}).get('start') == start]

    def reap():
        if process is not None:
            process.poll()  # Popen alone owns its direct child's return code.
        for pid, start in list(owned.items()):
            if process is not None and pid == process.pid:
                continue
            row = stat(pid)
            if row is not None and row['start'] != start:
                continue
            try:
                os.waitpid(pid, os.WNOHANG)
            except (ChildProcessError, ProcessLookupError):
                pass

    def signal_owned(sig, rows):
        for pid in live(rows):
            if rows[pid]['state'] == 'Z':
                continue
            fd = handles.get(pid)
            if fd is None:
                record['cleanup_errors'].append('cannot pin owned PID ' + str(pid))
                continue
            try:
                signal.pidfd_send_signal(fd, sig)
                record['signals'].append({'pid': pid, 'start': owned[pid], 'signal': int(sig)})
            except ProcessLookupError:
                pass

    def cleanup():
        ending = time.monotonic() + CLEANUP_SECONDS
        term_until = time.monotonic() + 1.0
        last_sent = {}
        while True:
            rows = capture()
            reap()
            rows = capture()
            alive = live(rows)
            if not alive and (process is None or process.poll() is not None):
                break
            sig = signal.SIGTERM if time.monotonic() < term_until else signal.SIGKILL
            targets = {pid: row for pid, row in rows.items()
                       if pid in alive and last_sent.get(pid) != int(sig)}
            signal_owned(sig, targets)
            for pid in targets:
                last_sent[pid] = int(sig)
            if time.monotonic() >= ending:
                break
            time.sleep(0.025)
        reap()
        record['owned_remaining'] = live(capture())

    def bound():
        if mode=='bounded_common_v1':
            memory = _container_memory_bytes(int(limits['memory_mb']) * 1048576)
            resource.setrlimit(resource.RLIMIT_AS, (memory, memory))
            resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
            os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:int(limits['cpus'])])
        probe = {'pid': os.getpid(), 'uid': os.getuid(), 'euid': os.geteuid(),
                 'RLIMIT_AS': list(resource.getrlimit(resource.RLIMIT_AS)),
                 'RLIMIT_CORE': list(resource.getrlimit(resource.RLIMIT_CORE)),
                 'RLIMIT_CPU': list(resource.getrlimit(resource.RLIMIT_CPU)),
                 'RLIMIT_FSIZE': list(resource.getrlimit(resource.RLIMIT_FSIZE)),
                 'affinity': sorted(os.sched_getaffinity(0))}
        signal.pthread_sigmask(signal.SIG_SETMASK, set(request['original_signal_mask']))
        probe['signal_mask'] = sorted(map(int, signal.pthread_sigmask(signal.SIG_BLOCK, set())))
        # The worker is single-threaded. This records actual child limits after
        # exactly the established preexec policy, before exec of the real tool.
        # Supervisor preopens this audit FD before any tool UID drop. Writing
        # through it preserves callers whose cwd is usable but whose absolute
        # ancestor path is intentionally not traversable by the target UID.
        os.write(probe_fd,(json.dumps(probe,sort_keys=True)+'\n').encode())
        os.close(probe_fd)

    handlers = {sig: signal.signal(sig, cancelled) for sig in (signal.SIGTERM, signal.SIGINT)}
    try:
        # Spawn inherited blocked TERM/INT, closing cancellation before the
        # parent can register our handle. Unblock only inside this try after
        # handlers/subreaper/PDEATHSIG exist; the actual tool restores the
        # caller's original mask in its single-threaded bound() preexec.
        signal.pthread_sigmask(signal.SIG_SETMASK, set(request['original_signal_mask']) - {signal.SIGTERM, signal.SIGINT})
        checkpoint()
        with contextlib.ExitStack() as streams:
            out=streams.enter_context(Path(request['log']).open('xb'))
            err=streams.enter_context(Path(request['stderr_log']).open('xb')) if request.get('stderr_log') else subprocess.STDOUT
            probe_file=streams.enter_context(Path(request['log']+'.child-limits.json').open('xb'))
            probe_fd=probe_file.fileno()
            if stdin_fd is not None:
                actual=stdin_snapshot(stdin_fd)
                if actual!=stdin_binding['before']:raise BoundedRuntimeError('supervisor inherited another stdin descriptor or payload')
                record['stdin_binding']['supervisor_before']=actual
            options={} if request.get('tool_uid') is None else dict(user=request['tool_uid'],group=request['tool_uid'],extra_groups=[])
            process = subprocess.Popen(request['argv'], cwd=request['cwd'], stdout=out,
                                       stderr=err, start_new_session=True,
                                       stdin=(stdin_fd if stdin_fd is not None else subprocess.DEVNULL) if mode=='inherited_file_stdio_v1' else None,
                                       preexec_fn=bound, env=env_for(limits,mode), pass_fds=(probe_fd,), **options)
            root = stat(process.pid)
            if root is not None:
                owned[process.pid] = root['start']
            record.update(status='running', pid=process.pid,
                          pid_start_ticks=root['start'] if root else None)
            checkpoint()
            last_checkpoint = time.monotonic()
            while process.poll() is None:
                capture()
                if time.monotonic() - began >= float(limits['timeout_sec']):
                    record['timed_out'] = True
                    raise subprocess.TimeoutExpired(request['argv'], limits['timeout_sec'])
                if time.monotonic() - last_checkpoint >= 1:
                    checkpoint()
                    last_checkpoint = time.monotonic()
                time.sleep(0.05)
            record['exit_code'] = process.returncode
            if process.returncode:
                raise RuntimeError('trusted subprocess exited ' + str(process.returncode))
    except BaseException as exc:
        failure = exc
        record.update(error_type=type(exc).__name__, error=str(exc), status='failed')
    finally:
        for sig in handlers:
            signal.signal(sig, signal.SIG_IGN)
        try:
            cleanup()
        except BaseException as exc:
            record['cleanup_errors'].append('cleanup exception: ' + repr(exc))
            # Independent best effort fallback uses the exact already-pinned
            # handles. Failure is never reported as successful cleanup.
            try:
                rows = process_table()
                signal_owned(signal.SIGKILL, rows)
                reap()
                record['owned_remaining'] = live(process_table())
            except BaseException as inner:
                record['cleanup_errors'].append('cleanup fallback: ' + repr(inner))
        if process is not None:
            record['exit_code'] = process.poll()
        if stdin_fd is not None:
            try:
                record['stdin_binding']=finish_stdin_file(stdin_fd,record['stdin_binding'])
            except BaseException as exc:
                record['stdin_binding']['inputs_unchanged']=False
                record['stdin_binding']['integrity_error']=repr(exc)
                if failure is None:failure=exc
            finally:
                os.close(stdin_fd)
                record['stdin_binding']['supervisor_original_descriptor_closed']=True
        clean = not record['owned_remaining'] and (process is None or process.poll() is not None) and not record['cleanup_errors']
        record['owned_process_tree_reaped'] = clean
        record['owned_process_group_reaped'] = clean
        record['status'] = 'passed' if failure is None and clean else 'failed'
        try:
            checkpoint()
        finally:
            for fd in handles.values():
                os.close(fd)
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
    return 0 if record['status'] == 'passed' else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--worker', required=True)
    arguments = parser.parse_args()
    sys.exit(worker(arguments.worker))
