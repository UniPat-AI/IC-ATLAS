"""Private file/pipe adapter for installed, precompiled fixed-cell reference models.

There is no compiler, RTL fallback, scorer, hidden case selector or process
supervisor here. The service supplies its cancellable run_process callback
for batch and an owned exchange/close transport for stateful operations.
"""
import hashlib
from pathlib import Path
import re


class ReferenceProcessError(RuntimeError):
    """Trusted model/transport failure; never a candidate functional score."""


def file_sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def pinned(ref):
    path = Path(ref['path']).resolve(strict=True)
    if file_sha(path) != ref['sha256']:
        raise ReferenceProcessError('installed reference artifact changed')
    return path


class PortCodec:
    """The existing model profile's explicit arrays define all packing order."""
    def __init__(self, profile):
        interface = profile['interface']
        self.inputs, self.outputs = {}, {}
        for group, order, destination in [
            ('inputs', profile['input_port_order'], self.inputs),
            ('outputs', profile['output_port_order'], self.outputs),
        ]:
            if len(order) != len(set(order)) or set(order) != set(interface[group]):
                raise ValueError('exact ordered public port list required')
            for name in order:
                width = interface[group][name]
                if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*', name) or type(width) is not int or width < 1:
                    raise ValueError('invalid public port schema')
                destination[name] = width
        if set(self.inputs) & set(self.outputs):
            raise ValueError('public input/output names overlap')
        self.clock = profile['clock_port']
        if self.inputs.get(self.clock) != 1:
            raise ValueError('one-bit declared row clock required')
        self.row_order = [name for name in self.inputs if name != self.clock]
        if profile['input_format_order'] != self.row_order:
            raise ValueError('compiled input field order changed')
        if set(profile['input_formats']) != set(self.row_order):
            raise ValueError('exact compiled input field formats required')
        self.formats = {name: profile['input_formats'][name] for name in self.row_order}
        # v2: a batch row is every output at 4 ns, then the SRAM pins again at 9 ns (profile field layout)
        self.batch_fields = [(name, width) for name, width, _ in profile.get('batch_output_fields', [])] or list(self.outputs.items())
        if any(kind not in ('h', 'b', 'd') for kind in self.formats.values()):
            raise ValueError('unsupported compiled input field format')

    def pins(self, changes, complete=False):
        if not isinstance(changes, dict) or set(changes) - set(self.inputs):
            raise ValueError('only public input pins may be driven')
        if complete and set(changes) != set(self.inputs):
            raise ValueError('explicit initial value required for every public input')
        bits = {}
        for name, value in changes.items():
            width = self.inputs[name]
            if type(value) is int and 0 <= value < 1 << width:
                bits[name] = format(value, f'0{width}b')
            elif isinstance(value, str) and len(value) == width and not set(value) - set('01xz'):
                bits[name] = value
            else:
                raise ValueError('input must fit its width or be an exact-width 01xz string')
        return bits

    def input_row(self, line):
        words = line.split()
        if len(words) != len(self.row_order):
            raise ValueError('input field count differs from compiled model')
        for name, word in zip(self.row_order, words):
            width, kind = self.inputs[name], self.formats[name]
            if kind == 'b':
                valid = len(word) == width and not set(word) - set('01xz')
            elif kind == 'h':
                valid = (len(word) == (width + 3) // 4 and
                         re.fullmatch('[0-9a-f]+', word) is not None and int(word, 16) < 1 << width)
            else:
                valid = re.fullmatch('[0-9]+', word) is not None and int(word) < 1 << width
            if not valid:
                raise ValueError('input field differs from compiled format: ' + name)
        return words

    def output_row(self, line):
        words = line.split()
        if len(words) != len(self.batch_fields) or any(
            len(word) != width or set(word) - set('01xz')
            for word, (_, width) in zip(words, self.batch_fields)
        ):
            raise ReferenceProcessError('invalid complete four-state model output row')
        return words

    def snapshot(self, line):
        fields = line.split()
        if len(fields) != len(self.outputs) + 3 or fields[0] != 'CPROBE':
            raise ReferenceProcessError('invalid stateful model response')
        try:
            precision, ticks = int(fields[1]), int(fields[2])
        except ValueError:
            raise ReferenceProcessError('invalid stateful model time') from None
        if precision != -15 or not 0 <= ticks < 1 << 64:
            raise ReferenceProcessError('stateful model must use exact unsigned 64-bit fs time')
        outputs = {}
        for (name, width), word in zip(self.outputs.items(), fields[3:]):
            word = word.lower()
            if not word or len(word) > width or set(word) - set('01xz'):
                raise ReferenceProcessError('invalid stateful model output bits')
            word = word.rjust(width, word[0] if word[0] in 'xz' else '0')
            outputs[name] = word if set(word) & set('xz') else int(word, 2)
        return {'time_fs': ticks, 'time_ps': ticks // 1000, 'outputs': outputs}


def batch_argv(profile, stimulus, output):
    """Exactly the qualified cycle transport argv; do not re-encode input rows."""
    model, vvp, plugin = [pinned(profile[name]) for name in ('model', 'vvp', 'plugin')]
    paths = [Path(stimulus).resolve(strict=True), Path(output).resolve()]
    for path in paths:
        try:
            valid = len(str(path).encode('ascii')) <= 1023
        except UnicodeEncodeError:
            valid = False
        if not valid:
            raise ValueError('compiled reader requires an ASCII path of at most 1023 bytes')
    return [str(vvp), '-n', '-M', str(plugin.parent), '-m', plugin.stem, str(model),
            '+INPUT=' + str(paths[0]), '+OUTPUT=' + str(paths[1])]


def batch(profile, stimulus, work, run_process, timeout=None):
    """Use the caller's cancellable executor; return the validated raw file.

    The callback contract is run_process(argv, cwd, timeout, stem=...), returning
    the existing exit_code/timed_out/cleanup_errors/cleanup receipt. Streaming the
    validated output file to a socket remains the service's responsibility.
    """
    codec = PortCodec(profile)
    stimulus, work = Path(stimulus).resolve(strict=True), Path(work).resolve(strict=True)
    output = work / 'observed.txt'
    if output.exists() or output.is_symlink():
        raise ValueError('fresh output path required; stale reference rows are forbidden')
    before = file_sha(stimulus)
    count = 0
    with stimulus.open(encoding='ascii') as stream:
        for count, line in enumerate(stream, 1):
            codec.input_row(line)
    if not count:
        raise ValueError('empty stimulus')
    receipt = run_process(batch_argv(profile, stimulus, output), work, timeout, stem='reference-batch')
    if (receipt.get('exit_code') != 0 or receipt.get('timed_out') is not False or
            receipt.get('cleanup_errors') != [] or
            receipt.get('cleanup', {}).get('owned_remaining') != []):
        raise ReferenceProcessError('reference model process/cleanup failed')
    if file_sha(stimulus) != before:
        raise ReferenceProcessError('stimulus changed during model execution')
    sampled = 0
    with output.open(encoding='ascii') as stream:
        for sampled, line in enumerate(stream, 1):
            codec.output_row(line)
    if sampled != count:
        raise ReferenceProcessError('reference model did not produce exactly one complete output row per input')
    return {'path': str(output), 'sha256': file_sha(output), 'rows': count, 'execution': receipt}


def event_harness(codec, top='dut'):
    """Build-time harness source; compile with the same gate netlist/cells/INIT.

    All input declarations are statically zero exactly as cp_netlist_tb. Explicit
    initial pins are assigned in one time0 active process, before the event VPI's
    read/write-synchronization snapshot. No internal state is initialized here.
    The new event-model path still requires actual gate/row qualification.
    """
    lines = ['`timescale 1fs/1fs', 'module oracle_tb;']
    lines += [f'reg [{width-1}:0] {name} = 0;' for name, width in codec.inputs.items()]
    lines += [f'wire [{width-1}:0] {name};' for name, width in codec.outputs.items()]
    names = [*codec.inputs, *codec.outputs]
    lines += [top + ' model(' + ','.join(f'.{name}({name})' for name in names) + ');', 'initial begin']
    lines += [f'if(!$value$plusargs("INITIAL_{name}=%b",{name}))$fatal(1,"explicit initial input absent");'
              for name in codec.inputs]
    return '\n'.join([*lines, 'end', 'endmodule', ''])


def event_argv(profile, codec, initial_pins):
    """event_model/event_plugin are explicitly installed assets; no RTL fallback."""
    initial = codec.pins(initial_pins, complete=True)
    vvp, model, plugin = [pinned(profile[name]) for name in ('vvp', 'event_model', 'event_plugin')]
    return [str(vvp), '-n', '-M', str(plugin.parent), '-m', plugin.stem, str(model),
            '+public_inputs=' + ','.join(codec.inputs), '+public_outputs=' + ','.join(codec.outputs),
            *['+INITIAL_' + name + '=' + initial[name] for name in codec.inputs]]


class EventSession:
    """Existing public EventSimulation API over an already-owned gate process.

    transport.exchange(command) writes one line and returns one CPROBE line;
    transport.close() must boundedly reap only that owned process. Its initial
    response is supplied by the caller after spawning event_argv().
    """
    MAX_TIME_FS = (1 << 64) - 1

    def __init__(self, codec, transport, initial_pins, initial_response):
        self.codec, self.transport = codec, transport
        self.closed = False
        self.inputs = codec.pins(initial_pins, complete=True)
        try:
            self.snapshot = codec.snapshot(initial_response)
            if self.snapshot['time_fs'] != 0:
                raise ReferenceProcessError('stateful reference must start at time0')
            self.time_fs = 0
        except BaseException:
            self.close()
            raise

    def validate_pins(self, pins):
        return self.codec.pins(pins)

    def _exchange(self, command, expected_time):
        if self.closed:
            raise ValueError('reference session is closed')
        try:
            sampled = self.codec.snapshot(self.transport.exchange(command))
            if sampled['time_fs'] != expected_time:
                raise ReferenceProcessError('stateful reference time differs from requested event')
        except BaseException:
            self.close()
            raise
        self.snapshot, self.time_fs = sampled, expected_time
        return sampled

    def drive(self, pins):
        changed = dict(self.inputs, **self.validate_pins(pins))
        sampled = self._exchange('D ' + ' '.join(changed[name] for name in self.codec.inputs), self.time_fs)
        self.inputs = changed
        return sampled

    def advance_fs(self, fs):
        if type(fs) is not int or fs < 0 or self.time_fs + fs > self.MAX_TIME_FS:
            raise ValueError('delay must fit nonnegative unsigned64 fs time')
        return self._exchange('A ' + str(fs), self.time_fs + fs)

    def advance(self, ps):
        if type(ps) is not int or ps < 0:
            raise ValueError('delay must be nonnegative integer ps')
        return self.advance_fs(ps * 1000)

    def read(self):
        return self._exchange('R', self.time_fs)

    def close(self):
        if not self.closed:
            self.closed = True
            self.transport.close()
