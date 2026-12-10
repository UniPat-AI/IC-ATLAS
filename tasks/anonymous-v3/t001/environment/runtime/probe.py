#!/usr/bin/env python3
"""Query the hidden reference: pin/time sessions, and stateless batch runs in grading row timing."""
import argparse
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile

from chipprobe import TIME_UNITS, CONTROL_MAX_BYTES, VCDWriter, _source_lines, close_all, decode_row, iter_events, iter_stimulus, request, run_lines, sessions, time_fs


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('info')
    opener = commands.add_parser('open', allow_abbrev=False,
                                 help='open a session; every input needs a value fitting its public width')
    opener.add_argument('pins', help='JSON object with every input (clk included); binary-word fields also accept full-width 01xz words; or - for stdin')
    commands.add_parser('sessions', help='list open sessions with their idle time')
    commands.add_parser('close-all', help='close every open session (recovery after a crashed script)')
    setter = commands.add_parser('set', allow_abbrev=False)
    setter.add_argument('session')
    setter.add_argument('pins', help='JSON object, or - for stdin')
    advance = commands.add_parser('advance', allow_abbrev=False)
    advance.add_argument('session')
    advance.add_argument('value', type=int)
    advance.add_argument('--unit', choices=TIME_UNITS, required=True)
    for command in ('read', 'close'):
        commands.add_parser(command).add_argument('session')
    runner = commands.add_parser('run', allow_abbrev=False,
                                 help='replay a stimulus file on a fresh reference in grading row timing')
    runner.add_argument('stimulus', help='stimulus file, or - for stdin')
    runner.add_argument('-o', '--output', help='write output rows here instead of stdout')
    runner.add_argument('--decode', action='store_true', help='print one JSON object per row instead of raw rows')
    runner.add_argument('--vcd', help='also write a VCD waveform of inputs and outputs')
    event_runner = commands.add_parser('events', help='stream JSONL drive/advance/read events on one existing session')
    event_runner.add_argument('session')
    event_runner.add_argument('events', help='JSONL event file, or - for stdin')
    event_runner.add_argument('-o', '--output')
    args = parser.parse_args(argv)
    try:
        if args.command == 'run':
            with contextlib.ExitStack() as stack:
                source = sys.stdin if args.stimulus == '-' else stack.enter_context(open(args.stimulus))
                output = stack.enter_context(open(args.output, 'w')) if args.output else sys.stdout
                rows = iter_stimulus(source)
                writer = None
                if args.vcd:
                    directory = stack.enter_context(tempfile.TemporaryDirectory(prefix='probe-vcd-', dir=os.environ.get('TMPDIR', '/scratch')))
                    path = Path(directory) / 'input.rows'
                    saved = stack.enter_context(path.open('w', encoding='ascii'))
                    paired_rows = stack.enter_context(path.open('r', encoding='ascii'))
                    original = rows
                    def cached():
                        try:
                            for row in original:
                                saved.write(row + '\n')
                                yield row
                        finally:
                            saved.flush()
                    rows = cached()
                    writer = VCDWriter(args.vcd)
                    stack.callback(writer.close)
                observations = run_lines(rows)
                try:
                    for i, line in enumerate(observations):
                        output.write((json.dumps({'row': i, **decode_row(line)}) if args.decode else line) + '\n')
                        if writer is not None:
                            row = paired_rows.readline()
                            if not row:
                                raise RuntimeError('VCD input spool ended early')
                            writer.sample(row, line)
                finally:
                    observations.close()
            return 0
        if args.command == 'events':
            with contextlib.ExitStack() as stack:
                source = sys.stdin if args.events == '-' else stack.enter_context(open(args.events))
                output = stack.enter_context(open(args.output, 'w')) if args.output else sys.stdout
                def events():
                    for raw in _source_lines(source):
                        text = raw.strip()
                        if text and not text.startswith('#'):
                            yield json.loads(text)
                observations = iter_events(args.session, events())
                try:
                    for snapshot in observations:
                        output.write(json.dumps(snapshot) + '\n')
                finally:
                    observations.close()
            return 0
        if args.command == 'sessions':
            print(json.dumps(sessions()))
            return 0
        if args.command == 'close-all':
            print(json.dumps(close_all()))
            return 0
        payload = {'op': args.command}
        if hasattr(args, 'session'):
            payload['session'] = args.session
        if args.command in ('set', 'open'):
            text = sys.stdin.read(CONTROL_MAX_BYTES + 1) if args.pins == '-' else args.pins
            if len(text.encode()) > CONTROL_MAX_BYTES:
                raise ValueError('control request exceeds 16777216 bytes')
            pins = json.loads(text)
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
