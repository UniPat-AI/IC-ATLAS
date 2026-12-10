#!/usr/bin/env python3
"""Pin observation client with streaming input, trace and port VCD files."""
import argparse, contextlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import chipstim


def main():
    ap = argparse.ArgumentParser(prog='probe')
    sub = ap.add_subparsers(dest='cmd', required=True)
    sub.add_parser('info')
    sub.add_parser('list')
    c = sub.add_parser('cancel')
    c.add_argument('id')
    r = sub.add_parser('run', help='stream a fresh model; input pauses retain its state')
    r.add_argument('stimulus')
    r.add_argument('-o', '--output')
    r.add_argument('--vcd')
    r.add_argument('--decode', action='store_true')
    a = ap.parse_args()
    try:
        if a.cmd in ('info', 'list', 'cancel'):
            result = (chipstim.info() if a.cmd == 'info' else chipstim.list_runs()
                      if a.cmd == 'list' else chipstim.cancel(a.id))
            print(json.dumps(result, indent=1))
            return 1 if result.get('ok') is False else 0
        with contextlib.ExitStack() as stack:
            source = sys.stdin if a.stimulus == '-' else stack.enter_context(open(a.stimulus))
            target = sys.stdout if not a.output else stack.enter_context(open(a.output + '.part', 'w'))
            iterator = chipstim.iter_run(source, vcd=a.vcd)
            with contextlib.closing(iterator):
                for line in iterator:
                    target.write((json.dumps(chipstim.decode_line(line)) if a.decode else line) + '\n')
        if a.output:
            os.replace(a.output + '.part', a.output)
        return 0
    except KeyboardInterrupt:
        print('probe: cancelled', file=sys.stderr)
        return 130
    except (OSError, ValueError, RuntimeError) as e:
        print('probe: %s' % e, file=sys.stderr)
        return 2 if isinstance(e, ValueError) else 1


if __name__ == '__main__':
    sys.exit(main())
