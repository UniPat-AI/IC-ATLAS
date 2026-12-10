#!/usr/bin/env python3
"""Set reference pins, advance simulation time, and read public outputs; or replay whole stimulus files."""
import argparse
import contextlib
import json
import os
import sys
import tempfile

from chipprobe import (TIME_UNITS, RunError, decode_row, interface, request, run_file, stimulus_rows, time_fs,
                       write_vcd)


def replay(args):
    """Transfer input/output together, with disk-backed input for sampled VCD."""
    from chipprobe import bounded_lines, iter_run, PortVCD
    schema = interface()
    with contextlib.ExitStack() as stack:
        source = sys.stdin if args.stimulus == '-' else stack.enter_context(open(args.stimulus))
        sink = sys.stdout if not args.output else stack.enter_context(open(args.output, 'w'))
        writer = reader = spool = None
        if args.vcd:
            directory = stack.enter_context(tempfile.TemporaryDirectory(prefix='probe-stream-'))
            path = os.path.join(directory, 'inputs.rows')
            spool = stack.enter_context(open(path, 'wb', buffering=0))
            reader = stack.enter_context(open(path, 'rb'))
            writer = PortVCD(args.vcd, schema)
            stack.callback(writer.close)
        def normalized():
            for row in stimulus_rows(bounded_lines(source), schema):
                if spool is not None:
                    spool.write((row + '\n').encode('ascii'))
                yield row
        low = None
        samples = 0
        for row in iter_run(normalized()):
            sink.write(json.dumps(decode_row(row, 'outputs', schema)) + '\n' if args.decode else row + '\n')
            if writer is not None:
                if samples % 2 == 0:
                    low = row
                else:
                    input_row = reader.readline().decode('ascii')
                    if not input_row:
                        raise RuntimeError('sampled input spool ended early')
                    writer.row(samples // 2, input_row, low, row)
                    writer.stream.flush()
            samples += 1


def event_stream(args):
    from chipprobe import bounded_lines, iter_events
    with contextlib.ExitStack() as stack:
        source = sys.stdin if args.events == '-' else stack.enter_context(open(args.events))
        def events():
            for line in bounded_lines(source):
                if line.strip() and not line.lstrip().startswith('#'):
                    yield json.loads(line)
        for sample in iter_events(args.session, events()):
            print(json.dumps(sample), flush=True)


def input_json(value):
    from chipprobe import MAX_REQUEST_BYTES
    if value != '-':
        raw = value.encode('utf-8')
    else:
        raw = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1)
    if len(raw) > MAX_REQUEST_BYTES:
        raise ValueError('control JSON exceeds 16777216 bytes')
    return json.loads(raw)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('info')
    opener = commands.add_parser('open', allow_abbrev=False)
    opener.add_argument('pins', help='JSON object giving every input an initial fitting integer or full-width 0/1/x/z value, or - for stdin')
    setter = commands.add_parser('set', allow_abbrev=False)
    setter.add_argument('session')
    setter.add_argument('pins', help='JSON object, or - for stdin')
    advance = commands.add_parser('advance', allow_abbrev=False)
    advance.add_argument('session')
    advance.add_argument('value', type=int)
    advance.add_argument('--unit', choices=TIME_UNITS, required=True)
    for command in ('read', 'close', 'cancel'):
        commands.add_parser(command).add_argument('session')
    commands.add_parser('sessions', help='list sessions and pending cleanup (token, age, idle time, simulation time)')
    commands.add_parser('close-all', help='close sessions and retry pending cleanup; active batch runs continue')
    batch = commands.add_parser('run', allow_abbrev=False,
                                help='replay a stimulus file on a fresh reference model in the grading row timing')
    batch.add_argument('stimulus', help='one row per line (one host40 hex word, or a complete {"host": {...}} JSON object); - reads standard input')
    batch.add_argument('-o', '--output', help='write the output rows to this file instead of standard output')
    batch.add_argument('--decode', action='store_true', help='write each output row as a JSON object of output pins')
    batch.add_argument('--vcd', help='also write a VCD waveform of the clock, inputs and sampled outputs')
    events = commands.add_parser('events', allow_abbrev=False, help='stream ordered JSONL events on an existing session')
    events.add_argument('session')
    events.add_argument('events', help='JSONL event file, or - for standard input')
    args = parser.parse_args(argv)
    payload = {'op': args.command.replace('-', '_')}
    if hasattr(args, 'session'):
        payload['session'] = args.session
    try:
        if args.command == 'run':
            replay(args)
            return 0
        if args.command == 'events':
            event_stream(args)
            return 0
        if args.command in ('set', 'open'):
            pins = input_json(args.pins)
            if not isinstance(pins, dict):
                raise ValueError('pins must be a JSON object')
            if args.command == 'set':
                payload.update(op='drive', pins=pins)
            else:
                payload['initial_pins'] = pins
        elif args.command == 'advance':
            payload['fs'] = time_fs(args.value, args.unit)
        print(json.dumps(request(**payload)))
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
