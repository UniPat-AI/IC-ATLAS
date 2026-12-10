"""One process-local admission lease shared by public sessions and batch runs."""
import contextlib
import os
import select
import socket
import threading
import secrets
import signal
import time
from pathlib import Path


def child_identity(pid):
    try:
        fields = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
        return {'pid': pid, 'parent': int(fields[1]), 'group': int(fields[2]),
                'start': int(fields[19]), 'state': fields[0]}
    except (OSError, ValueError, IndexError):
        return None


def owned_children():
    """Only direct children of this service, including children of its threads."""
    found = {}
    for entry in Path('/proc/self/task').glob('*/children'):
        try:
            pids = entry.read_text().split()
        except OSError:
            continue
        for value in pids:
            identity = child_identity(int(value))
            if identity is not None and identity['parent'] == os.getpid():
                found[(identity['pid'], identity['start'])] = identity
    return found


class ChildHandle:
    """A failed constructor's owned child; PID reuse cannot select another process."""
    def __init__(self, identity):
        self.pid, self.start, self.group = identity['pid'], identity['start'], identity['group']

    def poll(self):
        identity = child_identity(self.pid)
        if identity is None or identity['start'] != self.start:
            return 0
        if identity['state'] == 'Z':
            try:
                pid, status = os.waitpid(self.pid, os.WNOHANG)
                if pid:
                    return status
            except ChildProcessError:
                if child_identity(self.pid) is None:
                    return 0
        return None

    def kill(self):
        identity = child_identity(self.pid)
        if identity is None or identity['start'] != self.start:
            return
        if identity['group'] == self.pid:
            os.killpg(self.pid, signal.SIGKILL)
        else:
            os.kill(self.pid, signal.SIGKILL)

    def wait(self, timeout=5):
        deadline = time.monotonic() + timeout
        while self.poll() is None:
            if time.monotonic() >= deadline:
                raise RuntimeError('owned constructor child has not been reaped')
            time.sleep(.01)
        return 0


def require_one(name, value=None):
    value = os.environ.get(name, '1') if value is None else str(value)
    if value != '1':
        raise ValueError(name + ' must be exactly 1 (sessions and batch share one instance)')
    return 1


for _name in ('PROBE_MAX_SESSIONS', 'PROBE_MAX_RUNS', 'PROBE_MAX_INSTANCES'):
    require_one(_name)


class Lease:
    def __init__(self, gate, kind):
        self.gate, self.kind = gate, kind

    def release(self):
        with self.gate.lock:
            if self.gate.owner is self:
                self.gate.owner = None


class InstanceBusy(ValueError):
    busy = True


class SingleInstance:
    def __init__(self):
        self.lock = threading.Lock()
        self.owner = None

    def acquire(self, kind):
        with self.lock:
            if self.owner is not None:
                raise InstanceBusy('busy: the single chip instance is reserved by a ' + self.owner.kind +
                                 '; close that session or wait for its run to finish')
            lease = Lease(self, kind)
            self.owner = lease
            return lease

    def info(self):
        with self.lock:
            return dict(max_instances=1, instance_in_use=self.owner is not None,
                        instance_owner=None if self.owner is None else self.owner.kind)


GATE = SingleInstance()


class SessionAdmission:
    """A session holds admission while idle, and through complete model cleanup."""
    def __init__(self, active, model=None):
        self.active = active
        self.model = model
        self.lock = threading.Lock()
        self.lifecycle = threading.RLock()
        self.leases = {}
        self.models = {}
        self.processes = {}
        self.orphans = {}

    @staticmethod
    def owned_processes(model):
        found = []
        for owner in (model, getattr(model, 'transport', None)):
            process = getattr(owner, 'proc', None)
            if process is not None and all(hasattr(process, name) for name in ('poll', 'kill', 'wait')):
                found.append(process)
        return found

    def release(self, token):
        with self.lock:
            lease = self.leases.get(token)
            model = self.models.get(token)
            processes = list(self.processes.get(token, ()))
        if lease is not None:
            # The admission slot cannot reopen while cleanup left an owned
            # child alive, even if the service has already removed its token.
            if model is not None:
                processes += self.owned_processes(model)
                if not getattr(model, 'closed', False):
                    try:
                        model.close()
                    except Exception:
                        if not processes:
                            with self.lock:
                                self.orphans[token] = time.monotonic()
                            raise RuntimeError('model cleanup failed; instance remains busy')
            for process in processes:
                try:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
                    if process.poll() is None:
                        raise RuntimeError('model cleanup incomplete; instance remains busy')
                except Exception as error:
                    with self.lock:
                        self.orphans[token] = time.monotonic()
                    raise RuntimeError('owned model cleanup failed; instance remains busy') from error
            with self.lock:
                self.leases.pop(token, None)
                self.models.pop(token, None)
                self.processes.pop(token, None)
                self.orphans.pop(token, None)
            lease.release()

    def dispatch(self, request, invoke):
        # A token must not be closed between the backend's commit and our
        # registration of its cleanup owner. Metadata requests remain free.
        # Open owns GATE before constructing and validates token liveness
        # after registration. Recovery must be able to cancel a constructor
        # instead of waiting on its now-unbounded normal execution.
        if isinstance(request, dict) and request.get('op') in ('close', 'close_all'):
            with self.lifecycle:
                return self._dispatch(request, invoke)
        return self._dispatch(request, invoke)

    def _dispatch(self, request, invoke):
        if not isinstance(request, dict):
            return invoke(request)
        op, token = request.get('op'), request.get('session')
        if op == 'close' and token in self.orphans and set(request) == {'op', 'session'}:
            self.release(token)
            return dict(ok=True)
        if op == 'open':
            lease = GATE.acquire('session')
            before = owned_children()
            try:
                result = invoke(request)
                token = result['session']
                with self.lock:
                    self.leases[token] = lease
                    model = self.model(token) if self.model is not None else None
                    self.models[token] = model
                    self.processes[token] = self.owned_processes(model) + [
                        ChildHandle(v) for key, v in owned_children().items() if key not in before]
                if not self.active(token):
                    self.release(token)
                    raise ValueError('session was closed while opening')
                return result
            except BaseException as error:
                chain, seen, current = [], set(), error
                while current is not None and id(current) not in seen:
                    chain.append(current)
                    seen.add(id(current))
                    current = current.__cause__ or current.__context__
                model = next((getattr(e, '_chip_partial_model') for e in chain
                              if getattr(e, '_chip_partial_model', None) is not None), None)
                processes = [p for e in chain for p in getattr(e, '_chip_partial_processes', ())]
                if model is not None:
                    processes += self.owned_processes(model)
                processes += [ChildHandle(v) for k, v in owned_children().items() if k not in before]
                if model is not None or any(p.poll() is None for p in processes):
                    token = secrets.token_hex(16)
                    with self.lock:
                        self.leases[token] = lease
                        self.models[token] = model
                        self.processes[token] = processes
                        self.orphans[token] = time.monotonic()
                    raise ValueError('constructor cleanup is incomplete; instance remains busy. '
                                       'Use sessions and close the cleanup_pending token ' + token) from error
                lease.release()  # no child remains, including unreaped children
                raise
        try:
            result = invoke(request)
            if op == 'info':
                result.update(GATE.info())
                result['cleanup_pending'] = len(self.orphans)
                for field in ('open_sessions', 'active_sessions'):
                    if field in result:
                        result[field] += len(self.orphans)
            elif op == 'sessions':
                now = time.monotonic()
                result['sessions'] += [dict(session=t, cleanup_pending=True, time_fs=0,
                                             idle_seconds=round(now-created, 1))
                                       for t, created in list(self.orphans.items())]
            elif op == 'close_all':
                recovered = 0
                for current in list(self.orphans):
                    self.release(current)
                    recovered += 1
                result['closed'] = result.get('closed', 0) + recovered
            return result
        except (ValueError, TypeError, KeyError):
            raise  # malformed input does not close a healthy active session
        except BaseException:
            with self.lifecycle:
                try:
                    if token is not None and self.active(token):
                        invoke({'op': 'close', 'session': token})
                finally:
                    if token is not None and not self.active(token):
                        self.release(token)
            raise
        finally:
            if op == 'close' and not self.active(token):
                self.release(token)
            elif op == 'close_all' and set(request) == {'op'}:
                for current in list(self.leases):
                    if not self.active(current):
                        self.release(current)


@contextlib.contextmanager
def watch_disconnect(connection, cancel):
    """Cancel only the admitted batch's owned process if its peer disappears."""
    done = threading.Event()

    def watch():
        while not done.wait(0.05):
            try:
                ready, _, _ = select.select([connection], [], [], 0)
                if ready and connection.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT) == b'':
                    cancel()
            except (OSError, ValueError):
                if not done.is_set():
                    cancel()

    worker = threading.Thread(target=watch, daemon=True)
    worker.start()
    try:
        yield
    finally:
        done.set()
        worker.join(timeout=1)
