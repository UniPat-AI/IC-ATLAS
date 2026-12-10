"""Reference-only native pin/time engine with explicit cancellation."""
import ctypes
import errno
import json
import os
from pathlib import Path
import shlex
import signal
import subprocess
import tempfile
import threading
import time
from instance_quota import cleanup_construction
from bundle_compile import compilation_sources, compilation_options

INTERFACE = json.loads(Path(__file__).with_name('backend-interface.json').read_text())
CONFIG = json.loads(Path(__file__).with_name('native_backend-runtime.json').read_text())
TOOL_PREFIX = CONFIG['tool_authority']['install_prefix']
NATIVE_RECORD_BYTES = sum(INTERFACE['outputs'].values()) + len(INTERFACE['outputs']) + 256
CLEANUP_SECONDS = 10
# Reap only our child process groups if an interrupted compiler loses a child.
if ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0) != 0:
    raise OSError(ctypes.get_errno(), 'cannot establish reference child ownership')


def tail(path, size=2000):
    with Path(path).open('rb') as stream:
        stream.seek(0, os.SEEK_END)
        stream.seek(max(0, stream.tell() - size))
        return stream.read(size).decode(errors='replace')


class EventSimulation:
    def __init__(self, sources, initial_pins=None, on_construct=None):
        self.proc = self.compiler = self.directory = None
        self._instance_processes = []
        self._process_lock = threading.Lock()
        self._cancelled = threading.Event()
        self.cycles = 0
        if on_construct is not None:
            on_construct(self)
        try:
            self._check_cancelled()
            sources = compilation_sources(sources)
            self.inputs = self.validate_initial_pins(initial_pins)
            self.directory = tempfile.TemporaryDirectory(prefix='native-reference-')
            directory = Path(self.directory.name)
            ports = [f"reg [{w-1}:0] {p} = {w}'b{self.inputs[p]};" for p, w in INTERFACE['inputs'].items()]
            ports += [f'wire [{w-1}:0] {p};' for p, w in INTERFACE['outputs'].items()]
            connections = ', '.join(f'.{p}({p})' for p in [*INTERFACE['inputs'], *INTERFACE['outputs']])
            harness = '\n'.join(['`timescale 1fs/1fs', 'module oracle_tb;', *ports, f'chip_view model({connections});', 'endmodule'])
            (directory / 'harness.v').write_text(harness)
            flags=CONFIG['functional_iverilog_flags']
            if flags != ['-g2012','-gno-specify','-DTETRAMAX']:
                raise RuntimeError('unqualified functional compilation profile')
            argv = [TOOL_PREFIX + '/bin/iverilog', *flags, '-s', 'oracle_tb', '-o', 'native.vvp',
                    *shlex.split(compilation_options(sources)),
                    *[str(Path(p).resolve()) for p in sources], 'harness.v']
            with (directory / 'compile.stdout').open('wb') as stdout, (directory / 'compile.stderr').open('wb') as stderr:
                self.compiler = self._spawn(argv, cwd=directory, stdout=stdout, stderr=stderr)
                code = self.compiler.wait()
            self._check_cancelled()
            if code:
                raise RuntimeError('reference native compilation failed: ' + tail(directory / 'compile.stderr'))
            with (directory / 'native.stderr').open('wb') as stderr:
                self.proc = self._spawn([TOOL_PREFIX + '/bin/vvp', '-n', '-M', str(Path(__file__).parent),
                      '-m', 'reference_event', 'native.vvp',
                      '+public_inputs=' + ','.join(INTERFACE['inputs']),
                      '+public_outputs=' + ','.join(INTERFACE['outputs'])],
                      cwd=directory, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                      stderr=stderr, text=True, bufsize=1)
            self.snapshot = self._read()
        except BaseException:
            cleanup_construction(self)
            raise

    def _check_cancelled(self):
        if self._cancelled.is_set():
            raise RuntimeError('model operation was cancelled')

    def _spawn(self, argv, **options):
        with self._process_lock:
            self._check_cancelled()
            process = subprocess.Popen(argv, start_new_session=True, **options)
            self._instance_processes.append(process)
            return process

    def _read(self):
        # Each actual native record is bounded by the fixed public pin widths.
        # Other cumulative diagnostic output is streamed to private disk.
        with (Path(self.directory.name) / 'native.diagnostics').open('a') as diagnostics:
            while True:
                self._check_cancelled()
                line = self.proc.stdout.readline(NATIVE_RECORD_BYTES + 1)
                if not line:
                    raise RuntimeError('native reference simulation ended')
                if not line.startswith('CPROBE '):
                    diagnostics.write(line)
                    if not line.endswith('\n'):
                        while line and not line.endswith('\n'):
                            line = self.proc.stdout.readline(NATIVE_RECORD_BYTES + 1)
                            diagnostics.write(line)
                    continue
                if len(line) > NATIVE_RECORD_BYTES or not line.endswith('\n'):
                    raise RuntimeError('native output record differs from public widths')
                _, precision, ticks, *values = line.split()
                self.precision, self.ticks = int(precision), int(ticks)
                if self.precision != -15:
                    raise RuntimeError('native precision must be exactly 1 fs')
                self.time_ps = self.ticks // 1000
                self.time_fs = self.ticks
                if len(values) != len(INTERFACE['outputs']):
                    raise RuntimeError('native output schema mismatch')
                outputs = {}
                for (pin, width), value in zip(INTERFACE['outputs'].items(), values):
                    value = value.lower()
                    if not value or set(value) - set('01xz') or len(value) > width:
                        raise RuntimeError('invalid native output')
                    value = value.rjust(width, value[0] if value[0] in 'xz' else '0')
                    outputs[pin] = value if set(value) & set('xz') else int(value, 2)
                return {'outputs': outputs, 'time_ps': self.time_ps, 'time_fs': self.time_fs}

    def _command(self, line):
        self._check_cancelled()
        self.proc.stdin.write(line + '\n')
        self.proc.stdin.flush()
        self.snapshot = self._read()
        return self.snapshot

    def validate_initial_pins(self, pins):
        if not isinstance(pins, dict) or set(pins) != set(INTERFACE['inputs']):
            raise ValueError('initial_pins must give every public input an explicit four-state value: ' + ', '.join(INTERFACE['inputs']))
        values = self.validate_pins(pins)
        return {pin: values[pin] for pin in INTERFACE['inputs']}

    def validate_pins(self, pins):
        if not isinstance(pins, dict):
            raise ValueError('pins must be an object')
        changes = {}
        for pin, value in pins.items():
            if pin not in INTERFACE['inputs']:
                raise ValueError('only public input pins may be driven')
            width = INTERFACE['inputs'][pin]
            if type(value) is int and 0 <= value < 1 << width:
                bits = format(value, f'0{width}b')
            elif isinstance(value, str) and len(value) == width and not set(value.lower()) - set('01xz'):
                bits = value.lower()
            else:
                raise ValueError('input must be a fitting integer or full-width string of 0/1/x/z')
            changes[pin] = bits
        return changes

    def drive(self, pins):
        changes = self.validate_pins(pins)
        self.inputs.update(changes)
        return self._command('D ' + ' '.join(self.inputs.values()))

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise ValueError('simulation delay must be a nonnegative integer number of ps')
        return self.advance_fs(ps * 1000)

    def advance_fs(self, fs):
        if type(fs) is not int or fs < 0:
            raise ValueError('simulation delay must be a nonnegative integer number of fs')
        if self.ticks + fs >= 1 << 64:
            raise ValueError('simulation time exceeds the simulator 64-bit time representation')
        return self._command('A ' + str(fs))

    def read(self):
        return self._command('R')

    def cancel(self):
        self._cancelled.set()
        with self._process_lock:
            processes = list(self._instance_processes)
        for process in processes:
            if process.poll() is not None:
                continue
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    def close(self):
        self.cancel()
        deadline = time.monotonic() + CLEANUP_SECONDS
        for process in self._instance_processes:
            process.wait(timeout=max(0, deadline - time.monotonic()))
            while True:
                try:
                    child, _ = os.waitpid(-process.pid, os.WNOHANG)
                    if child:
                        continue
                except ChildProcessError:
                    break
                # waitpid returned 0: an actual child in this owned group is
                # still live. Do not signal an expired/reused group number.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError('owned model/compiler group remains live; retry close')
                time.sleep(.01)
            for name in ('stdin', 'stdout', 'stderr'):
                pipe = getattr(process, name, None)
                if pipe is not None:
                    pipe.close()
        if self.directory is not None:
            self.directory.cleanup()
