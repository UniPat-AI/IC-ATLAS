"""Standalone, pinned fixed-cell model transport. No HDL compiler at query time."""
import json
import os
from pathlib import Path
import selectors
import signal
import subprocess
import tempfile
import threading

from netlist_ref_adapter import EventSession, PortCodec, ReferenceProcessError, event_argv, pinned
from native_pin_protocol import dispatch_native
from output_qualification import Qualifier

HERE = Path(__file__).resolve().parent
PROFILE = json.loads((HERE / 'model-profile.json').read_text())
NATIVE_CODEC = PortCodec(PROFILE)
PORT_MAP = json.loads((HERE / 'port-map.json').read_text())
OLD_TO_NEW, NEW_TO_OLD = PORT_MAP['old_to_new'], PORT_MAP['new_to_old']
if (set(OLD_TO_NEW) != set(NATIVE_CODEC.inputs) | set(NATIVE_CODEC.outputs)
        or {v: k for k, v in OLD_TO_NEW.items()} != NEW_TO_OLD):
    raise ReferenceProcessError('invalid private boundary bijection')
public_profile = dict(PROFILE)
public_profile['interface'] = {group: {OLD_TO_NEW[name]: width for name, width in PROFILE['interface'][group].items()}
                               for group in ('inputs', 'outputs')}
for key in ('input_port_order', 'output_port_order', 'input_format_order'):
    public_profile[key] = [OLD_TO_NEW[name] for name in PROFILE[key]]
public_profile['input_formats'] = {OLD_TO_NEW[name]: kind for name, kind in PROFILE['input_formats'].items()}
public_profile['clock_port'] = OLD_TO_NEW[PROFILE['clock_port']]
CODEC = PortCodec(public_profile)
INTERFACE = json.loads((HERE / 'interface.json').read_text())
if list(INTERFACE['inputs']) != list(CODEC.inputs) or list(INTERFACE['outputs']) != list(CODEC.outputs):
    raise ReferenceProcessError('ordered public interface differs from the compiled port profile')
if INTERFACE != public_profile['interface']:
    raise ReferenceProcessError('public interface widths differ from the compiled profile')
INPUTS, OUTPUTS = list(CODEC.row_order), list(CODEC.outputs)
BATCH_FIELDS = list(CODEC.batch_fields)
QUALIFIER = Qualifier(HERE / "output-qualification.json")


def validate_installation():
    manifest = json.loads((HERE / 'installation.json').read_text())
    if manifest['backend'] != 'verified-fixed-cell-netlist-v1':
        raise ReferenceProcessError('reference installation contract changed')
    for artifact in manifest['artifacts']:
        pinned(artifact)
    for name in ('model', 'plugin', 'vvp', 'event_model', 'event_plugin'):
        pinned(PROFILE[name])


def reap(proc):
    """Reap only this retained child's process group; vvp is a trusted leaf."""
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait(timeout=5)
    else:
        proc.wait(timeout=5)


class OwnedPipe:
    def __init__(self, argv, cancel_event=None):
        self.proc, self.closed, self.buffer = None, False, b''
        self.cancel_event = cancel_event or threading.Event()
        self.close_lock = threading.Lock()
        self.stderr = tempfile.TemporaryFile()
        try:
            self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                         stderr=self.stderr, start_new_session=True,
                                         cwd=HERE, bufsize=0)
        except BaseException:
            self.close()
            raise

    def receive(self):
        request_cancelled = self.cancel_event
        with selectors.DefaultSelector() as selector:
            selector.register(self.proc.stdout, selectors.EVENT_READ)
            while b'\n' not in self.buffer:
                if self.closed or request_cancelled.is_set():
                    raise ReferenceProcessError('reference event operation cancelled')
                if not selector.select(.1):
                    continue  # Poll cancellation; there is no operation deadline.
                chunk = os.read(self.proc.stdout.fileno(), 65536)
                if not chunk:
                    raise ReferenceProcessError('reference event process closed unexpectedly')
                self.buffer += chunk
                if len(self.buffer) > 4 * sum(CODEC.outputs.values()) + 4096:
                    raise ReferenceProcessError('reference event response exceeded its bound')
        line, self.buffer = self.buffer.split(b'\n', 1)
        if self.buffer or not line.startswith(b'CPROBE '):
            raise ReferenceProcessError('unexpected reference event output')
        return line.decode('ascii')

    def exchange(self, command):
        if self.closed:
            raise ReferenceProcessError('reference event process is closed')
        try:
            self.proc.stdin.write(command.encode('ascii') + b'\n')
            self.proc.stdin.flush()
            return self.receive()
        except BaseException:
            self.close()
            raise

    def close(self):
        self.cancel_event.set()
        with self.close_lock:
            if self.closed:
                return
            self.closed = True
            try:
                if self.proc is not None:
                    reap(self.proc)
            finally:
                if self.proc is not None:
                    for stream in (self.proc.stdin, self.proc.stdout):
                        if stream is not None:
                            stream.close()
                self.stderr.close()


class PublicSession:
    """A name-only view of one native event process; all values/events pass unchanged."""
    MAX_TIME_FS = EventSession.MAX_TIME_FS

    def __init__(self, native):
        self.native = native
        self.transport = native.transport
        self.operation_lock = threading.Lock()
        self.snapshot = self._public(native.snapshot)

    @property
    def time_fs(self):
        return self.native.time_fs

    @property
    def closed(self):
        return self.native.closed

    def _public(self, snapshot):
        result = dict(snapshot)
        result['outputs'] = QUALIFIER.outputs_view({OLD_TO_NEW[name]: value for name, value in snapshot['outputs'].items()})
        self.snapshot = result
        return result

    def validate_pins(self, pins):
        return CODEC.pins(pins)

    def drive(self, pins):
        CODEC.pins(pins)
        return self._public(self.native.drive({NEW_TO_OLD[name]: value for name, value in pins.items()}))

    def advance_fs(self, fs):
        return self._public(self.native.advance_fs(fs))

    def read(self):
        return self._public(self.native.read())

    def close(self):
        return self.native.close()


def EventSimulation(_unused_sources=None, initial_pins=None, cancel_event=None):
    CODEC.pins(initial_pins, complete=True)
    native_initial = {NEW_TO_OLD[name]: value for name, value in initial_pins.items()}
    transport = OwnedPipe(event_argv(PROFILE, NATIVE_CODEC, native_initial), cancel_event)
    try:
        initial = transport.receive()
        return PublicSession(EventSession(NATIVE_CODEC, transport, native_initial, initial))
    except BaseException:
        transport.close()
        raise
