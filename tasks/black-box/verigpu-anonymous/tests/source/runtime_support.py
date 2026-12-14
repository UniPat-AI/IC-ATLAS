"""Bounded local file and owned-process operations shared by transport tools."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import signal
import selectors
import stat
import subprocess
import time


class TransportError(ValueError):
    pass


class Interrupted(BaseException):
    def __init__(self, signum):
        self.signum = signum
        super().__init__('external signal ' + str(signum))


def remaining(deadline):
    left = deadline - time.monotonic()
    if left <= 0:
        raise TimeoutError('overall operation deadline expired')
    return left


def canonical(path, root=None):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise TransportError('absolute path without parent traversal required: ' + str(path))
    if root is not None:
        root = Path(root)
        if not path.is_relative_to(root) or path == root:
            raise TransportError('path outside required root: ' + str(path))
    current = Path('/')
    for part in path.parts[1:]:
        current /= part
        try:
            node = current.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(node.st_mode):
            raise TransportError('symlink path component: ' + str(current))
    if path.resolve(strict=False) != path:
        raise TransportError('noncanonical path: ' + str(path))
    return path


def parent_fd(path, create=False):
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts or not path.name:
        raise TransportError('invalid file path')
    canonical(path.parent)
    fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in path.parts[1:-1]:
            if create:
                try:
                    os.mkdir(part, 0o755, dir_fd=fd)
                except FileExistsError:
                    pass
            new = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                          dir_fd=fd)
            os.close(fd)
            fd = new
        return fd, path.name
    except BaseException:
        os.close(fd)
        raise


def read_bytes(path, limit=4 * 1024 * 1024, deadline=None):
    if deadline is not None:
        remaining(deadline)
    parent, name = parent_fd(path)
    fd = None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise TransportError('single-link regular file required: ' + str(path))
        if before.st_size > limit:
            raise TransportError('file exceeds byte limit: ' + str(path))
        chunks = []
        size = 0
        while True:
            if deadline is not None:
                remaining(deadline)
            block = os.read(fd, min(65536, limit + 1 - size))
            if not block:
                break
            chunks.append(block)
            size += len(block)
            if size > limit:
                raise TransportError('file exceeds byte limit: ' + str(path))
        after = os.fstat(fd)
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (
                after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise TransportError('file changed during read: ' + str(path))
        if deadline is not None:
            remaining(deadline)
        return b''.join(chunks)
    finally:
        if fd is not None:
            os.close(fd)
        os.close(parent)


def parse_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise TransportError('duplicate JSON key: ' + key)
            result[key] = value
        return result
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(
                          TransportError('nonfinite JSON constant: ' + value)))


def load_json(path, limit=4 * 1024 * 1024, deadline=None):
    value=parse_json(read_bytes(path,limit,deadline))
    if deadline is not None:remaining(deadline)
    return value


def terminal_stderr(value, timeout=1):
    data=(json.dumps(value,allow_nan=False)+'\n').encode()[:8*1024*1024]
    deadline=time.monotonic()+timeout
    old=os.get_blocking(2)
    try:
        os.set_blocking(2,False)
        while data and time.monotonic()<deadline:
            try:data=data[os.write(2,data[:65536]):]
            except BlockingIOError:time.sleep(min(.01,max(0,deadline-time.monotonic())))
    except OSError:
        pass
    finally:
        try:os.set_blocking(2,old)
        except OSError:pass


def new_file(path, deadline=None):
    if deadline is not None:
        remaining(deadline)
    parent, name = parent_fd(path, create=True)
    try:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW |
                     os.O_NONBLOCK, 0o644, dir_fd=parent)
        return os.fdopen(fd, 'wb', buffering=0)
    finally:
        os.close(parent)


def write_bytes(path, data, deadline=None, limit=8 * 1024 * 1024):
    if len(data) > limit:
        raise TransportError('output exceeds byte limit')
    with new_file(path, deadline) as handle:
        offset = 0
        while offset < len(data):
            if deadline is not None:
                remaining(deadline)
            offset += handle.write(data[offset:offset + 65536])


def save_json(path, value, deadline=None, limit=8 * 1024 * 1024):
    write_bytes(path, (json.dumps(value, indent=2, allow_nan=False) + '\n').encode(), deadline, limit=limit)


def remove_leaf(path):
    # Unlink the directory entry itself, including hostile symlink/FIFO rewards.
    parent, name = parent_fd(path)
    try:
        try:
            os.unlink(name, dir_fd=parent)
        except FileNotFoundError:
            pass
    finally:
        os.close(parent)


def digest(path, deadline=None, limit=256 * 1024 * 1024):
    parent, name = parent_fd(path)
    fd = None
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > limit:
            raise TransportError('bounded single-link regular digest input required: '+str(path))
        value = hashlib.sha256();size = 0
        while True:
            if deadline is not None:remaining(deadline)
            data = os.read(fd, 1024 * 1024)
            if not data:break
            size += len(data)
            if size > limit:raise TransportError('digest exceeds byte limit')
            value.update(data)
        after = os.fstat(fd)
        if (before.st_size, before.st_mtime_ns, before.st_ctime_ns) != (after.st_size, after.st_mtime_ns, after.st_ctime_ns):
            raise TransportError('digest input changed during read')
        return value.hexdigest()
    finally:
        if fd is not None:os.close(fd)
        os.close(parent)


def tree_inventory(root, deadline=None, normalized=False, max_bytes=512 * 1024 * 1024):
    root = canonical(root)
    rows = {}
    consumed = 0
    def visit(path):
        nonlocal consumed
        if deadline is not None:
            remaining(deadline)
        node = path.lstat()
        mode = stat.S_IMODE(node.st_mode)
        if mode & 0o7000:
            raise TransportError('forbidden special permission bits: ' + str(path))
        if stat.S_ISDIR(node.st_mode):
            kind = 'directory'
        elif stat.S_ISREG(node.st_mode) and node.st_nlink == 1:
            kind = 'file'
        else:
            raise TransportError('non-selfcontained node: ' + str(path))
        if normalized and mode != (0o755 if kind == 'directory' else 0o644):
            raise TransportError('export mode must be 755/644: ' + str(path))
        row = {'kind': kind, 'mode': mode}
        rows[str(path.relative_to(root))] = row
        if len(rows) > 100000:
            raise TransportError('tree exceeds node limit')
        if kind == 'file':
            consumed += node.st_size
            if consumed > max_bytes:
                raise TransportError('tree exceeds byte limit')
            row['sha256'] = digest(path, deadline, max_bytes)
            row['size'] = node.st_size
        else:
            for child in path.iterdir():
                visit(child)
    visit(root)
    return rows


def enable_subreaper():
    # Ownership requires a child-free isolated parent before command launch.
    if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), 'PR_SET_CHILD_SUBREAPER failed')


def group_exists(pgid):
    try:
        os.killpg(pgid, 0)
        return True
    except ProcessLookupError:
        return False


def _proc_identity(pid):
    try:
        fields = Path('/proc', str(pid), 'stat').read_text().rpartition(') ')[2].split()
        return {'pid': pid, 'start': int(fields[19]), 'state': fields[0],
                'ppid': int(fields[1]), 'pgid': int(fields[2])}
    except (FileNotFoundError, ProcessLookupError):
        return None


def _proc_children(pid):
    children = set()
    try:
        for task in Path('/proc', str(pid), 'task').glob('*'):
            try:
                children.update(map(int, (task / 'children').read_text().split()))
            except (FileNotFoundError, ProcessLookupError):
                pass
    except (FileNotFoundError, ProcessLookupError):
        # A task directory may disappear while scandir/glob is advancing.
        # The next ownership refresh still checks adopted/known descendants.
        pass
    return children


class OwnedProcesses:
    """One sequential launch in an isolated, single-threaded, child-free parent.

    No unrelated child launch is supported during this object's lifetime. The
    empty initial family makes adopted orphans unambiguous. PID and kernel start
    time guard signals and waits even after setsid or double-fork.
    """
    def __init__(self):
        self.parent = os.getpid()
        self.preflight()
        self.owned = {}
        self.requested_signals = {}

    def preflight(self):
        if os.getpid() != self.parent:
            raise TransportError('process ownership parent changed')
        tasks = list(Path('/proc', str(self.parent), 'task').iterdir())
        children = _proc_children(self.parent)
        if len(tasks) != 1 or children:
            raise TransportError('ambiguous process ownership: isolated single-threaded parent with no preexisting children required')

    def attach(self, child):
        row = _proc_identity(child.pid)
        if row is not None:
            self.owned[child.pid] = row

    def refresh(self, deadline=None):
        queue = list(self.owned)
        for pid in _proc_children(os.getpid()):
            row = _proc_identity(pid)
            if row:
                self.owned.setdefault(pid, row)
                queue.append(pid)
        visited = set()
        while queue:
            if deadline is not None:
                remaining(deadline)
            pid = queue.pop()
            if pid in visited:
                continue
            visited.add(pid)
            if len(visited) > 10000:
                raise TransportError('owned descendant limit exceeded')
            row = _proc_identity(pid)
            old = self.owned.get(pid)
            if not row or not old or row['start'] != old['start']:
                self.owned.pop(pid, None)
                continue
            self.owned[pid] = row
            for descendant in _proc_children(pid):
                observed = _proc_identity(descendant)
                if observed:
                    self.owned.setdefault(descendant, observed)
                    queue.append(descendant)
        return dict(self.owned)

    def signal_all(self, signum):
        errors = []
        for pid, old in list(self.owned.items()):
            row = _proc_identity(pid)
            if not row or row['start'] != old['start'] or row['state'] == 'Z':
                continue
            try:
                os.kill(pid, signum)
                self.requested_signals.setdefault((pid, old['start']), []).append(int(signum))
            except ProcessLookupError:
                pass
            except OSError as error:
                errors.append('kill owned pid %d: %r' % (pid, error))
        return errors


def cleanup_group(child, timeout=2.0, deadline=None, owned=None):
    deadline = min(deadline, time.monotonic() + timeout) if deadline else time.monotonic() + timeout
    if owned is None:
        return {'pgid': child.pid, 'errors': ['cleanup requires ownership established before launch; no processes signaled or reaped'],
                'reaped_descendants': [], 'external_signals': [],
                'leader_exit_code': child.returncode}
    record = {'pgid': child.pid, 'errors': [], 'reaped_descendants': [],'external_signals':[]}
    def drain():
        try:child.poll()
        except OSError as error:record['errors'].append('poll: '+repr(error));return
        for pid, old in list(owned.owned.items()):
            if pid == child.pid:
                continue
            row = _proc_identity(pid)
            if not row or row['start'] != old['start']:
                continue
            try:
                waited, status = os.waitpid(pid, os.WNOHANG)
                if waited:
                    code = os.waitstatus_to_exitcode(status)
                    requested = list(owned.requested_signals.get((waited, old['start']), []))
                    intentional = code < 0 and -code in requested
                    result = {'pid': waited, 'start': old['start'], 'wait_status': status,
                              'exit_code': code, 'cleanup_requested_signals': requested,
                              'intentional_cleanup_signal': intentional,
                              'original_failure': code != 0 and not intentional}
                    record['reaped_descendants'].append(result)
                    if result['original_failure']:
                        record['errors'].append('owned descendant failed: ' + repr(result))
            except ChildProcessError:
                pass
            except OSError as error:
                record['errors'].append('waitpid: '+repr(error))
    def send(signum):
        record['errors'].extend(owned.signal_all(signum))
    previous={}
    def deferred_interrupt(signum,frame):record['external_signals'].append(signum)
    try:
        for signum in (signal.SIGTERM,signal.SIGINT):
            previous[signum]=signal.signal(signum,deferred_interrupt)
        owned.refresh(deadline)
        drain()
        record['group_present_after_leader_wait'] = group_exists(child.pid)
        if owned.owned:
            send(signal.SIGTERM)
            term_until = min(deadline, time.monotonic() + timeout / 3)
            while time.monotonic() < term_until:
                drain()
                if not owned.refresh(deadline):
                    break
                send(signal.SIGTERM)
                time.sleep(0.01)
            if owned.refresh(deadline):
                record['escalated_to_kill'] = True
                send(signal.SIGKILL)
        while time.monotonic() < deadline:
            drain()
            if not owned.refresh(deadline):break
            send(signal.SIGKILL)
            time.sleep(0.01)
    except Exception as error:
        record['errors'].append('cleanup: '+repr(error))
        send(signal.SIGKILL)
    finally:
        try:
            owned.refresh()
            drain()
            record['owned_remaining'] = list(owned.refresh().values())
        except Exception as error:
            record['owned_remaining'] = list(owned.owned.values())
            record['errors'].append('final descendant probe: '+repr(error))
        record['leader_exit_code'] = child.returncode
        record['cleanup_requested_signals'] = [
            {'pid': pid, 'start': start, 'signals': list(signals)}
            for (pid, start), signals in owned.requested_signals.items()]
        try:record['group_remaining'] = group_exists(child.pid)
        except OSError as error:
            record['group_remaining']=True;record['errors'].append('group probe: '+repr(error))
        for signum,handler in previous.items():signal.signal(signum,handler)
    if record['group_remaining'] or record['owned_remaining'] or child.returncode is None:
        record['errors'].append('owned group did not drain by cleanup deadline')
    return record


def run_process(argv, stdout_path, stderr_path, deadline, env=None, cwd=None,
                max_log_bytes=8 * 1024 * 1024, cleanup_deadline=None, stdin_path=None,
                log_redactions=()):
    record = {'argv': [str(x) for x in argv], 'started_at': time.time(),
              'actual_exit_code': None, 'launch_errno': None, 'timed_out': False,
              'external_signal': None, 'cleanup_errors': []}
    child = None
    inp = None
    input_view = memoryview(b'')
    interrupted = None
    owned = None
    try:
        owned = OwnedProcesses()
        redactions=[value.encode() if type(value) is str else value for value in log_redactions]
        if any(type(value) is not bytes or not value or len(value)>65536 for value in redactions):
            raise TransportError('invalid log redaction tokens')
        tail_size=max([len(value)-1 for value in redactions],default=0)
        if stdin_path is not None:
            raw = read_bytes(stdin_path, 1024 * 1024, deadline)
            # A bounded pipe input is sent through the same nonblocking selector.
            input_view = memoryview(raw)
        with new_file(stdout_path, deadline) as out, new_file(stderr_path, deadline) as err, selectors.DefaultSelector() as selector:
            owned.preflight()
            enable_subreaper()
            child = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd,
                                     start_new_session=True, stdin=subprocess.PIPE if stdin_path else subprocess.DEVNULL)
            owned.attach(child)
            record['pid'] = child.pid
            if stdin_path is not None:
                inp=child.stdin
                os.set_blocking(inp.fileno(),False)
                selector.register(inp,selectors.EVENT_WRITE,None)
            for pipe, handle in [(child.stdout, out), (child.stderr, err)]:
                os.set_blocking(pipe.fileno(), False)
                selector.register(pipe, selectors.EVENT_READ, [handle, 0,b''])
            def redact(data,final=False):
                if not redactions:return data,b''
                output=bytearray();index=0
                end=len(data) if final else max(0,len(data)-tail_size)
                while index<end:
                    token=next((value for value in redactions if data.startswith(value,index)),None)
                    if token:
                        output.extend(b'<redacted>');index+=len(token)
                    else:output.append(data[index]);index+=1
                return bytes(output),data[index:]
            def collect(wait):
                nonlocal input_view
                events = selector.select(wait)
                for key, _ in events:
                    if key.data is None:
                        if input_view:
                            try:input_view=input_view[os.write(key.fd,input_view[:65536]):]
                            except BrokenPipeError:input_view=input_view[len(input_view):]
                        if not input_view:
                            selector.unregister(key.fileobj);key.fileobj.close()
                        continue
                    block = os.read(key.fd, 65536)
                    if not block:
                        filtered,_=redact(key.data[2],True)
                        key.data[0].write(filtered)
                        key.data[2]=b''
                        selector.unregister(key.fileobj)
                        continue
                    handle, size,tail = key.data
                    allowed = min(len(block), max_log_bytes - size)
                    if allowed:
                        filtered,key.data[2]=redact(tail+block[:allowed])
                        handle.write(filtered)
                    key.data[1] += len(block)
                    if key.data[1] > max_log_bytes:
                        filtered,_=redact(key.data[2],True);handle.write(filtered);key.data[2]=b''
                        raise TransportError('process log exceeds byte limit')
                return bool(events)
            while child.poll() is None:
                remaining(deadline)
                owned.refresh(deadline)
                collect(min(0.02, remaining(deadline)))
            record['actual_exit_code'] = child.returncode
            if inp is not None and not inp.closed:
                selector.unregister(inp);inp.close()
            record['cleanup'] = cleanup_group(child, deadline=cleanup_deadline, owned=owned)
            while selector.get_map():
                remaining(deadline)
                if not collect(0):
                    raise TransportError('pipe did not close after owned group cleanup')
    except Interrupted as error:
        record['external_signal'] = error.signum
        interrupted = error
    except TimeoutError as error:
        record['timed_out'] = True
        record['error'] = str(error)
    except OSError as error:
        record['launch_errno'] = error.errno
        record['error'] = repr(error)
    except Exception as error:
        record['error'] = repr(error)
    finally:
        if child is not None:
            if 'cleanup' not in record:
                record['cleanup'] = cleanup_group(child, deadline=cleanup_deadline, owned=owned)
            record['cleanup_errors'] = record['cleanup']['errors']
            record['actual_exit_code'] = child.returncode
            for pipe in (child.stdout, child.stderr):
                if pipe is not None:
                    pipe.close()
            if inp is not None and not inp.closed:inp.close()
            if record['cleanup'].get('external_signals') and interrupted is None:
                interrupted=Interrupted(record['cleanup']['external_signals'][0])
                record['external_signal']=interrupted.signum
        record['finished_at'] = time.time()
    return record, interrupted
