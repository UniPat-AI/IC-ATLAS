"""One live reference model, shared by persistent sessions and batch replay."""
import os
import threading


class InstanceBusy(ValueError):
    pass


class ConstructionFailure(RuntimeError):
    """Construction left a resource whose cleanup must be retried explicitly."""
    def __init__(self, resource):
        super().__init__('model construction cleanup failed; recover its token with sessions and retry close')
        self.resource = resource


def close_confirmed(resource):
    """A no-op or partial close cannot release the shared instance slot."""
    owned = getattr(resource, '_instance_processes', None)
    if owned is None:
        owned = []
        resource._instance_processes = owned
    before = getattr(resource, 'proc', None)
    if before is not None and all(before is not process for process in owned):
        owned.append(before)
    if before is None:
        # Preserve ownership even if an unsuccessful close cleared its pointer.
        live = [process for process in owned if process.poll() is None]
        if len(live) == 1:
            resource.proc = live[0]
    resource.close()
    after = getattr(resource, 'proc', None)
    if after is not None and all(after is not process for process in owned):
        owned.append(after)
    for process in owned:
        if process.poll() is None:
            raise RuntimeError('model child remains live; retry close')
        process.wait(timeout=0)


def cleanup_construction(resource):
    try:
        close_confirmed(resource)
    except BaseException as error:
        raise ConstructionFailure(resource) from error


def single_limit(*names):
    for name in names:
        if os.environ.get(name, '1') != '1':
            raise RuntimeError(name + ' is fixed at 1')
    return 1


class Lease:
    def __init__(self, quota, kind):
        self.quota, self.kind, self.released = quota, kind, False

    def release(self):
        with self.quota.lock:
            if not self.released:
                self.released = True
                self.quota.current = None

    def release_when_reaped(self, process):
        """A slow OS reap must not admit a second child or strand the slot."""
        if process is None or process.poll() is not None:
            self.release()
            return
        def wait_owned():
            process.wait()
            self.release()
        threading.Thread(target=wait_owned, daemon=True).start()


class InstanceQuota:
    def __init__(self):
        self.lock = threading.Lock()
        self.current = None

    def acquire(self, kind):
        with self.lock:
            if self.current is not None:
                raise InstanceBusy('busy: one simulation instance is already live; '
                    'list and close its persistent session, or wait for its batch run to finish')
            lease = Lease(self, kind)
            self.current = lease
            return lease

    def info(self):
        with self.lock:
            return {'max_live_instances': 1, 'live_instances': int(self.current is not None),
                    'live_instance_kind': None if self.current is None else self.current.kind}


single_limit('PROBE_MAX_SESSIONS', 'PROBE_MAX_RUNS', 'PROBE_MAX_PARALLEL')
INSTANCE_QUOTA = InstanceQuota()
