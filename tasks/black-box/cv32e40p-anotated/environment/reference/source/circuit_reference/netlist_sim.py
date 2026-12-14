"""Private pin/time adapter for one previously qualified compiled cell model.

Each session keeps one cached native-model process and its public pin/time state.
Drives and explicit advances stream records into that same process;
read() returns the last settled snapshot without a model call or time change.
The runtime has no grader, case selector, expected output, or RTL fallback.
"""
import contextlib
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import select
import shutil
import subprocess
import tempfile
import threading

FORMAT = "chip-netlist-reference-runtime-v1"
MAX_TIME_FS = (1 << 64) - 1
DEFAULT_EXECUTION_SLOTS = threading.BoundedSemaphore(1)


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def schema(interface):
    if type(interface) is not dict or set(interface) != {"inputs", "outputs"}:
        raise ValueError("interface requires input/output maps")
    result, seen = {}, set()
    for group in ("inputs", "outputs"):
        pins = interface[group]
        if type(pins) is not dict or not pins:
            raise ValueError("nonempty ordered pin maps required")
        for name, width in pins.items():
            if (type(name) is not str or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name)
                    or name in seen or type(width) is not int or width < 1):
                raise ValueError("invalid public pin schema")
            seen.add(name)
        result[group] = dict(pins)
    return result


def load_profile(path):
    path = Path(path).resolve(strict=True)
    profile = json.loads(path.read_text())
    if profile.get("format") != FORMAT:
        raise ValueError("unsupported private model profile")
    interface = schema(profile["interface"])
    for group in ("inputs", "outputs"):
        order = profile[group[:-1] + "_port_order"]
        if len(order) != len(set(order)) or set(order) != set(interface[group]):
            raise ValueError("compiled pin order differs")
        interface[group] = {pin: interface[group][pin] for pin in order}
    validate_qualification(profile.get('output_qualification', []), interface)
    for name in ("model", "vvp", "plugin", "session_io"):
        item = dict(profile[name])
        target = Path(item["path"])
        if not target.is_absolute():
            target = path.parent / target
        if target.is_symlink() or not target.is_file() or sha(target) != item["sha256"]:
            raise ValueError("private model runtime artifact changed")
        if name != "vvp" and not target.resolve().is_relative_to(path.parent):
            raise ValueError("model/plugin must remain inside the private reference runtime")
        item["path"] = str(target.resolve())
        profile[name] = item
    if not os.access(profile["vvp"]["path"], os.X_OK):
        raise ValueError("model runtime is not executable")
    profile["interface"] = interface
    profile["profile_path"] = str(path)
    profile["profile_sha256"] = sha(path)
    return profile


def validate_qualification(groups, interface):
    if type(groups) is not list:
        raise ValueError('invalid private output projection')
    seen = set()
    for group in groups:
        if type(group) is not dict:
            raise ValueError('invalid private output projection')
        if set(group) == {'qualifier', 'data'}:
            qualifiers = [group['qualifier']]
        elif set(group) == {'all_qualifiers', 'data'}:
            qualifiers = group['all_qualifiers']
            if type(qualifiers) is not list or len(qualifiers) != 2:
                raise ValueError('invalid private output conjunction')
        else:
            raise ValueError('invalid private output projection')
        if (any(type(pin) is not str for pin in qualifiers)
                or len(set(qualifiers)) != len(qualifiers)
                or any(interface['outputs'].get(pin) != 1 for pin in qualifiers)
                or type(group['data']) is not list or not group['data']
                or any(type(pin) is not str or pin not in interface['outputs']
                       or pin in qualifiers or pin in seen for pin in group['data'])
                or len(set(group['data'])) != len(group['data'])):
            raise ValueError('invalid private output projection')
        seen.update(group['data'])


def parse_stimulus(lines, interface):
    """Parse public ASCII D/R exactly; input words are MSB first in pin order."""
    interface = schema(interface)
    last = count = 0
    for number, raw in enumerate(lines, 1):
        count += 1
        try:
            if type(raw) is not bytes or not raw.endswith(b"\n"):
                raise ValueError("every ASCII event needs a final newline")
            text = raw.decode("ascii")
            if text[:-1] != " ".join(text.split()) or not text.strip():
                raise ValueError("single spaces and no padding required")
            op, stamp, *words = text.split()
            if op not in ("D", "R") or not re.fullmatch(r"0|[1-9][0-9]*", stamp):
                raise ValueError("invalid operation or canonical decimal time")
            tick = int(stamp)
            if not last <= tick <= MAX_TIME_FS or (number == 1 and (op != "D" or tick != 0)):
                raise ValueError("first event must be D at zero; times must not decrease or overflow")
            if op == "D":
                if len(words) != len(interface["inputs"]):
                    raise ValueError("D must supply every input")
                values = []
                for word, width in zip(words, interface["inputs"].values()):
                    if len(word) != width or set(word) - set("01"):
                        raise ValueError("D requires full-width binary words")
                    values.append(int(word, 2))
                values = tuple(values)
            elif words:
                raise ValueError("R takes only a time")
            else:
                values = None
        except (ValueError, UnicodeError) as error:
            raise ValueError("stimulus line %d: %s" % (number, error)) from None
        last = tick
        yield op, tick, values
    if not count:
        raise ValueError("empty stimulus")


def packed_events(events, interface):
    """Use the qualified cached driver's original 0/1 + absolute-fs + hex ABI.

    Packing concatenates inputs in ordered interface order, first pin in the
    most significant bits. Install the first D at zero once, then retain every
    original event, including its original first D and same-time operations.
    """
    interface = schema(interface)
    digits = (sum(interface["inputs"].values()) + 3) // 4
    result, samples = [], []
    last = 0
    for index, (op, tick, values) in enumerate(events):
        if type(tick) is not int or not last <= tick <= MAX_TIME_FS:
            raise ValueError("invalid model event time")
        if index == 0 and (op != "D" or tick != 0):
            raise ValueError("complete model input starts with D at zero")
        word = 0
        if op == "D":
            if len(values) != len(interface["inputs"]):
                raise ValueError("incomplete model drive")
            for value, width in zip(values, interface["inputs"].values()):
                if type(value) is not int or not 0 <= value < (1 << width):
                    raise ValueError("invalid binary model input")
                word = (word << width) | value
            if index == 0:
                result.append("0 0 %0*x\n" % (digits, word))
        elif op == "R" and values is None:
            samples.append(tick)
        else:
            raise ValueError("only complete D and observation R events are accepted")
        result.append("%d %d %0*x\n" % (0 if op == "D" else 1, tick, digits, word))
        last = tick
    if not result:
        raise ValueError("empty model input")
    return "".join(result).encode("ascii"), samples


def output_samples(raw, times, interface, qualification=()):
    lines = raw.splitlines(keepends=True)
    if len(lines) != len(times):
        raise RuntimeError("private model omitted or added an observation")
    result = []
    for line, tick in zip(lines, times):
        if not line.endswith(b"\n"):
            raise RuntimeError("private model returned an incomplete observation")
        try:
            text = line.decode("ascii")
        except UnicodeError:
            raise RuntimeError("private model returned non-ASCII output") from None
        fields = text.split()
        if (len(fields) != 2 + len(interface["outputs"]) or fields[:2] != ["R", str(tick)]
                or text[:-1] != " ".join(fields)):
            raise RuntimeError("private model observation time/order changed")
        outputs = {}
        words = dict(zip(interface["outputs"], fields[2:]))
        for pin, width in interface["outputs"].items():
            word = words[pin]
            if len(word) != width or set(word) - set("01xz"):
                raise RuntimeError("private model returned invalid four-state output")
            outputs[pin] = int(word, 2) if not set(word) - set("01") else word
        for group in qualification:
            qualifiers = group.get('all_qualifiers', [group.get('qualifier')])
            if any(words[pin] == '0' for pin in qualifiers):
                for pin in group['data']:
                    outputs[pin] = 'x' * interface['outputs'][pin]
        result.append({"outputs": outputs, "time_fs": tick, "time_ps": tick // 1000})
    return result


def stop_child(process):
    """Reap only our exact child; it inherits the batch worker's process group.

    The fixed vvp launcher execs its loader/runtime and creates no descendants.
    A batch disconnect kills worker + model together via the service's owned
    group. Stateful execution must never signal the service's process group.
    """
    if process.poll() is None:
        try:
            process.terminate()
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                process.kill()
            except ProcessLookupError:
                pass
            process.wait(timeout=3)


def write_packed_events(events, interface, target, times):
    """Stream the unchanged cached driver's 0/1, absolute-fs, packed-hex ABI."""
    digits = (sum(interface['inputs'].values()) + 3) // 4
    last = 0
    drives = samples = count = 0
    for index, (op, tick, values) in enumerate(events):
        if type(tick) is not int or not last <= tick <= MAX_TIME_FS:
            raise ValueError('invalid model event time')
        if index == 0 and (op != 'D' or tick != 0):
            raise ValueError('complete model input starts with D at zero')
        word = 0
        if op == 'D':
            if len(values) != len(interface['inputs']):
                raise ValueError('incomplete model drive')
            for value, width in zip(values, interface['inputs'].values()):
                if type(value) is not int or not 0 <= value < 1 << width:
                    raise ValueError('invalid binary model input')
                word = (word << width) | value
            if index == 0:
                target.write('0 0 %0*x\n' % (digits, word))
            drives += 1
        elif op == 'R' and values is None:
            times.write(str(tick) + '\n')
            samples += 1
        else:
            raise ValueError('only complete D and observation R events are accepted')
        target.write('%d %d %0*x\n' % (0 if op == 'D' else 1, tick, digits, word))
        count += 1
        last = tick
    if not count:
        raise ValueError('empty model input')
    return drives, samples, last


def projected_file(source, times, target, profile):
    """One output row in memory; no complete raw/decoded output collection."""
    for raw, time in itertools.zip_longest(source, times):
        if raw is None or time is None:
            raise RuntimeError('private model omitted or added an observation')
        tick = int(time)
        row = output_samples(raw, [tick], profile['interface'], profile.get('output_qualification', []))[0]
        words = [format(row['outputs'][pin], '0%db' % width)
                 if type(row['outputs'][pin]) is int else row['outputs'][pin]
                 for pin, width in profile['interface']['outputs'].items()]
        target.write(('R %d %s\n' % (tick, ' '.join(words))).encode('ascii'))


@contextlib.contextmanager
def execute_files(profile, events, *, uid=None, diagnostic_directory=None, owner=None):
    """Disk-spooled native replay, without an operation or cumulative limit.

    Normal execution has no wait deadline. Only explicit cancellation/failure
    cleanup uses stop_child's TERM/KILL reap budget. Full diagnostics stay on
    disk and are copied in fixed chunks; their total size never kills a run.
    """
    plugin = Path(profile['plugin']['path'])
    with tempfile.TemporaryDirectory(prefix='private-pin-replay-') as scratch:
        root = Path(scratch)
        if uid is not None:
            os.chown(root, uid, uid)
        source, output, times, projected = (root / n for n in ('events.txt', 'observed.txt', 'times', 'projected'))
        with source.open('w') as packed, times.open('w') as stamps:
            drives, samples, final_time = write_packed_events(events, profile['interface'], packed, stamps)
        source.chmod(0o444)
        argv = [profile['vvp']['path'], '-n', '-M', str(plugin.parent), '-m', plugin.stem,
                profile['model']['path'], '+INPUT=' + str(source), '+OUTPUT=' + str(output)]
        credentials = {} if uid is None else dict(user=uid, group=uid, extra_groups=[])
        process = None
        with (root / 'stdout').open('wb') as stdout, (root / 'stderr').open('wb') as stderr:
            try:
                if owner is not None and owner.cancelled.is_set():
                    raise RuntimeError('reference operation cancelled')
                process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                           cwd=root, start_new_session=False, **credentials)
                if owner is not None:
                    with owner.process_lock:
                        owner.proc = process
                        if owner.cancelled.is_set():
                            process.terminate()
                code = process.wait()
                if owner is not None and owner.cancelled.is_set():
                    raise RuntimeError('reference operation cancelled')
            finally:
                if process is not None:
                    stop_child(process)
                    if owner is not None:
                        with owner.process_lock:
                            if process.poll() is not None:
                                owner.proc = None
                if diagnostic_directory is not None:
                    destination = Path(diagnostic_directory)
                    destination.mkdir(parents=True, exist_ok=True)
                    stem = 'replay-' + (str(process.pid) if process is not None else 'startup')
                    for name in ('stdout', 'stderr'):
                        with (root / name).open('rb') as src, (destination / (stem + '.' + name)).open('wb') as dst:
                            shutil.copyfileobj(src, dst, 65536)
        if code != 0 or not output.is_file():
            raise RuntimeError('private model replay failed')
        # The unchanged cached driver's diagnostic counters are 32-bit ints.
        # They may wrap without limiting its EOF-driven replay. Full output
        # row count/time checking below remains unbounded and exact.
        def complete(line):
            fields = line.split()
            return (len(fields) == 4 and fields[0] == 'COMPLETE'
                    and (int(fields[1]) & 0xffffffff) == ((drives + 1) & 0xffffffff)
                    and (int(fields[2]) & 0xffffffff) == (samples & 0xffffffff)
                    and int(fields[3]) == final_time)
        with (root / 'stdout').open() as stream:
            if sum(complete(line) for line in stream) != 1:
                raise RuntimeError('private model did not complete the original event sequence')
        with output.open('rb') as raw, times.open() as stamps, projected.open('wb') as dest:
            projected_file(raw, stamps, dest, profile)
        yield projected


def execute(profile, events, *, timeout=None, uid=None, diagnostic_directory=None):
    """Compatibility collecting API. File/worker/session paths use execute_files.

    timeout is accepted for old callers but no longer limits normal execution.
    This convenience result necessarily uses memory proportional to its output.
    """
    with execute_files(profile, events, uid=uid, diagnostic_directory=diagnostic_directory) as path:
        raw = path.read_bytes()
    times = [int(line.split()[1]) for line in raw.splitlines()]
    return raw, output_samples(raw, times, profile['interface'])


class EventSimulation:
    """One native process and absolute model time until explicit close."""
    MAX_TIME_FS = MAX_TIME_FS

    def __init__(self, executable, interface, initial_pins, *, diagnostic_directory=None, uid=None,
                 execution_slots=None, on_construct=None):
        self.profile = load_profile(executable)
        self.interface = schema(interface)
        if any(list(self.interface[g].items()) != list(self.profile['interface'][g].items())
               for g in ('inputs', 'outputs')):
            raise ValueError('session interface differs from the cached model')
        self.inputs = self.validate_pins(initial_pins)
        if set(self.inputs) != set(self.interface['inputs']):
            raise ValueError('provide every public input at time zero')
        self.execution_slots = DEFAULT_EXECUTION_SLOTS if execution_slots is None else execution_slots
        self.proc = None
        self.process_lock = threading.Lock()
        self.cancelled = threading.Event()
        self._lock = threading.RLock()
        self.closed = False
        self.time_fs = self.time_ps = self.cycles = 0
        self.input_fd = self.output_fd = None
        self.stdout = self.stderr = self.input_log = self.output_log = None
        self.history = tempfile.TemporaryDirectory(prefix='reference-session-pipe-')
        root = Path(self.history.name)
        self.input_path, self.output_path = root/'input', root/'output'
        self.input_log_path, self.output_log_path = root/'native-input.log', root/'native-output.log'
        try:
            with self._lock:
                os.mkfifo(self.input_path, 0o600)
                os.mkfifo(self.output_path, 0o600)
                if uid is not None:
                    for path in (root, self.input_path, self.output_path):
                        os.chown(path, uid, uid)
                self.input_fd = os.open(self.input_path, os.O_RDWR)
                self.output_fd = os.open(self.output_path, os.O_RDONLY | os.O_NONBLOCK)
                self.stdout, self.stderr = (root/'stdout').open('wb'), (root/'stderr').open('wb')
                self.input_log = self.input_log_path.open('wb')
                self.output_log = self.output_log_path.open('wb')
                if on_construct is not None:
                    on_construct(self)
                if self.cancelled.is_set():
                    raise RuntimeError('reference operation cancelled')
                plugin = Path(self.profile['plugin']['path'])
                argv = [self.profile['vvp']['path'], '-n', '-M', str(plugin.parent), '-m', plugin.stem,
                        self.profile['model']['path'], '+INPUT='+str(self.input_path), '+OUTPUT='+str(self.output_path)]
                env = dict(os.environ, LD_PRELOAD=self.profile['session_io']['path'],
                           CHIP_NATIVE_SESSION_INPUT=str(self.input_path),
                           CHIP_NATIVE_SESSION_OUTPUT=str(self.output_path))
                credentials = {} if uid is None else dict(user=uid, group=uid, extra_groups=[])
                with self.process_lock:
                    self.proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=self.stdout, stderr=self.stderr,
                                                 cwd=root, start_new_session=False, env=env, **credentials)
                    if self.cancelled.is_set():
                        stop_child(self.proc)
                # Exactly the existing first-pin installation followed by the
                # original initial D and the session's settled R. No new
                # clock/reset/settle records are introduced by FIFO transport.
                first = self._record('D', 0, self.inputs)
                self.snapshot = self._request(first + first + self._record('R', 0), 0)
        except BaseException as error:
            try:
                self.close()
            except BaseException:
                setattr(error, '_chip_partial_model', self)
            raise

    def validate_pins(self, pins):
        if type(pins) is not dict:
            raise ValueError('pins must be an object')
        result = {}
        for pin, value in pins.items():
            if pin not in self.interface['inputs']:
                raise ValueError('only public inputs may be driven')
            width = self.interface['inputs'][pin]
            if type(value) is int and 0 <= value < (1 << width):
                result[pin] = format(value, '0%db' % width)
            elif type(value) is str and len(value) == width and not set(value) - set('01'):
                result[pin] = value
            else:
                raise ValueError('input must be a width-fitting integer or full binary word')
        return result

    def _record(self, op, tick, pins=None):
        word = 0
        if op == 'D':
            for pin, width in self.interface['inputs'].items():
                word = (word << width) | int(pins[pin], 2)
        digits = (sum(self.interface['inputs'].values()) + 3)//4
        return ('%d %d %0*x\n' % (0 if op == 'D' else 1, tick, digits, word)).encode('ascii')

    def _active(self):
        if self.closed:
            raise ValueError('reference session is closed')
        if self.cancelled.is_set():
            raise RuntimeError('reference operation cancelled')

    def _request(self, payload, tick):
        self._active()
        if not self.execution_slots.acquire(blocking=False):
            raise ValueError('reference execution capacity is busy; retry the operation')
        try:
            self.input_log.write(payload)
            self.input_log.flush()
            remaining = memoryview(payload)
            while remaining:
                remaining = remaining[os.write(self.input_fd, remaining):]
            row = bytearray()
            while b'\n' not in row:
                self._active()
                if self.proc.poll() is not None:
                    raise RuntimeError('reference session model exited')
                ready, _, _ = select.select([self.output_fd], [], [], .1)
                if ready:
                    chunk = os.read(self.output_fd, 65536)
                    if chunk:
                        row.extend(chunk)
                    else:
                        # The first writer may still be opening its pipe.
                        # This polling interval is not an idle deadline.
                        self.cancelled.wait(.01)
            if row.count(b'\n') != 1 or not row.endswith(b'\n'):
                raise RuntimeError('reference session returned extra observations')
            raw = bytes(row)
            self.output_log.write(raw)
            self.output_log.flush()
            return output_samples(raw, [tick], self.interface, self.profile.get('output_qualification', []))[0]
        finally:
            self.execution_slots.release()

    def drive(self, pins):
        with self._lock:
            self._active()
            updated = {**self.inputs, **self.validate_pins(pins)}
            snapshot = self._request(self._record('D', self.time_fs, updated) +
                                     self._record('R', self.time_fs), self.time_fs)
            self.inputs, self.snapshot = updated, snapshot
            return self.read()

    def advance_fs(self, fs):
        with self._lock:
            self._active()
            if type(fs) is not int or not 0 <= fs <= self.MAX_TIME_FS-self.time_fs:
                raise ValueError('delay must fit nonnegative 64-bit fs time')
            if fs == 0:
                return self.read()
            tick = self.time_fs + fs
            self.snapshot = self._request(self._record('R', tick), tick)
            self.time_fs, self.time_ps = tick, tick//1000
            return self.read()

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise ValueError('delay must be nonnegative integer ps')
        return self.advance_fs(ps*1000)

    def read(self):
        with self._lock:
            self._active()
            return {**self.snapshot, 'outputs': dict(self.snapshot['outputs'])}

    def cancel(self):
        self.cancelled.set()
        with self.process_lock:
            if self.input_fd is not None:
                os.close(self.input_fd)
                self.input_fd = None
            if self.proc is not None:
                try:
                    self.proc.wait(timeout=3)  # explicit close/cancel cleanup only
                except subprocess.TimeoutExpired:
                    stop_child(self.proc)

    def close(self):
        self.cancel()
        with self._lock:
            if self.closed:
                return
            for name in ('input_fd','output_fd'):
                value = getattr(self, name)
                if value is not None:
                    os.close(value)
                    setattr(self, name, None)
            for name in ('stdout','stderr','input_log','output_log'):
                value = getattr(self, name)
                if value is not None:
                    value.close()
                    setattr(self, name, None)
            stdout_path = Path(self.history.name)/'stdout'
            self.close_stdout_tail = ''
            if stdout_path.is_file():
                with stdout_path.open('rb') as stream:
                    stream.seek(0,2)
                    stream.seek(max(0,stream.tell()-65536))
                    self.close_stdout_tail = stream.read(65536).decode(errors='replace')
            self.history.cleanup()
            self.closed = True
