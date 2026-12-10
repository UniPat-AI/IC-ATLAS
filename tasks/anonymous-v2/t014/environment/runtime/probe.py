#!/usr/bin/env python3
"""Set reference pins, advance simulation time, and read public outputs; or replay whole stimulus files."""
import argparse
import contextlib
import json
import os
import re
import sys
import tempfile

from chipprobe import MAX_REQUEST_BYTES, TIME_UNITS, RunError, decode_row, encode_row, request, row_pins, run_file, time_fs, write_vcd

CANONICAL_ROW = re.compile(r'(?:0|[1-9][0-9]*)(?: (?:0|[1-9][0-9]*))*')


def stimulus_rows(source, interface):
    """Stimulus rows from all serialized input fields in decimal, or a JSON object of input pins that changes the
    previous row (every input is 0 before the first row). Blank lines and # comments are skipped."""
    inputs = row_pins(interface)[0]
    current = {name: 0 for name in inputs}
    def bounded_lines():
        # Comments/blank bulk lines have no byte quota. Keep only a bounded
        # fragment until their first non-whitespace character is known.
        maximum_decimal = sum(len(str((1 << interface['inputs'][n])-1)) for n in inputs)+len(inputs)-1
        kind, parts, raw_bytes = None, [], 0
        pending, pending_size, content_size = '', 0, 0
        def decimal_piece(piece):
            nonlocal pending, pending_size, content_size
            body = piece.rstrip()
            if body:
                if content_size+pending_size+len(body)>maximum_decimal:
                    raise ValueError('decimal input row exceeds its public field widths or spacing')
                if pending_size:parts.append(pending)
                parts.append(body);content_size+=pending_size+len(body)
                pending=piece[len(body):];pending_size=len(pending)
                if pending_size>maximum_decimal:pending=''
            else:
                pending_size+=len(piece)
                pending=(pending+piece) if pending_size<=maximum_decimal else ''
        while True:
            fragment=source.readline(65536)
            if not fragment:
                if raw_bytes:
                    if kind=='json' and raw_bytes+1>MAX_REQUEST_BYTES:
                        raise ValueError('one JSON control record exceeds 16777216 bytes including newline')
                    yield ''.join(parts) if kind in ('json','decimal') else ''
                return
            ended=fragment.endswith('\n');raw_bytes+=len(fragment.encode('utf-8'))
            piece=fragment[:-1] if ended else fragment
            if kind is None:
                body=piece.lstrip()
                if body:
                    if body.startswith('#'):kind='skip'
                    elif body.startswith('{'):kind='json';parts.append(body)
                    else:kind='decimal';decimal_piece(body)
            elif kind=='json':parts.append(piece)
            elif kind=='decimal':decimal_piece(piece)
            if kind=='json' and raw_bytes+(0 if ended else 1)>MAX_REQUEST_BYTES:
                raise ValueError('one JSON control record exceeds 16777216 bytes including newline')
            if ended:
                yield ''.join(parts) if kind in ('json','decimal') else ''
                kind,parts,raw_bytes=None,[],0
                pending,pending_size,content_size='',0,0
    for number, line in enumerate(bounded_lines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        try:
            if line.startswith('{'):
                pins = json.loads(line)
                if not isinstance(pins, dict):
                    raise ValueError('expected a JSON object of input pins')
                row = encode_row(dict(current, **pins), interface)
            else:
                if not CANONICAL_ROW.fullmatch(line):
                    raise ValueError('expected "%s" as decimal integers separated by one space, without leading zeros'
                                     % ' '.join(inputs).upper())
                row = encode_row(decode_row(line, 'inputs', interface), interface)
            current = decode_row(row, 'inputs', interface)
            yield row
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
        if not os.path.getsize(stimulus):
            raise ValueError('the stimulus has no rows')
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
                write_vcd(args.vcd, (r.rstrip('\n') for r in inputs), (r.rstrip('\n') for r in sampled), interface)
        if failure is not None:
            raise failure


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('info')
    commands.add_parser('open')
    setter = commands.add_parser('set', allow_abbrev=False)
    setter.add_argument('session')
    setter.add_argument('pins', help='JSON object, or - for stdin')
    advance = commands.add_parser('advance', allow_abbrev=False)
    advance.add_argument('session')
    advance.add_argument('value', type=int)
    advance.add_argument('--unit', choices=TIME_UNITS, required=True)
    for command in ('read', 'close'):
        commands.add_parser(command).add_argument('session')
    commands.add_parser('sessions', help="list this task's open sessions (token, simulation time, idle seconds)")
    commands.add_parser('close-all', help="close every open session of this task's reference service")
    batch = commands.add_parser('run', allow_abbrev=False,
                                help='replay a stimulus file on a fresh reference model in the grading row timing')
    batch.add_argument('stimulus', help='one row per line (unsigned decimal fields in interface order, or a JSON object of changed pins); - for stdin')
    batch.add_argument('-o', '--output', help='write the output rows to this file instead of stdout')
    batch.add_argument('--decode', action='store_true', help='write each output row as a JSON object of output pins')
    batch.add_argument('--vcd', help='also write a VCD waveform of clk, the inputs and the sampled outputs')
    args = parser.parse_args(argv)
    payload = {'op': args.command.replace('-', '_')}
    if hasattr(args, 'session'):
        payload['session'] = args.session
    try:
        if args.command == 'run':
            replay(args)
            return 0
        if args.command == 'set':
            encoded = sys.stdin.read(MAX_REQUEST_BYTES+1) if args.pins == '-' else args.pins
            if len(encoded.encode('utf-8'))>MAX_REQUEST_BYTES:
                raise ValueError('request line exceeds 16777216 bytes')
            pins = json.loads(encoded)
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
