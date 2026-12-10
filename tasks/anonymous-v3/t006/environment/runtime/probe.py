#!/usr/bin/env python3
"""Set reference pins, advance time and read outputs; replay complete stimuli in the grader's timing."""
import argparse
import contextlib
import io
import shutil
import json
import os
import sys
import tempfile

from chipprobe import (TIME_UNITS, MAX_CONTROL_REQUEST_BYTES, RunError, cancel, close_all, decode_sample, interface, iter_row_events, request, row_events, run_stream,
                       sessions, time_fs, write_vcd)



_JSON_INVALID = object()


class _JSONRowReader:
    """Fold row members as they arrive; retain only the finite input mapping.

    Superseded values are parsed without retaining them. Nested values are
    validated with a disk stack, so neither their size nor nesting consumes
    an accumulating in-memory buffer.
    """

    def __init__(self, source, inputs):
        self.source = source
        self.inputs = {pin: width for pin, width in inputs.items() if pin != 'clk'}
        self.key_width = max(map(len, self.inputs), default=0)
        self.value_width = max(self.inputs.values(), default=0)
        self.buffer = ''
        self.index = 0

    def peek(self):
        if self.index == len(self.buffer):
            self.buffer = self.source.read(65536)
            self.index = 0
        return self.buffer[self.index:self.index + 1]

    def take(self):
        char = self.peek()
        self.index += bool(char)
        return char

    def expect(self, char):
        if self.take() != char:
            raise ValueError('invalid JSON stimulus')

    def space(self):
        newline = False
        while True:
            char = self.peek()
            if not char or not char.isspace():
                return newline
            newline = newline or char == '\n'
            self.index += 1

    def string(self, limit):
        self.expect('"')
        value = []
        overflow = False
        escapes = {'"': '"', '\\': '\\', '/': '/', 'b': '\b',
                   'f': '\f', 'n': '\n', 'r': '\r', 't': '\t'}
        while True:
            char = self.take()
            if not char or ord(char) < 32:
                raise ValueError('invalid JSON string')
            if char == '"':
                return _JSON_INVALID if overflow else ''.join(value)
            if char == '\\':
                char = self.take()
                if char == 'u':
                    digits = ''.join(self.take() for _ in range(4))
                    if len(digits) != 4 or any(c not in '0123456789abcdefABCDEF' for c in digits):
                        raise ValueError('invalid JSON escape')
                    char = chr(int(digits, 16))
                elif char in escapes:
                    char = escapes[char]
                else:
                    raise ValueError('invalid JSON escape')
            if len(value) < limit:
                value.append(char)
            else:
                overflow = True

    def number(self):
        negative = self.peek() == '-'
        if negative:
            self.take()
        if negative and self.peek() == 'I':
            self.literal('Infinity')
            return _JSON_INVALID
        char = self.take()
        if not char or char not in '0123456789':
            raise ValueError('invalid JSON number')
        value = int(char)
        limit = (1 << self.value_width) - 1
        if char != '0':
            while self.peek() and self.peek() in '0123456789':
                digit = int(self.take())
                if value is not _JSON_INVALID:
                    value = value * 10 + digit
                    if value > limit:
                        value = _JSON_INVALID
        floating = False
        if self.peek() == '.':
            floating = True
            self.take()
            if not self.peek() or self.peek() not in '0123456789':
                raise ValueError('invalid JSON fraction')
            while self.peek() and self.peek() in '0123456789':
                self.take()
        if self.peek() and self.peek() in 'eE':
            floating = True
            self.take()
            if self.peek() and self.peek() in '+-':
                self.take()
            if not self.peek() or self.peek() not in '0123456789':
                raise ValueError('invalid JSON exponent')
            while self.peek() and self.peek() in '0123456789':
                self.take()
        if floating or (negative and value != 0):
            return _JSON_INVALID
        return value

    def literal(self, token):
        for char in token:
            self.expect(char)

    def atom(self, limit):
        char = self.peek()
        if char == '"':
            return self.string(limit)
        if char and char in '-0123456789':
            return self.number()
        tokens = {'t': 'true', 'f': 'false', 'n': 'null',
                  'N': 'NaN', 'I': 'Infinity'}
        if char in tokens:
            self.literal(tokens[char])
            return _JSON_INVALID
        raise ValueError('invalid JSON value')

    def compound(self):
        # States: array first/value/after, object first/key/colon/value/after.
        state = 0 if self.take() == '[' else 3
        depth = 0
        with tempfile.TemporaryFile(mode='w+b') as stack:
            while True:
                self.space()
                char = self.peek()
                closed = False
                if state in (0, 1):
                    if state == 0 and char == ']':
                        self.take()
                        closed = True
                    else:
                        state = 2
                        if char and char in '[{':
                            stack.seek(depth)
                            stack.write(bytes([state]))
                            depth += 1
                            state = 0 if self.take() == '[' else 3
                        else:
                            self.atom(0)
                elif state == 2:
                    if char == ',':
                        self.take()
                        state = 1
                    elif char == ']':
                        self.take()
                        closed = True
                    else:
                        raise ValueError('invalid JSON array')
                elif state in (3, 4):
                    if state == 3 and char == '}':
                        self.take()
                        closed = True
                    else:
                        self.string(0)
                        state = 5
                elif state == 5:
                    self.expect(':')
                    state = 6
                elif state == 6:
                    state = 7
                    if char and char in '[{':
                        stack.seek(depth)
                        stack.write(bytes([state]))
                        depth += 1
                        state = 0 if self.take() == '[' else 3
                    else:
                        self.atom(0)
                else:
                    if char == ',':
                        self.take()
                        state = 4
                    elif char == '}':
                        self.take()
                        closed = True
                    else:
                        raise ValueError('invalid JSON object')
                if closed:
                    if not depth:
                        return _JSON_INVALID
                    depth -= 1
                    stack.seek(depth)
                    state = stack.read(1)[0]

    def row(self):
        self.expect('{')
        self.space()
        row = {}
        if self.peek() == '}':
            self.take()
            return row
        while True:
            pin = self.string(self.key_width)
            if pin not in self.inputs:
                raise ValueError('JSON row contains an unknown input or clk')
            self.space()
            self.expect(':')
            self.space()
            char = self.peek()
            value = self.compound() if char and char in '[{' else self.atom(self.value_width)
            row[pin] = value  # json.loads duplicate-member semantics: last wins.
            self.space()
            char = self.take()
            if char == '}':
                break
            if char != ',':
                raise ValueError('invalid JSON row object')
            self.space()
        for pin, value in row.items():
            width = self.inputs[pin]
            if type(value) is int and 0 <= value < 1 << width:
                continue
            if isinstance(value, str) and len(value) == width and not set(value) - {'0', '1'}:
                continue
            raise ValueError('%s must be an in-range integer or %d binary digits' % (pin, width))
        return row

    def rows(self):
        self.space()
        if not self.peek():
            raise ValueError('incomplete JSON stimulus')
        array = self.peek() == '['
        if array:
            self.take()
            self.space()
            if self.peek() == ']':
                self.take()
                self.space()
                if self.peek():
                    raise ValueError('trailing data after JSON rows')
                return
        while True:
            yield self.row()
            newline = self.space()
            if array:
                char = self.take()
                if char == ']':
                    self.space()
                    if self.peek():
                        raise ValueError('trailing data after JSON rows')
                    return
                if char != ',':
                    raise ValueError('JSON rows need a comma or closing bracket')
                self.space()
            elif not self.peek():
                return
            elif not newline:
                raise ValueError('JSONL rows need a newline')


def iter_json_rows(source):
    """Stream JSON arrays or JSONL with a bounded row mapping and I/O buffer."""
    text = io.TextIOWrapper(source, encoding='utf8')
    try:
        yield from _JSONRowReader(text, interface()['inputs']).rows()
    finally:
        text.detach()


@contextlib.contextmanager
def load_stimulus(path):
    source = sys.stdin.buffer if path == '-' else open(path, 'rb')
    try:
        with tempfile.TemporaryFile(mode='w+b') as raw:
            shutil.copyfileobj(source, raw, 65536)
            raw.seek(0)
            first = b''
            while not first:
                chunk = raw.read(65536)
                if not chunk:
                    raise ValueError('empty stimulus')
                first = chunk.lstrip()[:1]
            raw.seek(0)
            if first in (b'[', b'{'):
                with tempfile.TemporaryFile(mode='w+b') as events:
                    for line in iter_row_events(iter_json_rows(raw)):
                        events.write(line.encode('ascii'))
                    events.seek(0)
                    yield events
            else:
                yield raw
    finally:
        if path != '-':
            source.close()


def run_command(args):
    failure = None
    with load_stimulus(args.stimulus) as stimulus, tempfile.TemporaryFile(mode='w+b') as samples:
        schema = interface() if (args.decode or args.vcd) else None
        target = None
        if args.output:
            directory = os.path.dirname(os.path.abspath(args.output))
            handle, temporary = tempfile.mkstemp(prefix='.probe-run-', dir=directory)
            target = os.fdopen(handle, 'wb')
        out = target or sys.stdout.buffer
        try:
            for line in run_stream(stimulus, wait=0 if args.no_wait else args.wait):
                if args.vcd:
                    samples.write(line)
                if args.decode:
                    stamp, values = decode_sample(line, schema)
                    out.write((json.dumps(dict(time_fs=stamp, outputs=values)) + '\n').encode())
                else:
                    out.write(line)
                if target is None:
                    out.flush()
        except RunError as error:
            failure = error
        finally:
            if target is not None:
                target.close()
                os.replace(temporary, args.output)
            if args.vcd:
                stimulus.seek(0)
                samples.seek(0)
                write_vcd(args.vcd, stimulus, samples, schema)
    if failure is not None:
        status = failure.status
        kind = status.get('kind') or ('busy' if status.get('busy') else 'error')
        print('probe run failed (%s): %s' % (kind, failure), file=sys.stderr)
        return 1
    return 0


def load_control(argument):
    if argument != '-':
        return json.loads(argument)
    data = sys.stdin.buffer.read(MAX_CONTROL_REQUEST_BYTES + 1)
    if len(data) > MAX_CONTROL_REQUEST_BYTES:
        raise ValueError('control request exceeds 16777216 bytes')
    return json.loads(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('info')
    opened = commands.add_parser('open')
    opened.add_argument('pins', help='complete initial input JSON object, or - for stdin')
    setter = commands.add_parser('set')
    setter.add_argument('session')
    setter.add_argument('pins', help='input changes as JSON object, or - for stdin')
    advanced = commands.add_parser('advance')
    advanced.add_argument('session')
    advanced.add_argument('value', type=int)
    advanced.add_argument('--unit', choices=TIME_UNITS, required=True)
    for operation in ('read', 'close'):
        commands.add_parser(operation).add_argument('session')
    commands.add_parser('sessions', help='list open sessions (token, age, idle time, simulation time)')
    commands.add_parser('close-all', help='close every open session')
    cancel_command = commands.add_parser('cancel', help='cancel an active batch run; info lists its token')
    cancel_command.add_argument('run')
    runner = commands.add_parser('run', help='replay a complete stimulus on a fresh reference (see /app/OBSERVE.md)')
    runner.add_argument('stimulus', help='event-line file, JSON rows file, or - for stdin')
    runner.add_argument('-o', '--output', help='write the sample lines to this file instead of stdout')
    runner.add_argument('--decode', action='store_true', help='write JSON objects with named outputs instead')
    runner.add_argument('--vcd', help='also write a VCD waveform of the inputs and sampled outputs')
    runner.add_argument('--wait', type=float, default=None,
                        help='legacy compatibility option; 0 fails on busy, otherwise no wait deadline')
    runner.add_argument('--no-wait', action='store_true', help='return busy without waiting for the instance')
    args = parser.parse_args()
    try:
        if args.command == 'run':
            return run_command(args)
        if args.command == 'cancel':
            print(json.dumps(cancel(args.run)))
            return 0
        if args.command == 'sessions':
            print(json.dumps(sessions()))
            return 0
        if args.command == 'close-all':
            print(json.dumps({'ok': True, 'closed': close_all()}))
            return 0
        payload = {'op': args.command}
        if hasattr(args, 'session'):
            payload['session'] = args.session
        if args.command in ('open','set'):
            pins = load_control(args.pins)
            if not isinstance(pins, dict):
                raise ValueError('pins must be a JSON object')
            if args.command == 'open':
                payload['initial_pins'] = pins
            else:
                payload.update(op='drive', pins=pins)
        elif args.command == 'advance':
            payload['fs'] = time_fs(args.value, args.unit)
        print(json.dumps(request(**payload)))
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
