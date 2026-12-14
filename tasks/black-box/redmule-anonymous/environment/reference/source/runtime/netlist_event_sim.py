"""Standalone named-settle event codec and reference EventSimulation ABI.

Requires a newly qualified streaming wrapper. The original batch-only 34b model
is deliberately not accepted as a streaming artifact. No compilation is done.
"""

import hashlib
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import threading
import subprocess
import tempfile
import time


MAX_TIME_FS = (1 << 63) - 1  # Same limit as the successful event_replay.run_case.
STREAM_FORMAT = 'chip-private-named-event-stream-v1'
TRANSPORT = 'absolute-event-rows-private-reply-fflush-v1'


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def schema(interface):
    if not isinstance(interface, dict) or set(interface) != {'inputs', 'outputs'}:
        raise ValueError('interface requires input/output maps')
    seen = set()
    for group in ('inputs', 'outputs'):
        if not isinstance(interface[group], dict) or not interface[group]:
            raise ValueError('nonempty input/output maps required')
        for name, width in interface[group].items():
            if (not isinstance(name, str) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name)
                    or name in seen or type(width) is not int or width < 1):
                raise ValueError('invalid public port schema')
            seen.add(name)
    return {group: dict(interface[group]) for group in ('inputs', 'outputs')}


class EventCodec:
    """Use explicit compiled orders, never the potentially sorted JSON maps."""
    def __init__(self, profile):
        interface = schema(profile['interface'])
        self.interface = {}
        for group, key in (('inputs', 'input_port_order'), ('outputs', 'output_port_order')):
            order = profile[key]
            if (not isinstance(order, list) or len(order) != len(set(order))
                    or set(order) != set(interface[group])):
                raise ValueError('compiled port order differs from interface')
            self.interface[group] = {name: interface[group][name] for name in order}
        self.fields = profile['output_fields']
        flattened = []
        for field in self.fields:
            if (set(field) != {'pins', 'format'} or field['format'] not in ('b', 'h')
                    or not isinstance(field['pins'], list) or not field['pins']):
                raise ValueError('invalid native output field')
            flattened.extend(field['pins'])
        if flattened != list(self.interface['outputs']):
            raise ValueError('output fields differ from compiled output order')
        self.output_qualification = profile.get('output_qualification', [])
        for rule in self.output_qualification:
            if (set(rule) != {'qualifier', 'data'} or self.interface['outputs'].get(rule['qualifier']) != 1
                    or any(pin not in self.interface['outputs'] or pin == rule['qualifier'] for pin in rule['data'])):
                raise ValueError('invalid private output qualification')
        self.payload_width = sum(self.interface['inputs'].values())
        self.hex_digits = (self.payload_width + 3) // 4
        self.max_reply_bytes = sum(self.interface['outputs'].values()) + len(self.fields) + 32

    def validate_pins(self, pins, complete=False):
        if not isinstance(pins, dict):
            raise ValueError('pins must be an object')
        values = {}
        for name, value in pins.items():
            if name not in self.interface['inputs']:
                raise ValueError('only public inputs may be driven')
            width = self.interface['inputs'][name]
            if type(value) is int and 0 <= value < 1 << width:
                values[name] = format(value, f'0{width}b')
            elif isinstance(value, str) and len(value) == width and not set(value) - set('01'):
                values[name] = value
            else:
                raise ValueError('binary inputs must fit declared widths')
        if complete and set(values) != set(self.interface['inputs']):
            raise ValueError('every initial public input must be explicit')
        return values

    def record(self, kind, timestamp, pins=None):
        if type(timestamp) is not int or not 0 <= timestamp <= MAX_TIME_FS:
            raise ValueError('time must fit the native nonnegative integer fs profile')
        word = 0
        if kind == 'D':
            values = self.validate_pins(pins, complete=True)
            for pin, width in self.interface['inputs'].items():
                word = (word << width) | int(values[pin], 2)
        elif kind != 'R' or pins is not None:
            raise ValueError('only complete D or value-free R records supported')
        return f"{0 if kind == 'D' else 1} {timestamp} {word:0{self.hex_digits}x}\n".encode()

    def original_events(self, events):
        """Byte-identical encoding to event_replay.run_case, including first D0."""
        events = list(events)
        if not events or events[0][0] != 'D':
            raise ValueError('complete original trace starts with an explicit D')
        encoded, last, samples = [], 0, 0
        for index, (kind, timestamp, values) in enumerate(events):
            if type(timestamp) is not int or not last <= timestamp <= MAX_TIME_FS:
                raise ValueError('original event timestamps must not decrease')
            last = timestamp
            if kind == 'D':
                if len(values) != len(self.interface['inputs']):
                    raise ValueError('complete original input D required')
                pins = dict(zip(self.interface['inputs'], values))
                if index == 0:
                    encoded.append(self.record('D', 0, pins))
                encoded.append(self.record('D', timestamp, pins))
            elif kind == 'R' and values is None:
                samples += 1
                encoded.append(self.record('R', timestamp))
            else:
                raise ValueError('private gold must not enter event payloads')
        if not samples:
            raise ValueError('complete trace must contain an R sample')
        return b''.join(encoded)

    def decode(self, line, expected_time):
        try:
            fields = line.decode('ascii').split()
        except (AttributeError, UnicodeDecodeError) as error:
            raise RuntimeError('invalid reference response encoding') from error
        if (len(fields) != 2 + len(self.fields) or fields[0] != 'R'
                or not re.fullmatch(r'[0-9]+', fields[1])
                or int(fields[1]) != expected_time):
            raise RuntimeError('invalid reference response time or fields')
        outputs = {}
        for field, raw in zip(self.fields, fields[2:]):
            width = sum(self.interface['outputs'][pin] for pin in field['pins'])
            raw = raw.lower()
            if field['format'] == 'b':
                if len(raw) != width or set(raw) - set('01xz'):
                    raise RuntimeError('invalid reference output width or bits')
                bits = raw
            else:
                if len(raw) != (width + 3) // 4 or set(raw) - set('0123456789abcdefxz'):
                    raise RuntimeError('invalid reference hex output')
                bits = ''.join(char * 4 if char in 'xz' else f'{int(char, 16):04b}' for char in raw)[-width:]
            for pin in field['pins']:
                count = self.interface['outputs'][pin]
                word, bits = bits[:count], bits[count:]
                outputs[pin] = word if set(word) & set('xz') else int(word, 2)
        for rule in self.output_qualification:
            if outputs[rule['qualifier']] == 0:
                for pin in rule['data']:
                    outputs[pin] = 'x' * self.interface['outputs'][pin]
        return {'outputs': outputs, 'time_fs': expected_time, 'time_ps': expected_time // 1000}


class ProcessTransport:
    """One owned native process with stdin events and a separate reply pipe."""
    def __init__(self, argv_factory, *, timeout=None, max_reply_bytes=1 << 20,
                 diagnostic_directory=None, uid=None, cancel_event=None):
        self.timeout, self.max_reply_bytes = None, max_reply_bytes
        self.cancel_event = cancel_event if cancel_event is not None else threading.Event()
        self.close_lock = threading.RLock()
        self.proc = self.reply = self.log = self.directory = None
        self.buffer = b''
        self.diagnostic_directory = Path(diagnostic_directory) if diagnostic_directory else None
        reader = writer = None
        try:
            self.directory = tempfile.TemporaryDirectory(prefix='probe-model-')
            Path(self.directory.name).chmod(0o755)
            self.log = (Path(self.directory.name) / 'model.log').open('w+b')
            reader, writer = os.pipe()
            credentials = {} if uid is None else dict(user=uid, group=uid, extra_groups=[])
            self.check_cancelled()
            self.proc = subprocess.Popen(argv_factory(writer), stdin=subprocess.PIPE,
                stdout=self.log, stderr=self.log, pass_fds=(writer,), bufsize=0,
                cwd=self.directory.name, **credentials)
            self.check_cancelled()
            self.reply = os.fdopen(reader, 'rb', buffering=0)
            reader = None
            os.set_blocking(self.proc.stdin.fileno(), False)
        except BaseException:
            self.close()
            raise
        finally:
            if writer is not None:
                os.close(writer)
            if reader is not None:
                os.close(reader)

    def send(self, payload):
        """Stream native D records without inserting any unrequested R record."""
        if self.proc is None or self.proc.poll() is not None:
            raise RuntimeError('reference process is closed')
        try:
            pending = memoryview(payload)
            with selectors.DefaultSelector() as selector:
                selector.register(self.proc.stdin, selectors.EVENT_WRITE)
                while pending:
                    self.check_cancelled()
                    try:
                        written = os.write(self.proc.stdin.fileno(), pending)
                    except BlockingIOError:
                        selector.select(0.2)  # cancellation polling; no elapsed-time limit
                        continue
                    if not written:
                        raise RuntimeError('reference input ended')
                    pending = pending[written:]
        except BaseException:
            self.close()
            raise

    def exchange(self, payload):
        try:
            self.send(payload)
            with selectors.DefaultSelector() as selector:
                selector.register(self.reply, selectors.EVENT_READ)
                while b'\n' not in self.buffer:
                    self.check_cancelled()
                    if not selector.select(0.2):  # cancellation polling, never expiry
                        continue
                    chunk = os.read(self.reply.fileno(), 65536)
                    if not chunk:
                        raise RuntimeError('reference response ended')
                    self.buffer += chunk
                    if len(self.buffer) > self.max_reply_bytes:
                        raise RuntimeError('reference response exceeds its interface bound')
            row, self.buffer = self.buffer.split(b'\n', 1)
            return row
        except BaseException:
            self.close()
            raise

    def check_cancelled(self):
        if self.cancel_event.is_set():
            raise RuntimeError('reference operation cancelled')

    def cancel(self):
        self.cancel_event.set()
        process = getattr(self, 'proc', None)
        if process is not None and process.poll() is None:
            try:
                process.kill()
            except ProcessLookupError:
                pass

    def close(self):
        # Only explicit teardown has a deadline. A failed reap leaves this owner retryable.
        lock = getattr(self, 'close_lock', threading.RLock())
        with lock:
            self.cancel()
            if self.proc is not None:
                self.proc.wait(timeout=10)
                if self.proc.stdin is not None:
                    self.proc.stdin.close()
            if self.reply is not None:
                self.reply.close()
                self.reply = None
            if self.log is not None:
                self.log.flush()
                if self.diagnostic_directory is not None:
                    self.diagnostic_directory.mkdir(parents=True, exist_ok=True)
                    name = 'model-' + str(self.proc.pid if self.proc else 'startup') + '.log'
                    destination = self.diagnostic_directory / name
                    try:
                        os.replace(self.log.name, destination)
                    except OSError:
                        with destination.open('wb') as sink:
                            self.log.seek(0)
                            shutil.copyfileobj(self.log, sink, 65536)
                self.log.close()
                self.log = None
            if self.directory is not None:
                self.directory.cleanup()
                self.directory = None


def load_profile(path):
    path = Path(path).resolve()
    profile = json.loads(path.read_text())
    if profile.get('format') != STREAM_FORMAT or profile.get('transport') != TRANSPORT:
        raise ValueError('a qualified streaming event wrapper is required')
    dependencies = profile.get('runtime_dependencies')
    if not isinstance(dependencies, list) or not dependencies:
        raise ValueError('native runtime dependency pins are required')
    def resolve(item):
        target = Path(item['path'])
        if not target.is_absolute():
            target = path.parent / target
        target = target.resolve(strict=True)
        if sha(target) != item['sha256']:
            raise ValueError('private reference artifact changed')
        return {**item, 'path': str(target)}
    for key in ('model', 'plugin', 'vvp'):
        profile[key] = resolve(profile[key])
    profile['runtime_dependencies'] = [resolve(item) for item in dependencies]
    return profile


def qualified_model(directory):
    profile_path = Path(directory).resolve() / 'model-profile.json'
    profile = load_profile(profile_path)
    return profile_path, EventCodec(profile).interface


class EventSimulation:
    """Drop-in public-pin ABI; existing service dispatch handles event arrays."""
    MAX_TIME_FS = MAX_TIME_FS

    def __init__(self, executable, interface, initial_pins, *, diagnostic_directory=None,
                 uid=None, timeout=None, transport_factory=None, defer_initial_sample=False, cancel_event=None):
        self.transport = None
        profile = load_profile(executable)
        self.codec = EventCodec(profile)
        self.interface = self.codec.interface
        if schema(interface) != schema(self.interface):
            raise ValueError('service and compiled model interfaces differ')
        self.inputs = self.validate_pins(initial_pins)
        self.codec.validate_pins(self.inputs, complete=True)
        self.time_fs = self.time_ps = self.cycles = 0
        self.started = False
        self.batch_mode = defer_initial_sample
        self.batch_last_was_drive = False
        def argv(reply_fd):
            plugin = Path(profile['plugin']['path'])
            return [profile['vvp']['path'], '-n', '-M', str(plugin.parent), '-m', plugin.stem,
                    profile['model']['path'], '+INPUT=/dev/stdin', '+OUTPUT=/proc/self/fd/' + str(reply_fd)]
        factory = ProcessTransport if transport_factory is None else transport_factory
        if not isinstance(factory, type):
            raise TypeError('transport factory must be a class so partial construction remains owned')
        try:
            # Keep the owner even when its initializer spawns and then raises.
            # Assignment from factory(...) would lose that partially built object.
            self.transport = factory.__new__(factory)
            self.transport.proc = None
            factory.__init__(self.transport, argv, timeout=timeout,
                             max_reply_bytes=self.codec.max_reply_bytes,
                             diagnostic_directory=diagnostic_directory, uid=uid, cancel_event=cancel_event)
            if self.batch_mode:
                self.transport.send(self.codec.record('D', 0, self.inputs))
                self.batch_last_was_drive = True
            else:
                self._sample(self.codec.record('D', 0, self.inputs) + self.codec.record('R', 0), 0)
            self.started = True
        except BaseException:
            self.close()
            raise

    def validate_pins(self, pins):
        return self.codec.validate_pins(pins)

    def batch_drive(self, timestamp, pins):
        if not self.batch_mode or type(timestamp) is not int or not self.time_fs <= timestamp <= MAX_TIME_FS:
            raise ValueError('monotonic batch event required')
        values = self.codec.validate_pins(pins, complete=True)
        self.transport.send(self.codec.record('D', timestamp, values))
        self.inputs, self.time_fs, self.time_ps = values, timestamp, timestamp // 1000
        self.batch_last_was_drive = True

    def batch_read(self, timestamp):
        if not self.batch_mode or type(timestamp) is not int or not self.time_fs <= timestamp <= MAX_TIME_FS:
            raise ValueError('monotonic batch event required')
        result = self._sample(self.codec.record('R', timestamp), timestamp)
        self.batch_last_was_drive = False
        return result

    def finish_batch(self):
        # A final private read acknowledges any trailing D rows before teardown.
        # It creates no input event/time step and is never a public sample.
        if self.batch_mode and self.batch_last_was_drive:
            self.batch_read(self.time_fs)

    def _sample(self, payload, timestamp):
        try:
            row = self.transport.exchange(payload)
            self.snapshot = self.codec.decode(row, timestamp)
            self.time_fs, self.time_ps = timestamp, timestamp // 1000
            return self.snapshot
        except BaseException:
            self.close()
            raise

    def drive(self, pins):
        values = {**self.inputs, **self.validate_pins(pins)}
        result = self._sample(self.codec.record('D', self.time_fs, values)
                              + self.codec.record('R', self.time_fs), self.time_fs)
        self.inputs = values
        return result

    def advance_fs(self, fs):
        if type(fs) is not int or not 0 <= fs <= MAX_TIME_FS - self.time_fs:
            raise ValueError('delay must fit the native nonnegative integer fs profile')
        target = self.time_fs + fs
        return self._sample(self.codec.record('R', target), target)

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise ValueError('delay must be nonnegative integer ps')
        return self.advance_fs(ps * 1000)

    def read(self):
        return self._sample(self.codec.record('R', self.time_fs), self.time_fs)

    def close(self):
        if self.transport is not None:
            self.transport.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
