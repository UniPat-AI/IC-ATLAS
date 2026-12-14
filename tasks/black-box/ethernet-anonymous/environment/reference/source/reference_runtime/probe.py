#!/usr/bin/env python3
"""Set reference pins, advance simulation time, and read public outputs; or replay whole stimulus files."""
import argparse
import contextlib
import json
import os
import sys
import tempfile

from chipprobe import (REQUEST_LIMIT, TIME_UNITS, RunError, decode_inputs, decode_row, encode_row, request, row_pins, run_file,
                       time_fs, write_vcd)


def control_json(argument):
    raw = sys.stdin.buffer.read(REQUEST_LIMIT + 1) if argument == '-' else argument.encode()
    if len(raw) > REQUEST_LIMIT:
        raise ValueError('control request exceeds 16777216 bytes')
    return json.loads(raw)


from row_stream import stimulus_rows


def replay(args):
    interface = request(op='info')['interface']
    with tempfile.TemporaryDirectory(prefix='probe-run-') as work:
        stimulus, outputs = os.path.join(work, 'stimulus.txt'), os.path.join(work, 'outputs.txt')
        source = sys.stdin if args.stimulus == '-' else open(args.stimulus)
        with source, open(stimulus, 'w') as sink:
            rows = 0
            for row in stimulus_rows(source, interface):
                sink.write(row + '\n')
                rows += 1
        if not rows:
            raise ValueError('the stimulus has no rows')
        failure = None
        try:
            run_file(stimulus, outputs, interface=interface)
        except RunError as error:
            failure = error  # still deliver the rows sampled before the failure
        with open(outputs) as produced, (open(args.output, 'w') if args.output else contextlib.nullcontext(sys.stdout)) as sink:
            for row in produced:
                sink.write(json.dumps(decode_row(row, interface)) + '\n' if args.decode else row)
        if args.vcd:
            with open(stimulus) as inputs, open(outputs) as sampled:
                write_vcd(args.vcd, (line.rstrip('\n') for line in inputs), (line.rstrip('\n') for line in sampled),
                          interface)
        if failure is not None:
            raise failure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False,
        epilog='Control requests: at most 16777216 bytes. Batch files, row counts, queries and experiment durations have no fixed cap. One shared chip instance; close or close-all cancels it.')
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('info')
    commands.add_parser('sessions', help='list the open sessions')
    commands.add_parser('close-all', help='close every open session')
    opened = commands.add_parser('open', allow_abbrev=False)
    opened.add_argument('pins', help='complete initial integer/01xz input JSON object, or - for stdin')
    setter = commands.add_parser('set', allow_abbrev=False)
    setter.add_argument('session')
    setter.add_argument('pins', help='JSON object, or - for stdin')
    advance = commands.add_parser('advance', allow_abbrev=False)
    advance.add_argument('session')
    advance.add_argument('value', type=int)
    advance.add_argument('--unit', choices=TIME_UNITS, required=True)
    for command in ('read', 'close'):
        commands.add_parser(command).add_argument('session')
    batch = commands.add_parser('run', allow_abbrev=False,
                                help='replay a stimulus file on a fresh reference model in the grading row timing')
    batch.add_argument('stimulus', help='one row per line (typed input fields, or JSON object of changed '
                                        'input pins); - for stdin')
    batch.add_argument('-o', '--output', help='write the output rows here instead of stdout')
    batch.add_argument('--decode', action='store_true', help='print each output row as a JSON object of output pins')
    batch.add_argument('--vcd', help='also write a VCD waveform of clk, the inputs and the sampled outputs')
    args = parser.parse_args(argv)
    payload = {'op': args.command.replace('-', '_')}
    if hasattr(args, 'session'):
        payload['session'] = args.session
    try:
        if args.command == 'run':
            replay(args)
            return 0
        if args.command == 'open':
            pins = control_json(args.pins)
            if not isinstance(pins, dict):
                raise ValueError('pins must be a JSON object')
            payload['initial_pins'] = pins
        elif args.command == 'set':
            pins = control_json(args.pins)
            if not isinstance(pins, dict):
                raise ValueError('pins must be a JSON object')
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
