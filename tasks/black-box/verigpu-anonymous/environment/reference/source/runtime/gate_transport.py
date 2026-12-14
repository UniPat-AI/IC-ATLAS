"""Mechanical public-pin transport for the fixed mapped model."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
from output_view import mask_sample_line
from chipprobe import iter_stimulus_rows

ROOT = Path(__file__).resolve().parent
NATIVE = ROOT.parent / 'native'
INPUTS = ('clk', 'rst', 'input0', 'input1', 'input2', 'input3')
WIDTHS = (1, 1, 32, 32, 32, 32)
OUTPUTS = ('output0', 'output1', 'output2', 'output3', 'output4', 'output5', 'output6', 'output7', 'output8', 'output9', 'output10', 'output11', 'output12', 'output13')
HEX_FIELDS = frozenset(pin for pin in OUTPUTS if pin not in
                       ('output6', 'output0', 'output2', 'output5', 'output10', 'output11'))


def packed(values):
    word = 0
    for value, width in zip(values, WIDTHS):
        if type(value) is not int or not 0 <= value < 1 << width:
            raise ValueError('input outside encoding width')
        word = (word << width) | value
    if len(values) != len(WIDTHS):
        raise ValueError('complete input word required')
    return format(word, '033x')


def vvp_argv(model):
    return [str(NATIVE / 'bin/vvp'), '-n', '-M', str(NATIVE / 'lib/ivl'),
            '-M', str(ROOT), '-m', 'named_settle', str(model)]


def parse_row(line):
    fields = line.split()
    if len(fields) > 7:
        raise ValueError('extra cycle field')
    if (len(fields) != 7 or not re.fullmatch(r'[+-]?[0-9]+', fields[0])
            or any(not re.fullmatch(r'[+-]?(?:0[xX])?[0-9a-fA-F]+', value) for value in fields[1:])):
        raise ValueError('invalid binary input cycle')
    row = (int(fields[0], 10), *(int(value, 16) for value in fields[1:]))
    if not 0 <= row[0] <= 1 or any(not 0 <= value <= 0xffffffff for value in row[1:]):
        raise ValueError('invalid binary input cycle')
    return row


def write_events(source, target):
    cycles = 0
    failure = None
    with Path(source).open('rb') as handle, Path(target).open('w') as out:
        try:
            for row in iter_stimulus_rows(handle):
                if (cycles + 1) * 10000000 + 1 > (1 << 64) - 1:
                    raise ValueError('simulation time exceeds its representation')
                rst, input0, input1, input2_l, input3_l, input2_h, input3_h = row
                tick = cycles * 10000000
                for op, stamp, pins in ((0, tick, (0, rst, input0, input1, input2_l, input3_l)),
                                        (1, tick + 4000000, None),
                                        (0, tick + 5000000, (1, rst, input0, input1, input2_l, input3_l)),
                                        (0, tick + 6000000, (1, rst, input0, input1, input2_h, input3_h)),
                                        (1, tick + 7000000, None),
                                        (0, tick + 10000000, (0, rst, input0, input1, input2_h, input3_h))):
                    out.write('%d %d %s\n' % (op, stamp, packed(pins) if pins is not None else '0' * 33))
                cycles += 1
        except ValueError as error:
            failure = str(error)
    return cycles, failure


def completion_markers(path, expected):
    """Discard overlong diagnostic lines in chunks, without discarding the log file."""
    found = set()
    limit = max(map(len, expected)) + 2
    with Path(path).open('r', encoding='ascii', errors='replace', newline=None) as stream:
        while line := stream.readline(limit):
            if len(line) == limit and not line.endswith('\n'):
                while line and not line.endswith('\n'):
                    line = stream.readline(65536)
                continue
            text = line.strip()
            if text in expected:
                found.add(text)
    return found


def sample_line(line, index):
    fields = line.decode('ascii').lower().split()
    row, high = divmod(index, 2)
    tick = (10 * row + (7 if high else 4)) * 1000000
    if len(fields) != 16 or fields[:2] != ['r', str(tick)]:
        raise RuntimeError('mapped replay sample timestamp or shape changed')
    for pin, value in zip(OUTPUTS, fields[2:]):
        if not re.fullmatch(r'[0-9a-fxz]{8}' if pin in HEX_FIELDS else r'[01xz]', value):
            raise RuntimeError('mapped replay sample width changed')
    return mask_sample_line('%d %s %s\n' % (row, 'H' if high else 'L', ' '.join(fields[2:])))


def replay(source, destination):
    """Reuse the exact successful compiled gate image, with original D/R order."""
    with tempfile.TemporaryDirectory(prefix='gate-replay-') as scratch:
        scratch = Path(scratch)
        cycles, failure = write_events(source, scratch / 'events.txt')
        samples = 0
        if cycles:
            read_fd, write_fd = os.pipe()
            try:
                with (scratch / 'execution.log').open('wb') as log:
                    process = subprocess.Popen(vvp_argv(ROOT / 'gate_replay.vvp') + [
                        '+INPUT=' + str(scratch / 'events.txt'), '+OUTPUT=/proc/self/fd/%d' % write_fd,
                        '+FINISH_TIME_FS=' + str(cycles * 10000000 + 1)],
                        stdout=log, stderr=log, stdin=subprocess.DEVNULL, pass_fds=(write_fd,))
                os.close(write_fd)
                write_fd = None
                with os.fdopen(read_fd, 'rb') as observed, open(destination, 'w', buffering=1) as output:
                    read_fd = None
                    for line in observed:
                        output.write(sample_line(line, samples))
                        samples += 1
                code = process.wait()
                expected = {'COMPLETE %d %d %d' % (4 * cycles, 2 * cycles, cycles * 10000000),
                            'ACTUAL_FINISH_FS %d' % (cycles * 10000000 + 1)}
                found = completion_markers(scratch / 'execution.log', expected)
                if (code or samples != 2 * cycles
                        or found != expected):
                    raise RuntimeError('mapped replay failed its complete event receipt')
            finally:
                if read_fd is not None:
                    os.close(read_fd)
                if write_fd is not None:
                    os.close(write_fd)
        else:
            open(destination, 'w').close()
        return cycles, samples, failure
