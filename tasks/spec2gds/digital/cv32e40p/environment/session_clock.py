"""Root-only agent interval recorder, also copied into each task image."""

import argparse
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import time

ROOT = Path('/var/lib/ic_atlas/agent_session')


def read_clock():
    result = subprocess.run(['/usr/local/bin/ic_atlas_stamp', '--clock'],
                            check=True, text=True, capture_output=True)
    clock = json.loads(result.stdout)
    for key in ('cpu_ns', 'mono_ns'):
        if type(clock.get(key)) is not int or clock[key] < 0:
            raise ValueError('invalid trusted clock')
    return clock


def process(pid):
    path = Path('/proc') / str(pid)
    fields = (path / 'stat').read_text().rsplit(')', 1)[1].split()
    return {'pid': int(pid), 'start': int(fields[19]),
            'ppid': int(fields[1]), 'uid': path.stat().st_uid, 'state': fields[0]}


def processes():
    result = []
    for path in Path('/proc').iterdir():
        if path.name.isdigit():
            try:
                result.append(process(path.name))
            except (OSError, ValueError, IndexError):
                pass
    return result


def read_record(name):
    path = ROOT / name
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0
            or info.st_mode & 0o022 or info.st_size > 65536):
        raise ValueError('untrusted session record')
    return json.loads(path.read_text())


def write_once(name, record):
    data = (json.dumps(record, sort_keys=True) + '\n').encode()
    fd = os.open(str(ROOT / name), os.O_CREAT | os.O_EXCL | os.O_WRONLY
                 | os.O_NOFOLLOW, 0o444)
    with os.fdopen(fd, 'wb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def start(trial_id, cpus):
    ROOT.mkdir(mode=0o755)
    # Only the pre-existing container keepalive may survive agent termination.
    keep = [p for p in processes() if p['pid'] == 1 or p['ppid'] == 1]
    record = {'schema_version': 1, 'trial_id': trial_id, 'allocated_cpus': cpus,
              'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
              'keepalive': keep, 'start': read_clock()}
    write_once('start.json', record)
    return record


def finish(reason):
    record = read_record('start.json')
    if (ROOT / 'end.json').exists():
        raise ValueError('agent interval already sealed')
    keep = {(p['pid'], p['start']) for p in record['keepalive']}
    # Stop this trial's unprivileged work before taking the terminal CPU sample.
    # Runtime cleanup is charged; hidden evaluation has not started.
    for _ in range(50):
        remaining = [p for p in processes() if p['uid'] == 2000 and p['state'] != 'Z'
                     and (p['pid'], p['start']) not in keep]
        if not remaining:
            break
        for item in remaining:
            try:
                if process(item['pid'])['start'] == item['start']:
                    os.kill(item['pid'], signal.SIGKILL)
            except ProcessLookupError:
                pass
        time.sleep(0.02)
    else:
        raise RuntimeError('agent processes did not quiesce')
    record.update(end=read_clock(), reason=reason, state='complete')
    if record['end']['cpu_ns'] < record['start']['cpu_ns']:
        raise ValueError('CPU clock reversed')
    write_once('end.json', record)
    return record


def read_end(trial_id, reason):
    start_record = read_record('start.json')
    record = read_record('end.json')
    if (type(start_record) is not dict or type(record) is not dict
            or set(record) != set(start_record) | {'end', 'reason', 'state'}
            or any(record.get(key) != value for key, value in start_record.items())
            or type(start_record.get('schema_version')) is not int or start_record['schema_version'] != 1
            or type(start_record.get('allocated_cpus')) is not int or start_record['allocated_cpus'] < 1
            or type(start_record.get('start')) is not dict or type(record.get('end')) is not dict
            or start_record.get('trial_id') != trial_id
            or record.get('reason') != reason or record.get('state') != 'complete'
            or start_record.get('boot_id') != Path('/proc/sys/kernel/random/boot_id').read_text().strip()):
        raise ValueError('sealed interval does not match this trial and termination')
    for key in ('cpu_ns', 'mono_ns'):
        first, last = start_record.get('start', {}).get(key), record.get('end', {}).get(key)
        if type(first) is not int or type(last) is not int or not 0 <= first <= last:
            raise ValueError('invalid sealed interval clock')
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('start', 'end', 'read-end', 'status'))
    parser.add_argument('--trial-id')
    parser.add_argument('--cpus', type=int)
    parser.add_argument('--reason', choices=('finished', 'failed', 'cancelled'))
    args = parser.parse_args()
    if args.action == 'status':
        record = read_record('start.json')
        cpu_ns = read_clock()['cpu_ns'] - record['start']['cpu_ns']
        if cpu_ns < 0:
            raise ValueError('CPU clock reversed')
        print('work clock: %.1f CPU-s used; no CPU cutoff; trajectory ends at agent termination'
              % (cpu_ns / 1e9))
        return
    if os.getuid() != 0 or os.geteuid() != 0:
        raise PermissionError('only the trusted runner may seal agent time')
    if args.action == 'start':
        if not args.trial_id or not args.cpus or args.cpus < 1:
            parser.error('start requires trial identity and positive CPU allocation')
        result = start(args.trial_id, args.cpus)
    elif args.action == 'read-end':
        if not args.trial_id or not args.reason:
            parser.error('read-end requires trial identity and termination reason')
        result = read_end(args.trial_id, args.reason)
    else:
        if not args.reason:
            parser.error('end requires termination reason')
        result = finish(args.reason)
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
