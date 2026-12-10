#!/usr/bin/env python3
"""Set reference pins, advance time and read outputs; or replay a whole stimulus file."""
import argparse
import json
import sys
import tempfile

from chipprobe import (TIME_UNITS, RunError, decode_row, encode_drive, encode_read, request,
                       run_lines, source_lines, time_fs, write_vcd, REQUEST_LIMIT)


def stimulus_rows(source, interface):
    """Native stimulus rows from text lines: native "D ..."/"R ..." rows are passed through; JSON
    objects {"op": "drive", "time_fs": T, "pins": {...}} change the listed inputs of the previous
    drive (the first drive lists every input) and {"op": "read", "time_fs": T} samples outputs.
    Blank lines and # comments are skipped."""
    current = None
    last_drive = None  # latest native drive row, decoded only if a JSON drive row follows it
    for number, raw in enumerate(source, 1):
        line = raw.decode('utf-8', errors='replace').strip() if isinstance(raw, bytes) else raw.strip()
        if not line or line.startswith('#'):
            continue
        try:
            if line.startswith('{'):
                item = json.loads(line)
                if not isinstance(item, dict) or item.get('op') not in ('drive', 'read') or \
                        set(item) - {'op', 'time_fs', 'pins'}:
                    raise ValueError('expected {"op": "drive"|"read", "time_fs": T[, "pins": {...}]}')
                if item['op'] == 'read':
                    yield encode_read(item.get('time_fs'))
                    continue
                pins = item.get('pins', {})
                if not isinstance(pins, dict):
                    raise ValueError('pins must be a JSON object')
                if last_drive is not None:
                    current, last_drive = decode_row(last_drive, interface)[2], None
                current = dict(current or {}, **pins)
                yield encode_drive(item.get('time_fs'), current, interface)
            else:
                if line[:2] not in ('D ', 'R ', 'D\t', 'R\t'):
                    raise ValueError('a row is "D TIME_FS BITS...", "R TIME_FS" or a JSON object')
                if line[0] == 'D':
                    last_drive = line
                yield line
        except (ValueError, TypeError) as error:
            raise ValueError('stimulus line %d: %s' % (number, error)) from None


def replay(args):
    interface = request(op='info')['interface']
    # These are private disk spools; memory holds one input/output row at a time.
    with tempfile.TemporaryFile(prefix='probe-vcd-input-') as inputs, tempfile.TemporaryFile(prefix='probe-vcd-output-') as samples:
        def rows():
            for row in stimulus_rows(source_lines(args.stimulus),interface):
                if args.vcd:
                    inputs.write(row.encode('ascii')+b'\n')
                yield row
        sink = open(args.output,'wb') if args.output else sys.stdout.buffer
        failure = None
        def deliver(line):
            if args.vcd:
                samples.write(line)
            if args.decode:
                op,stamp,values = decode_row(line.decode('ascii'),interface)
                sink.write((json.dumps(dict(time_fs=stamp,outputs=values))+'\n').encode())
            else:
                sink.write(line)
        try:
            run_lines(rows(),deliver,wait=args.wait)
        except RunError as error:
            failure = error
        finally:
            if args.output:
                sink.close()
            else:
                sink.flush()
        if args.vcd:
            inputs.seek(0)
            samples.seek(0)
            write_vcd(args.vcd,inputs,samples,interface)
        if failure is not None:
            raise failure


def main(argv=None):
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
    commands.add_parser('sessions', help='list open sessions (token, opened_at, idle_sec, time_fs)')
    commands.add_parser('close-all', help='close all sessions and cancel all batch runs')
    commands.add_parser('runs', help='list active batch runs and recovery tokens')
    commands.add_parser('cancel', help='cancel a batch run').add_argument('run')
    batch = commands.add_parser('run', allow_abbrev=False,
                                help='replay a stimulus file on a fresh reference model, like one scored case')
    batch.add_argument('stimulus', help='stimulus rows (see OBSERVE.md); - for stdin; gzip is accepted')
    batch.add_argument('-o', '--output', help='write the output rows to this file instead of stdout')
    batch.add_argument('--decode', action='store_true', help='print each output row as JSON with named pins')
    batch.add_argument('--vcd', help='also write a VCD waveform of the inputs and sampled outputs')
    batch.add_argument('--wait', type=float, default=0,
                       help='optional seconds to retry while the shared chip instance is busy (default 0)')
    args = parser.parse_args(argv)
    payload = {'op': args.command.replace('-', '_')}
    if hasattr(args, 'run'):
        payload['run'] = args.run
    if hasattr(args, 'session'):
        payload['session'] = args.session
    try:
        if args.command == 'run':
            replay(args)
            return 0
        if args.command in ('open','set'):
            raw = sys.stdin.buffer.read(REQUEST_LIMIT+1) if args.pins == '-' else args.pins.encode()
            if len(raw)>REQUEST_LIMIT:
                raise ValueError('request exceeds %d bytes'%REQUEST_LIMIT)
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
    except (ValueError, RuntimeError, OSError) as error:
        print(str(error), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
