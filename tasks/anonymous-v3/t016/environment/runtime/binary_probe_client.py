#!/usr/bin/env python3
"""Set pins, advance time, stream events, or replay a pin file on a fresh reference."""
import argparse
import contextlib
import json
import os
import shutil
import sys
import tempfile

from chipprobe import (TIME_UNITS, ReferenceBusy, cancel, iter_events, request,
                       run, time_fs, write_vcd_file)
from pin_transport import CHUNK_BYTES, MAX_REQUEST_BYTES


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    for name in ('info', 'sessions', 'runs'):
        commands.add_parser(name)
    commands.add_parser('cancel', help='cancel a listed session or run and reap its model').add_argument('token')
    opened = commands.add_parser('open')
    opened.add_argument('pins', help='complete input JSON object, or - for stdin')
    setter = commands.add_parser('set')
    setter.add_argument('session')
    setter.add_argument('pins', help='input changes as JSON object, or - for stdin')
    advanced = commands.add_parser('advance')
    advanced.add_argument('session')
    advanced.add_argument('value', type=int)
    advanced.add_argument('--unit', choices=TIME_UNITS, required=True)
    for name in ('read', 'close'):
        commands.add_parser(name).add_argument('session')
    events = commands.add_parser('events', help='stream JSONL events on one persistent session')
    events.add_argument('session')
    events.add_argument('input', nargs='?', default='-', help='JSONL event file, or - for stdin')
    batch = commands.add_parser('run', description='Replay a pin-event stream on a fresh reference; see /app/OBSERVE.md.')
    batch.add_argument('stimulus', help='pin-event file; - for stdin')
    batch.add_argument('-o', '--output', help='write transition rows here instead of stdout')
    batch.add_argument('--trace', help='also write the same transition rows to this file')
    batch.add_argument('--vcd', help='also stream-convert the same trace to a port-level VCD')
    batch.add_argument('--wait', type=float, default=None, metavar='VALUE',
                       help='0 returns busy immediately; otherwise wait without a deadline')
    args = parser.parse_args()
    try:
        if args.command == 'run':
            return batch_run(args)
        if args.command == 'events':
            with contextlib.ExitStack() as stack:
                source = sys.stdin if args.input == '-' else stack.enter_context(open(args.input))
                for sample in iter_events(args.session, json_events(source)):
                    print(json.dumps(sample), flush=True)
            return 0
        if args.command == 'cancel':
            print(json.dumps(cancel(args.token)))
            return 0
        payload = dict(op=args.command)
        if hasattr(args, 'session'):
            payload['session'] = args.session
        if args.command in ('open', 'set'):
            raw = sys.stdin.read(MAX_REQUEST_BYTES + 1) if args.pins == '-' else args.pins
            if len(raw.encode()) > MAX_REQUEST_BYTES:
                raise ValueError('request exceeds 16777216 bytes')
            pins = json.loads(raw)
            if not isinstance(pins, dict):
                raise ValueError('pins must be a JSON object')
            if args.command == 'open':
                payload['initial_pins'] = pins
            else:
                payload.update(op='drive', pins=pins)
        elif args.command == 'advance':
            payload['fs'] = time_fs(args.value, args.unit)
        print(json.dumps(request(**payload)))
        return 0
    except KeyboardInterrupt:
        print('interrupted; the active operation was disconnected', file=sys.stderr)
        return 130
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1


def json_events(source):
    while True:
        line = source.readline(MAX_REQUEST_BYTES + 1)
        if not line:
            return
        if len(line.encode()) > MAX_REQUEST_BYTES:
            raise ValueError('one event exceeds the 16777216-byte control request representation')
        if not line.strip():
            raise ValueError('JSONL events require one object per line')
        yield json.loads(line)


class Tee:
    def __init__(self, sinks):
        self.sinks = sinks
    def write(self, block):
        for sink in self.sinks:
            view = memoryview(block)
            while view:
                count = sink.write(view)
                if count is None:
                    break
                if count <= 0:
                    raise OSError('trace output made no progress')
                view = view[count:]
        return len(block)


def batch_run(args):
    if args.wait is not None and args.wait < 0:
        raise ValueError('wait must be nonnegative')
    partials = []
    with tempfile.TemporaryDirectory(prefix='probe-run-', dir=os.environ.get('PROBE_SPOOL_DIR', '/tmp')) as work, \
            contextlib.ExitStack() as stack:
        stimulus_path = args.stimulus
        if stimulus_path == '-':
            stimulus_path = os.path.join(work, 'input')
            with open(stimulus_path, 'wb') as target:
                shutil.copyfileobj(sys.stdin.buffer, target, length=CHUNK_BYTES)
        source = stack.enter_context(open(stimulus_path, 'rb'))
        sinks = []
        trace_path = None
        for path in dict.fromkeys(p for p in (args.output, args.trace) if p is not None):
            partial = path + '.partial'
            sinks.append(stack.enter_context(open(partial, 'wb', buffering=0)))
            partials.append((partial, path))
            trace_path = partial
        if args.output is None:
            sinks.insert(0, sys.stdout.buffer)
        if args.vcd and trace_path is None:
            trace_path = os.path.join(work, 'trace')
            sinks.append(stack.enter_context(open(trace_path, 'wb')))
        result = run(source, trace=Tee(sinks), wait_sec=args.wait)
        for sink in sinks:
            sink.flush()
        if args.vcd:
            write_vcd_file(trace_path, args.vcd, stimulus_path)
        stack.close()
        for partial, path in partials:
            os.replace(partial, path)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
