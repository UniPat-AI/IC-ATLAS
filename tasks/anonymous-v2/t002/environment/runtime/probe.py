#!/usr/bin/env python3
"""Set reference pins, advance simulation time, and read public outputs; or replay whole stimulus files."""
import argparse
import contextlib
import json
import os
import sys
import tempfile

from chipprobe import (TIME_UNITS, RunError, decode_row, encode_row, request, row_pins, run_file, time_fs,
                       write_vcd, request_file, MAX_REQUEST_BYTES)


def read_control(text):
    if text != '-':
        return text
    data = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(data) > MAX_REQUEST_BYTES:
        raise ValueError('request exceeds 16777216 bytes; split events into consecutive requests')
    return data.decode('utf-8')


def read_pins(text):
    pins = json.loads(read_control(text))
    if not isinstance(pins, dict):
        raise ValueError('pins must be a JSON object')
    return pins


def stimulus_rows(source, interface):
    """Rows use the documented pin encoding, including full-width four-state input fields 01xz strings.
    JSON objects change the previous row; unspecified initial inputs are 0. Blank lines and # comments are skipped."""
    inputs = row_pins(interface)[0]
    current = {name: 0 for name in inputs}
    for number, line in enumerate(source, 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        try:
            if line.startswith('{'):
                pins = json.loads(line)
                if not isinstance(pins, dict):
                    raise ValueError('expected a JSON object of input pins')
                current = dict(current, **pins)
            else:
                fields = line.split()
                if len(fields) != len(inputs):
                    raise ValueError('expected %d input fields or a JSON object' % len(inputs))
                if not all(bool(field) and not (set(field.lower()) - set('0123456789abcdef'))
                           for name, field in zip(inputs, fields) if not (name in interface['four_state_inputs'])):
                    raise ValueError('hexadecimal input fields must be unsigned hexadecimal integers')
                current = decode_row(line, 'inputs', interface)
            yield encode_row(current, interface)
        except ValueError as error:
            raise ValueError('stimulus line %d: %s' % (number, error)) from None


def replay(args):
    interface = request(op='info')['interface']
    with tempfile.TemporaryDirectory(prefix='probe-run-') as work:
        stimulus, outputs = os.path.join(work, 'stimulus.txt'), os.path.join(work, 'outputs.txt')
        source = sys.stdin if args.stimulus == '-' else open(args.stimulus)
        with source, open(stimulus, 'w') as sink:
            for row in stimulus_rows(source, interface):
                sink.write(row + '\n')
        failure = None
        try:
            run_file(stimulus, outputs)
        except RunError as error:
            failure = error  # still deliver the rows sampled before the failure
        with open(outputs) as rows, (open(args.output, 'w') if args.output else contextlib.nullcontext(sys.stdout)) as sink:
            for row in rows:
                sink.write(json.dumps(decode_row(row, 'outputs', interface)) + '\n' if args.decode else row)
        if args.vcd:
            with open(stimulus) as inputs, open(outputs) as sampled:
                write_vcd(args.vcd, inputs, sampled, interface)
        if failure is not None:
            raise failure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('info')
    opener = commands.add_parser('open', allow_abbrev=False,
                                 help='open a pin session; every public input needs an initial 0/1 value')
    opener.add_argument('pins', nargs='?', help='JSON object of initial input values, or - for stdin')
    opener.add_argument('--zeros', action='store_true', help='inputs not given in PINS start at 0')
    commands.add_parser('sessions', help='list the open pin sessions')
    commands.add_parser('close-all', help='close every open pin session')
    commands.add_parser('cancel', help='cancel a listed session/run token').add_argument('token')
    setter = commands.add_parser('set', allow_abbrev=False)
    setter.add_argument('session')
    setter.add_argument('pins', help='JSON object, or - for stdin')
    advance = commands.add_parser('advance', allow_abbrev=False)
    advance.add_argument('session')
    advance.add_argument('value', type=int)
    advance.add_argument('--unit', choices=TIME_UNITS, required=True)
    events = commands.add_parser('events', help='apply one JSON event list on an existing session')
    events.add_argument('session')
    events.add_argument('events', help='JSON event list, or - for stdin (16 MiB per control request)')
    events.add_argument('-o', '--output', help='stream the JSON response to a file')
    for command in ('read', 'close'):
        commands.add_parser(command).add_argument('session')
    batch = commands.add_parser('run', allow_abbrev=False,
                                help='replay a stimulus file on a fresh reference model in the grading row timing')
    batch.add_argument('stimulus', help='one row per line (documented input encoding, or a JSON object of changed '
                                        'input pins); - reads stdin')
    batch.add_argument('-o', '--output', help='write the output rows to this file instead of stdout')
    batch.add_argument('--decode', action='store_true', help='write each output row as a JSON object of output pins')
    batch.add_argument('--vcd', help='also write a VCD waveform of clk, the inputs and the sampled outputs')
    args = parser.parse_args(argv)
    payload = {'op': args.command}
    if hasattr(args, 'session'):
        payload['session'] = args.session
    try:
        if args.command == 'run':
            replay(args)
            return 0
        if args.command == 'open':
            pins = {} if args.pins is None else read_pins(args.pins)
            if args.zeros:
                pins = dict({name: 0 for name in request(op='info')['interface']['inputs']}, **pins)
            elif args.pins is None:
                raise ValueError('give every input in PINS (a JSON object) or add --zeros to start unnamed inputs at 0')
            payload['initial_pins'] = pins
        elif args.command == 'close-all':
            payload['op'] = 'close_all'
        elif args.command == 'set':
            payload.update(op='drive', pins=read_pins(args.pins))
        elif args.command == 'cancel':
            payload['token'] = args.token
        elif args.command == 'events':
            payload['events'] = json.loads(read_control(args.events))
            if args.output:
                request_file(args.output, **payload)
                return 0
        elif args.command == 'advance':
            payload['fs'] = time_fs(args.value, args.unit)
        print(json.dumps(request(**payload)))
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
