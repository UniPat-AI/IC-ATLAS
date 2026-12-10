#!/usr/bin/env python3
"""probe: command-line client for the reference probe. See /app/OBSERVE.md."""
import argparse
from contextlib import ExitStack
import json
import os
import shutil
import sys
import tempfile
sys.path.insert(0,os.path.dirname(os.path.realpath(__file__)))
import chipprobe
EXAMPLE=chipprobe.stimulus(chipprobe.FIXED_CONFIGURATION,[chipprobe.encode_row(chipprobe.FIXED_CONFIGURATION)])

def main():
    parser=argparse.ArgumentParser(prog='probe',description=__doc__)
    sub=parser.add_subparsers(dest='cmd',required=True)
    sub.add_parser('info',help='service limits and status')
    sub.add_parser('example',help='print a neutral single-row encoding example')
    run=sub.add_parser('run',help='replay a streamed stimulus file on a fresh instance')
    run.add_argument('stimulus',help='stimulus file, or - for stdin')
    run.add_argument('-o','--output')
    run.add_argument('--decode',action='store_true')
    run.add_argument('--vcd',help='write a VCD of the same public pin samples')
    run.add_argument('--wait',type=float,default=0.0,help='optional seconds to retry busy admission')
    for name in ('open','sessions','close_all','cancel'):
        sub.add_parser(name)
    for name in ('read','close'):
        command=sub.add_parser(name);command.add_argument('session')
    step=sub.add_parser('step',help='stream complete rows into the current session')
    step.add_argument('session');step.add_argument('stimulus');step.add_argument('-o','--output')
    args=parser.parse_args()
    try:
        if args.cmd=='info':
            print(json.dumps(chipprobe.info(),indent=1,sort_keys=True));return 0
        if args.cmd=='example':
            sys.stdout.write(EXAMPLE);return 0
        if args.cmd=='open':
            print(chipprobe.open_session());return 0
        if args.cmd=='sessions':
            print(json.dumps(chipprobe.sessions(),sort_keys=True));return 0
        if args.cmd in ('close_all','cancel'):
            operation=chipprobe.close_all if args.cmd=='close_all' else chipprobe.cancel
            print(json.dumps({'closed':operation()}));return 0
        if args.cmd in ('read','close'):
            operation=chipprobe.read_session if args.cmd=='read' else chipprobe.close_session
            print(json.dumps(operation(args.session),sort_keys=True));return 0
        with ExitStack() as stack:
            if args.stimulus=='-':
                source=stack.enter_context(tempfile.TemporaryFile(mode='w+b'))
                shutil.copyfileobj(sys.stdin.buffer,source,length=65536);source.seek(0)
            else:
                source=stack.enter_context(open(args.stimulus,'rb'))
            formatted=args.cmd=='run' and (args.decode or args.vcd)
            if args.output:
                target=stack.enter_context(open(args.output,'w+b'))
            elif formatted:
                target=stack.enter_context(tempfile.TemporaryFile(mode='w+b'))
            else:
                target=sys.stdout.buffer
            if args.cmd=='step':
                chipprobe.step_source(args.session,source,target.write)
            else:
                chipprobe.run_source(source,target.write,args.wait)
            target.flush()
            if formatted:
                if args.vcd:
                    source.seek(0);target.seek(0)
                    chipprobe.write_vcd_stream(source,target,args.vcd)
                if args.decode:
                    target.seek(0)
                    for index,row in enumerate(target):
                        print(index,json.dumps(chipprobe.decode_row(chipprobe.FIXED_CONFIGURATION,row.decode('ascii'))))
                elif not args.output:
                    target.seek(0);shutil.copyfileobj(target,sys.stdout.buffer,length=65536)
        return 0
    except (chipprobe.ProbeError,OSError,ValueError) as error:
        print(f'probe: {error}',file=sys.stderr);return 1

if __name__=='__main__':
    raise SystemExit(main())
