                                                                            

import argparse
import hashlib
import json
import os
from pathlib import Path
import pwd
import shutil
import signal
import stat
import subprocess
import time

STATE = Path('/var/lib/ic_atlas/runner')
CLOCK = Path('/etc/ic_atlas/session_clock.py')
RUNTIME_CONFIG = Path('/etc/ic_atlas/runtime_config.json')
STAMP = Path('/usr/local/bin/ic_atlas_stamp')
AGENT_UID = 2000


def require_root():
    if os.getuid() != 0 or os.geteuid() != 0:
        raise PermissionError('IC-Atlas lifecycle operations require real and effective root')


def checked_directory(path, private=False):
    path = Path(path)
    entry = path.lstat()
    if (not stat.S_ISDIR(entry.st_mode) or entry.st_uid != 0
            or entry.st_mode & 0o022 or (private and entry.st_mode & 0o077)):
        raise RuntimeError('untrusted directory: ' + str(path))
    return path


def safe_file(path, maximum=1024 * 1024):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        entry = os.fstat(stream.fileno())
        if (not stat.S_ISREG(entry.st_mode) or entry.st_uid != 0
                or entry.st_mode & 0o022 or entry.st_size > maximum):
            raise RuntimeError('untrusted regular file: ' + str(path))
        return stream.read()


def digest(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as stream:
        entry = os.fstat(stream.fileno())
        if (not stat.S_ISREG(entry.st_mode) or entry.st_uid != 0 or entry.st_mode & 0o022):
            raise RuntimeError('untrusted digest input: ' + str(path))
        value = hashlib.sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            value.update(chunk)
        return value.hexdigest()


def read_state(name):
    checked_directory(STATE, private=True)
    return json.loads(safe_file(STATE / name))


def once(name, value):
    fd = os.open(STATE / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'w') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


def clear_directory(path, preserve=()):
    path = checked_directory(path, private=True)
                                                                                 
    for child in path.iterdir():
        mode = child.lstat().st_mode
        if child.name in preserve:
            safe_file(child, maximum=1024 * 1024 * 1024)
            if child.lstat().st_nlink != 1:
                raise RuntimeError('verifier log has multiple hardlinks')
            continue
        if stat.S_ISDIR(mode):
            shutil.rmtree(child)
        else:
            child.unlink()


def private_directory(path):
    path = Path(path)
    if path.exists() or path.is_symlink():
        if not stat.S_ISDIR(path.lstat().st_mode):
            raise RuntimeError('directory replaced by symlink or special file: ' + str(path))
    else:
        path.mkdir(mode=0o700)
    os.chown(path, 0, 0, follow_symlinks=False)
    path.chmod(0o700)
    checked_directory(path, private=True)
    return path


def agent_processes():
    result = []
    for path in Path('/proc').iterdir():
        if not path.name.isdigit():
            continue
        try:
            fields = {}
            for line in (path / 'status').read_text().splitlines():
                key, _, value = line.partition(':')
                fields[key] = value.strip()
            uids = [int(value) for value in fields['Uid'].split()]
            if AGENT_UID not in uids or fields['State'].startswith('Z'):
                continue
            suffix = (path / 'stat').read_text().rsplit(')', 1)[1].split()
            result.append({'pid': int(path.name), 'start': int(suffix[19]), 'uids': uids})
        except (FileNotFoundError, ProcessLookupError):
            continue
    return result


def quiesce():
                                                                              
    STAMP.chmod(0o700)
    stopped = set()
    for _ in range(100):
        remaining = agent_processes()
        if not remaining:
            return sorted(stopped)
        for item in remaining:
            pid = item['pid']
            try:
                suffix = (Path('/proc') / str(pid) / 'stat').read_text().rsplit(')', 1)[1].split()
                if int(suffix[19]) == item['start']:
                    os.kill(pid, signal.SIGKILL)
                    stopped.add(pid)
            except (ProcessLookupError, FileNotFoundError):
                pass
        time.sleep(0.02)
    raise RuntimeError('agent processes failed to quiesce; official tests remain hidden')


def immutable_tree(root):
    root = Path(root)
    if not stat.S_ISDIR(root.lstat().st_mode):
        raise RuntimeError('submission root is not a directory: ' + str(root))
    os.chown(root, 0, 0, follow_symlinks=False)
    root.chmod(stat.S_IMODE(root.stat().st_mode) & ~0o022)
    for directory, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            path = Path(directory) / name
            entry = path.lstat()
            os.chown(path, 0, 0, follow_symlinks=False)
            if not stat.S_ISLNK(entry.st_mode):
                os.chmod(path, stat.S_IMODE(entry.st_mode) & ~0o022)


def manifest(root):
    root = checked_directory(root, private=True)
    records = {}
    for directory, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            path = Path(directory) / name
            entry = path.lstat()
            if (entry.st_uid != 0 or entry.st_mode & 0o022
                    or not (stat.S_ISREG(entry.st_mode) or stat.S_ISDIR(entry.st_mode))):
                raise RuntimeError('untrusted uploaded test entry: ' + str(path))
        for name in files:
            path = Path(directory) / name
            records[str(path.relative_to(root))] = digest(path)
    return records


def call_clock(*args):
    safe_file(CLOCK)
    response = subprocess.run(['/usr/bin/python3', '-I', str(CLOCK), *args],
                              check=True, text=True, capture_output=True,
                              env={'PATH': '/usr/local/bin:/usr/bin:/bin'}, timeout=20)
    return json.loads(response.stdout)


def initialize(trial_id, cpus, manifest_file):
    checked_directory('/etc/ic_atlas')
    checked_directory('/var/lib/ic_atlas')
    checked_directory('/logs')
    if pwd.getpwnam('ic_atlas').pw_uid != AGENT_UID:
        raise RuntimeError('incorrect agent account')
    if agent_processes():
        raise RuntimeError('agent-owned process exists before the trusted start')
    if Path('/solution').exists() or Path('/solution').is_symlink():
        raise RuntimeError('solution must not exist inside the solving container')
    if Path('/tests').exists() and any(Path('/tests').iterdir()):
        raise RuntimeError('official tests must be absent before the agent phase')
    tests = private_directory('/tests')
    private_directory('/logs/verifier')
    clear_directory('/logs/verifier')
    STATE.mkdir(mode=0o700)
    expected = json.loads(safe_file(manifest_file))
    if not isinstance(expected, dict) or not expected:
        raise RuntimeError('empty official test manifest')
    for name, sha in expected.items():
        if (not isinstance(name, str) or Path(name).is_absolute() or '..' in Path(name).parts
                or not isinstance(sha, str) or len(sha) != 64):
            raise RuntimeError('invalid official test manifest')
    once('preflight.json', {'schema': 'ic-atlas-runner-preflight-v1',
                           'trial_id': trial_id, 'allocated_cpus': cpus,
                           'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                           'guard_sha256': digest(__file__), 'clock_sha256': digest(CLOCK),
                           'runtime_config_sha256': digest(RUNTIME_CONFIG),
                           'expected_tests': expected})
    return {'state': 'initialized', 'test_directory_mode': oct(tests.stat().st_mode & 0o777)}


def start():
    record = read_state('preflight.json')
    if (digest(__file__) != record['guard_sha256'] or digest(CLOCK) != record['clock_sha256']
            or digest(RUNTIME_CONFIG) != record['runtime_config_sha256']):
        raise RuntimeError('trusted recorder or guard changed')
    checked_directory('/tests', private=True)
    checked_directory('/logs/verifier', private=True)
    if any(Path('/tests').iterdir()) or agent_processes():
        raise RuntimeError('agent start boundary is not clean')
    clock = call_clock('start', '--trial-id', record['trial_id'], '--cpus', str(record['allocated_cpus']))
    once('started.json', {'trial_id': record['trial_id'], 'clock_start_sha256':
                         digest('/var/lib/ic_atlas/agent_session/start.json')})
    return clock


def prepare(reason):
    preflight = read_state('preflight.json')
    started = read_state('started.json')
    if started['trial_id'] != preflight['trial_id']:
        raise RuntimeError('runner trial identity mismatch')
    if digest('/var/lib/ic_atlas/agent_session/start.json') != started['clock_start_sha256']:
        raise RuntimeError('session start changed')
    stopped = quiesce()
    clock = call_clock('end', '--reason', reason)
    if clock.get('state') != 'complete' or clock.get('trial_id') != preflight['trial_id']:
        raise RuntimeError('invalid terminal CPU record')
    immutable_tree('/logs/agent')
    immutable_tree('/app')
    private_directory('/tests')
    clear_directory('/tests')
    private_directory('/logs/verifier')
    clear_directory('/logs/verifier')
    once('sealed.json', {'schema': 'ic-atlas-runner-sealed-v1',
                        'trial_id': preflight['trial_id'], 'stopped_agent_pids': stopped,
                        'clock_end_sha256': digest('/var/lib/ic_atlas/agent_session/end.json')})
    return {'state': 'sealed-before-test-upload', 'stopped_agent_pids': stopped,
            'clock': clock}


def check_seal():
    record = read_state('preflight.json')
    seal = read_state('sealed.json')
    if (record['trial_id'] != seal['trial_id']
            or record['boot_id'] != Path('/proc/sys/kernel/random/boot_id').read_text().strip()
            or seal['clock_end_sha256'] != digest('/var/lib/ic_atlas/agent_session/end.json')
            or record['guard_sha256'] != digest(__file__)
            or record['clock_sha256'] != digest(CLOCK)
            or record['runtime_config_sha256'] != digest(RUNTIME_CONFIG)):
        raise RuntimeError('invalid trusted launcher seal')
    if agent_processes():
        raise RuntimeError('agent process exists after the terminal boundary')
    checked_directory('/tests', private=True)
    checked_directory('/logs/verifier', private=True)
    return record


def uploaded():
                                                                            
                                                                                 
    private_directory('/logs/verifier')
    preflight = check_seal()
                                                                              
                                                                               
    immutable_tree('/tests')
    clear_directory('/logs/verifier')
    actual = manifest('/tests')
    if actual != preflight['expected_tests']:
        raise RuntimeError('uploaded official tests do not match the host manifest')
    record = {'trial_id': preflight['trial_id'], 'tests': actual}
    if (STATE / 'uploaded.json').exists():
        if read_state('uploaded.json') != record:
            raise RuntimeError('retry attempted to replace the verified test payload')
    else:
        once('uploaded.json', record)
    return {'state': 'official-tests-uploaded-after-seal', 'test_files': len(actual)}


def begin_grading():
    preflight = check_seal()
    uploaded_record = read_state('uploaded.json')
    if (uploaded_record['trial_id'] != preflight['trial_id']
            or uploaded_record['tests'] != preflight['expected_tests']
            or manifest('/tests') != preflight['expected_tests']):
        raise RuntimeError('official test payload changed before grading')
                                                                                
                                                                                 
                                                                            
    clear_directory('/logs/verifier', preserve=('test-stdout.txt',))
    return {'state': 'grading-admitted', 'trial_id': preflight['trial_id']}


def export_logs(uid, gid):
    check_seal()
    root = Path('/logs/verifier')
    for directory, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            path = Path(directory) / name
            entry = path.lstat()
            if not (stat.S_ISREG(entry.st_mode) or stat.S_ISDIR(entry.st_mode)):
                raise RuntimeError('unexpected special file in verifier output')
            os.chown(path, uid, gid, follow_symlinks=False)
    os.chown(root, uid, gid, follow_symlinks=False)
    return {'state': 'verifier-output-exported', 'host_uid': uid, 'host_gid': gid}


def reference_log():
    read_state('started.json')
    if (STATE / 'sealed.json').exists():
        raise RuntimeError('reference execution is already closed')
    checked_directory('/logs')
    parent = Path('/logs/agent').lstat()
    if not stat.S_ISDIR(parent.st_mode):
        raise RuntimeError('untrusted reference log path')
    directory = os.open('/logs/agent', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fd = os.open('oracle.txt', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                     0o644, dir_fd=directory)
        try:
            entry = os.fstat(fd)
            if not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1:
                raise RuntimeError('untrusted reference log path')
            os.fchown(fd, AGENT_UID, AGENT_UID)
            os.fchmod(fd, 0o644)
        finally:
            os.close(fd)
    finally:
        os.close(directory)
    return {'state': 'reference-log-writable-by-agent'}


def main():
    require_root()
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('initialize', 'start', 'prepare', 'uploaded', 'begin-grading', 'export-logs', 'reference-log'))
    parser.add_argument('--trial-id')
    parser.add_argument('--cpus', type=int)
    parser.add_argument('--manifest')
    parser.add_argument('--reason', choices=('finished', 'failed', 'cancelled'), default='finished')
    parser.add_argument('--host-uid', type=int)
    parser.add_argument('--host-gid', type=int)
    args = parser.parse_args()
    if args.action == 'initialize':
        if not args.trial_id or not args.cpus or args.cpus < 1 or not args.manifest:
            parser.error('initialize requires a trial identity, positive CPUs and a manifest')
        result = initialize(args.trial_id, args.cpus, args.manifest)
    elif args.action == 'prepare':
        result = prepare(args.reason)
    elif args.action == 'export-logs':
        if args.host_uid is None or args.host_gid is None or min(args.host_uid, args.host_gid) < 0:
            parser.error('export requires nonnegative host UID and GID')
        result = export_logs(args.host_uid, args.host_gid)
    else:
        result = {'start': start, 'uploaded': uploaded, 'begin-grading': begin_grading,
                  'reference-log': reference_log}[args.action]()
    print(json.dumps(result, sort_keys=True))


if __name__ == '__main__':
    main()
