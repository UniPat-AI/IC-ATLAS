"""Execution-only capacity and telemetry for successive verifier P stages.

Every callback retains its original numerical producer.  A stage drains before
the next stage starts, so capture and numeric reservations cannot overlap.
"""
import contextlib
import json
import math
import os
from pathlib import Path
import re
import threading
import time


def _unescape(value):
    return re.sub(r'\\([0-7]{3})', lambda m: chr(int(m[1], 8)), value)


def cgroup_scopes():
    membership = next((row.split(':', 2)[2] for row in
                       Path('/proc/self/cgroup').read_text().splitlines()
                       if row.startswith('0::')), None)
    if membership is None:
        raise RuntimeError('actual cgroup v2 membership is required')
    candidates = []
    for row in Path('/proc/self/mountinfo').read_text().splitlines():
        left, right = row.split(' - ', 1)
        if right.split()[0] != 'cgroup2':
            continue
        fields = left.split()
        root, mount = Path(_unescape(fields[3])), Path(_unescape(fields[4]))
        try:
            relative = Path(membership).relative_to(root)
        except ValueError:
            # A cgroup namespace may report '/' while the mount root is the
            # outer namespace's complete container path.
            if membership != '/':
                continue
            relative = Path('.')
        current = mount / relative
        if (current / 'memory.current').is_file():
            candidates.append((current, mount))
    if not candidates:
        raise RuntimeError('cannot resolve the actual parent memory cgroup')
    current, mount = max(candidates, key=lambda item: len(item[0].parts))
    scopes = []
    while True:
        scopes.append(current)
        if current == mount:
            break
        current = current.parent
    return scopes


def capacity_snapshot(declared_cpus, declared_memory_bytes):
    affinity = sorted(os.sched_getaffinity(0))
    cpu_limit = min(float(declared_cpus), float(len(affinity)))
    scopes = []
    for root in cgroup_scopes():
        current = int((root / 'memory.current').read_text())
        raw_max = (root / 'memory.max').read_text().strip()
        maximum = None if raw_max == 'max' else int(raw_max)
        cpu_file = root / 'cpu.max'
        cpu = cpu_file.read_text().split() if cpu_file.is_file() else ['max', '100000']
        if cpu[0] != 'max':
            cpu_limit = min(cpu_limit, int(cpu[0]) / int(cpu[1]))
        events = {}
        for row in (root / 'memory.events').read_text().splitlines():
            key, value = row.split()
            events[key] = int(value)
        scopes.append(dict(path=str(root), current_bytes=current,
                           limit_bytes=maximum, cpu_max=cpu, memory_events=events))
    own = scopes[0]
    available = declared_memory_bytes - own['current_bytes']
    for scope in scopes:
        if scope['limit_bytes'] is not None:
            available = min(available, scope['limit_bytes'] - scope['current_bytes'])
    meminfo = dict(row.split(':', 1) for row in Path('/proc/meminfo').read_text().splitlines())
    available = min(available, int(meminfo['MemAvailable'].split()[0]) * 1024)
    return dict(monotonic=time.monotonic(), affinity=affinity,
                effective_cpus=max(1, math.floor(cpu_limit)),
                available_bytes=available, own_current_bytes=own['current_bytes'],
                declared_cpus=declared_cpus, declared_memory_bytes=declared_memory_bytes,
                scopes=scopes)


def worker_count(snapshot, requested, case_count, envelope_bytes, reserve_bytes):
    if any(type(v) is not int or v < 1 for v in
           (requested, case_count, envelope_bytes, reserve_bytes)):
        raise ValueError('positive integer stage capacity parameters required')
    memory_workers = (snapshot['available_bytes'] - reserve_bytes) // envelope_bytes
    workers = min(requested, case_count, snapshot['effective_cpus'], memory_workers)
    if workers < 1:
        raise RuntimeError('insufficient actual parent memory for one complete power window')
    return workers


class StageBudget:
    def __init__(self, policy, stage, requested, case_count, output, cancel_owned):
        if (policy.get('format') != 'chip-verifier-power-budget-v1'
                or policy.get('declared_cpus') != 32
                or policy.get('declared_memory_mb') != 102400
                or type(requested) is not int or requested != 32
                or stage not in ('capture', 'numeric')):
            raise ValueError('fixed verifier32/100GiB requested32 execution policy required')
        self.policy, self.stage = policy, stage
        self.output, self.cancel_owned = Path(output), cancel_owned
        if self.output.exists():
            raise ValueError('fresh execution capacity receipt required')
        self.declared_bytes = policy['declared_memory_mb'] * 1048576
        self.initial = capacity_snapshot(policy['declared_cpus'], self.declared_bytes)
        self.workers = worker_count(self.initial, requested, case_count,
            policy['stages'][stage]['per_window_envelope_mb'] * 1048576,
            policy['reserve_mb'] * 1048576)
        self.lock, self.stop = threading.Lock(), threading.Event()
        self.windows, self.active, self.max_active = {}, 0, 0
        self.max_observed_current = self.initial['own_current_bytes']
        self.minimum_observed_available = self.initial['available_bytes']
        self.monitor_error, self.samples = None, 0
        self.started = time.monotonic()
        self.closed = False
        self.thread = threading.Thread(target=self._monitor, daemon=True,
                                       name='power-parent-budget')
        self._write('prepared')

    def _write(self, status):
        value = dict(format='chip-verifier-power-stage-capacity-v1', stage=self.stage,
            status=status, requested_workers=32, executor_workers=self.workers,
            policy=self.policy, initial=self.initial, maximum_actual_callbacks=self.max_active,
            parent_current_peak_observed_bytes=self.max_observed_current,
            parent_available_min_observed_bytes=self.minimum_observed_available,
            parent_memory_peak_is_not_per_window_peak=True, monitor_samples=self.samples,
            windows=list(self.windows.values()), monitor_error=self.monitor_error,
            elapsed_seconds=time.monotonic() - self.started, closed=self.closed)
        temporary = self.output.with_name(self.output.name + '.tmp')
        temporary.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')
        os.replace(temporary, self.output)

    def _monitor(self):
        try:
            while not self.stop.wait(0.25):
                snap = capacity_snapshot(self.policy['declared_cpus'], self.declared_bytes)
                with self.lock:
                    self.samples += 1
                    self.max_observed_current = max(self.max_observed_current, snap['own_current_bytes'])
                    self.minimum_observed_available = min(self.minimum_observed_available,
                                                           snap['available_bytes'])
                    if snap['available_bytes'] < self.policy['emergency_headroom_mb'] * 1048576:
                        raise RuntimeError('power stage exhausted actual parent safety headroom')
                    if self.samples % 4 == 0:
                        self._write('running')
        except BaseException as error:
            with self.lock:
                self.monitor_error = type(error).__name__ + ': ' + str(error)
            self.cancel_owned()

    @contextlib.contextmanager
    def window(self, ordinal, item):
        with self.lock:
            if self.monitor_error is not None:
                raise RuntimeError(self.monitor_error)
            self.active += 1
            self.max_active = max(self.max_active, self.active)
            row = dict(ordinal=ordinal, id=item['id'], started=time.monotonic(), status='running')
            self.windows[ordinal] = row
        try:
            yield
        except BaseException:
            with self.lock:
                row['status'] = 'failed'
            raise
        else:
            with self.lock:
                row['status'] = 'complete'
        finally:
            with self.lock:
                row['ended'] = time.monotonic()
                self.active -= 1

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, kind, value, traceback):
        self.stop.set()
        self.thread.join()
        with self.lock:
            self.closed = True
            self._write('complete' if kind is None and self.monitor_error is None else 'failed')
        if kind is None and self.monitor_error is not None:
            raise RuntimeError(self.monitor_error)
        return False
