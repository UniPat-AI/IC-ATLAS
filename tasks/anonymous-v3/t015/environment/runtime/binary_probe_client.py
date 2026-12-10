#!/usr/bin/env python3
"""Set reference pins, advance time and read outputs; or replay a whole stimulus file in the grading timing."""
import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile

from chipprobe import (TIME_UNITS, MAX_REQUEST_BYTES, RunError, decode_sample,
                       request, run_stream, time_fs, write_vcd_stream)


def replay(args):
    with contextlib.ExitStack() as stack:
        if args.stimulus == '-':
            source = stack.enter_context(tempfile.TemporaryFile())
            shutil.copyfileobj(sys.stdin.buffer, source, length=65536)
            source.seek(0)
        else:
            source = stack.enter_context(open(args.stimulus, 'rb'))
        sink = stack.enter_context(open(args.output, 'wb')) if args.output else sys.stdout.buffer
        retained = stack.enter_context(tempfile.TemporaryFile()) if args.vcd else None
        def deliver(block):
            if retained is not None:
                retained.write(block)
            if args.decode:
                for line in block.decode('ascii').splitlines():
                    sink.write((json.dumps(decode_sample(line)) + '\n').encode())
            else:
                sink.write(block)
            sink.flush()
        failure = None
        try:
            run_stream(source, os.fstat(source.fileno()).st_size, deliver)
        except RunError as error:
            failure = error
        if retained is not None:
            source.seek(0)
            retained.seek(0)
            write_vcd_stream(args.vcd, source, retained)
        if failure is not None:
            raise failure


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
    commands.add_parser('sessions', help='list open sessions (token, simulated time, age, idle seconds)')
    commands.add_parser('close-all', help='close every open session of this task')
    batch = commands.add_parser('run', allow_abbrev=False,
                                help='replay a stimulus file on a fresh reference model in the grading cycle timing')
    batch.add_argument('stimulus', help='rows "RST INPUT0 INPUT1 INPUT2_L INPUT3_L INPUT2_H INPUT3_H" (decimal RST, hex words); - for stdin')
    batch.add_argument('-o', '--output', help='write the sample lines to this file instead of stdout')
    batch.add_argument('--decode', action='store_true', help='write each sample as a JSON object instead')
    batch.add_argument('--vcd', help='also write a VCD waveform of the inputs and sampled outputs')
    args = parser.parse_args()
    payload = {'op': args.command.replace('-', '_')}
    if hasattr(args, 'session'):
        payload['session'] = args.session
    try:
        if args.command == 'run':
            replay(args)
            return 0
        if args.command in ('open','set'):
            text = sys.stdin.buffer.read(MAX_REQUEST_BYTES + 1) if args.pins == '-' else args.pins.encode()
            if len(text) > MAX_REQUEST_BYTES:
                raise ValueError('control request exceeds 16 MiB')
            pins = json.loads(text)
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
