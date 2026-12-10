"""Fresh pin replays with streamed input/output and one shared chip slot."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import selectors
import select
import signal
import socket
import subprocess
import tempfile
import threading
import time

from pin_codec import RunError, canonical_record, summary_json
from pin_transport import CHUNK_BYTES, MAX_REQUEST_BYTES, inspect_pin_stream
from pin_process import CleanupError, cleanup_process

FORMAT = 'chip-batch-run-v1'
RUN_TIMEOUT_SEC = None
MAX_CONCURRENT_RUNS = 1
SUMMARY_TAIL_BYTES = CHUNK_BYTES


def public_text(text):
    # Trusted paths and executor diagnostics are never client metadata.
    import re
    return re.sub(r'(?:/[^/\s\'":,()]+)+/([^/\s\'":,()]+)',
                  lambda m: m.group(0) if m.group(0).startswith('/app/') else '[private path]', str(text))


class ClientGone(Exception):
    pass


def client_hung_up(client):
    # Linux Unix-stream HUP also reports a full close with unread tail bytes.
    # A peer's write half-close alone must still allow it to read the reply.
    poller = select.poll()
    poller.register(client, select.POLLHUP | select.POLLERR | select.POLLNVAL)
    return any(flags & (select.POLLHUP | select.POLLERR | select.POLLNVAL)
               for _, flags in poller.poll(0))


class ModelBusyError(RunError):
    pass


class ModelCapacity:
    def __init__(self):
        self.lock = threading.Lock()
        self.owner = None

    def reserve(self, kind, token):
        with self.lock:
            if self.owner is not None:
                raise ModelBusyError('reference busy: the single chip instance is occupied; '
                                     'use probe sessions or probe runs and explicitly close or cancel it')
            self.owner = (kind, token)

    def release(self, kind, token):
        with self.lock:
            if self.owner == (kind, token):
                self.owner = None


def file_sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(CHUNK_BYTES), b''):
            digest.update(block)
    return digest.hexdigest()


class BatchRunner:
    def __init__(self, model, model_sha256, diagnostics):
        self.model, self.model_sha256 = Path(model), model_sha256
        self.diagnostics = Path(diagnostics)
        self.capacity = ModelCapacity()
        self.lock = threading.RLock()
        self.active, self.runs, self.closing = {}, 0, False

    def list_runs(self):
        with self.lock:
            return [dict(run=token, state=value['phase']) for token, value in self.active.items()]

    def info(self):
        with self.lock:
            return dict(format=FORMAT, stimulus_format='chip-pin-stimulus-v1',
                        event_fields=['phase', 'value'], max_cycles=None, timeout_sec=None,
                        max_stimulus_bytes=None, max_rows=None, max_trace_bytes=None,
                        max_log_bytes=None, socket_idle_timeout_sec=None,
                        max_request_bytes=MAX_REQUEST_BYTES, upload_format='chip-input-chunks-v1',
                        max_concurrent=1, active=len(self.active), runs_so_far=self.runs,
                        active_runs=self.list_runs(), documentation='/app/OBSERVE.md',
                        record='complete sampled output transition rows',
                        pin_stimulus='chip-pin-stimulus-v1')

    @staticmethod
    def send(client, data, deadline=None):
        try:
            client.settimeout(None)
            client.sendall(data)
        except OSError as error:
            raise ClientGone('client disconnected') from error

    def _release_if_reaped(self, token, state):
        with state['lock']:
            proc = state['proc']
            reaped = proc is None or proc.poll() is not None
        if reaped:
            with self.lock:
                if self.active.get(token) is state:
                    self.active.pop(token)
                    self.capacity.release('run', token)
        return reaped

    def cancel(self, token):
        with self.lock:
            state = self.active.get(token)
        if state is None:
            raise RunError('unknown run')
        state['cancel'].set()
        state['phase'] = 'cancelling'
        try:
            state['client'].shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        with state['lock']:
            if state['proc'] is not None:
                failures = cleanup_process(state['proc'], group=True)
                if failures:
                    raise CleanupError(failures)
        if not self._release_if_reaped(token, state):
            raise RuntimeError('cancelled run model was not reaped')
        return dict(ok=True, cancelled=token)

    def close(self):
        with self.lock:
            self.closing = True
            tokens = list(self.active)
        for token in tokens:
            try:
                self.cancel(token)
            except RunError:
                pass

    def log(self, value):
        self.diagnostics.mkdir(parents=True, exist_ok=True)
        with (self.diagnostics / 'batch-runs.jsonl').open('a') as stream:
            stream.write(json.dumps(value) + '\n')

    def _upload(self, reader, target, state):
        count = 0
        while True:
            if state['cancel'].is_set():
                raise ClientGone('run cancelled')
            header = reader.readline(128)
            fields = header.rstrip(b'\n').split(b' ')
            if (not header.endswith(b'\n') or len(fields) != 2 or fields[0] != b'input'
                    or not fields[1].isdigit()):
                raise RunError('invalid input chunk header')
            size = int(fields[1])
            if size > MAX_REQUEST_BYTES:
                raise RunError('input chunk exceeds 16777216 bytes')
            if size == 0:
                return count
            remaining = size
            while remaining:
                block = reader.read(min(CHUNK_BYTES, remaining))
                if not block:
                    raise ClientGone('incomplete input chunk')
                target.write(block)
                count += len(block)
                remaining -= len(block)

    def serve(self, client, request, reader=None):
        began, token = time.monotonic(), secrets.token_hex(16)
        state = dict(client=client, proc=None, lock=threading.RLock(),
                     cancel=threading.Event(), phase='receiving')
        reserved, final = False, None
        stats = dict(trace_bytes=0, trace_lines=0)
        work = None
        try:
            if set(request) - {'op', 'stimulus', 'upload', 'trace'}:
                raise RunError('run accepts only op, stimulus, upload and trace')
            upload, trace = request.get('upload', False), request.get('trace', False)
            if type(upload) is not bool or type(trace) is not bool:
                raise RunError('upload and trace must be boolean')
            if (upload and 'stimulus' in request) or (not upload and not isinstance(request.get('stimulus'), str)):
                raise RunError('run requires either stimulus text or streamed upload')
            with self.lock:
                if self.closing:
                    raise RunError('reference is shutting down')
                self.capacity.reserve('run', token)
                self.active[token] = state
                self.runs += 1
                reserved = True
            self.diagnostics.mkdir(parents=True, exist_ok=True)
            work = tempfile.TemporaryDirectory(prefix='run-', dir=os.environ.get('TMPDIR'))
            pinfile = Path(work.name) / 'pins'
            with pinfile.open('wb') as target:
                if upload:
                    self.send(client, b'ready ' + json.dumps(dict(run=token)).encode() + b'\n')
                    if reader is None:
                        raise RunError('input stream missing')
                    stats['input_bytes'] = self._upload(reader, target, state)
                else:
                    raw = request['stimulus'].encode('ascii')
                    target.write(raw)
                    stats['input_bytes'] = len(raw)
            with pinfile.open('rb') as source:
                class LiveInput:
                    def read(self, size):
                        if state['cancel'].is_set():
                            raise ClientGone('run cancelled during input validation')
                        try:
                            if client_hung_up(client):
                                raise ClientGone('client disconnected during input validation')
                            readable, _, _ = select.select([client], [], [], 0)
                            if readable:
                                extra = client.recv(1, socket.MSG_PEEK | socket.MSG_DONTWAIT)
                                if extra:
                                    raise RunError('unexpected client data after the complete input')
                        except OSError as error:
                            raise ClientGone('client disconnected during input validation') from error
                        return source.read(size)
                fields = inspect_pin_stream(LiveInput())
            final = self.execute(client, pinfile, fields, trace, token, state, stats)
        except ModelBusyError as error:
            final = dict(ok=False, busy=True, error=public_text(error))
        except (RunError, ValueError, UnicodeError) as error:
            final = dict(ok=False, error=public_text(error)[:300])
        except ClientGone:
            final = None
        except Exception as error:
            final = dict(ok=False, error='reference batch run failed', infrastructure_failure=True)
            self.log(dict(run=token, error=type(error).__name__, detail=str(error)))
        finally:
            if work is not None:
                work.cleanup()
            if reserved:
                self._release_if_reaped(token, state)
                self.log(dict(run=token, elapsed_seconds=time.monotonic() - began,
                              outcome='client_gone' if final is None else ('ok' if final.get('ok') else 'error'),
                              **stats))
        if final is not None:
            final['elapsed_seconds'] = time.monotonic() - began
            try:
                self.send(client, b'done ' + json.dumps(final).encode() + b'\n')
            except ClientGone:
                pass

    def execute(self, client, pinfile, fields, trace, token, state, stats):
        if file_sha256(self.model) != self.model_sha256:
            raise RuntimeError('qualified replay model changed')
        trace_read, trace_write = os.pipe()
        proc = None
        try:
            argv = [str(self.model), fields['cycles'], '0', '0', '0', '0', '0',
                    '/dev/fd/%d' % trace_write, '', '0', '0', '0', '0', '0', str(pinfile)]
            with state['lock']:
                if state['cancel'].is_set():
                    raise ClientGone('run cancelled')
                proc = subprocess.Popen(argv, cwd=pinfile.parent, stdin=subprocess.DEVNULL,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        pass_fds=(trace_write,), start_new_session=True,
                                        env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C'})
                state['proc'], state['phase'] = proc, 'running'
            os.close(trace_write)
            trace_write = None
            digest, tail, newline = hashlib.sha256(), bytearray(), False
            with (self.diagnostics / (token + '.stdout.log')).open('wb') as stdout_log, \
                    (self.diagnostics / (token + '.stderr.log')).open('wb') as stderr_log, \
                    selectors.DefaultSelector() as selector:
                selector.register(trace_read, selectors.EVENT_READ, 'trace')
                selector.register(proc.stdout, selectors.EVENT_READ, 'stdout')
                selector.register(proc.stderr, selectors.EVENT_READ, 'stderr')
                selector.register(client, selectors.EVENT_READ, 'client')
                streams = 3
                while streams:
                    if state['cancel'].is_set():
                        raise ClientGone('run cancelled')
                    if client_hung_up(client):
                        raise ClientGone('client disconnected')
                    for key, _ in selector.select(0.1):
                        if key.data == 'client':
                            try:
                                data = client.recv(1, socket.MSG_DONTWAIT)
                            except BlockingIOError:
                                continue
                            if not data:
                                # The upload is already complete. Ignore a write
                                # half-close without spinning on repeated EOF;
                                # the loop still checks full HUP independently.
                                selector.unregister(client)
                                continue
                            raise RunError('unexpected client data during a run')
                        block = os.read(key.fd, CHUNK_BYTES)
                        if not block:
                            selector.unregister(key.fileobj)
                            streams -= 1
                        elif key.data == 'trace':
                            digest.update(block)
                            stats['trace_bytes'] += len(block)
                            stats['trace_lines'] += block.count(b'\n')
                            newline = block.endswith(b'\n')
                            if trace:
                                self.send(client, b'trace %d\n' % len(block))
                                self.send(client, block)
                        elif key.data == 'stdout':
                            stdout_log.write(block)
                            if len(block) >= SUMMARY_TAIL_BYTES:
                                tail[:] = block[-SUMMARY_TAIL_BYTES:]
                            else:
                                del tail[:max(0, len(tail) + len(block) - SUMMARY_TAIL_BYTES)]
                                tail.extend(block)
                        else:
                            stderr_log.write(block)
            code = proc.wait()
            if not tail.endswith(b'\n'):
                raise RuntimeError('incomplete replay summary')
            summary = summary_json(bytes(tail).rstrip(b'\n').rsplit(b'\n', 1)[-1])
            expected = {'cycles', 'time_fs', 'evals', 'trace_io_format', 'trace_enabled',
                        'trace_complete', 'trace_records', 'trace_bytes'}
            if (set(summary) != expected or code not in (0, 2) or
                    summary['trace_io_format'] != 'chip-transition-trace-completion-v1' or
                    summary['trace_enabled'] is not True or summary['trace_complete'] is not True or
                    summary['trace_records'] != stats['trace_lines'] or
                    summary['trace_bytes'] != stats['trace_bytes'] or not newline):
                raise RuntimeError('replay trace completion differs from its actual stream')
            sha = digest.hexdigest()
            return dict(ok=True, record=canonical_record(code, summary, sha), exit_code=code,
                        trace_sha256=sha, stderr='', **stats)
        finally:
            if trace_write is not None:
                os.close(trace_write)
            try:
                if proc is not None:
                    with state['lock']:
                        failures = cleanup_process(proc, group=True)
                    if failures:
                        raise CleanupError(failures)
            finally:
                os.close(trace_read)
                if proc is not None:
                    proc.stdout.close()
                    proc.stderr.close()
