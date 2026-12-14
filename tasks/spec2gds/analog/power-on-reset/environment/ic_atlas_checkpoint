#!/usr/bin/python3 -I
"""Register GDS without running or disclosing official evaluation."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

ROOT = Path('/logs/agent/checkpoint_inputs')
LEDGER = Path('/var/lib/ic_atlas/stamps.jsonl')
SESSION = Path('/var/lib/ic_atlas/agent_session')
PATTERN = re.compile(r'/logs/agent/checkpoint_inputs/iter_([0-9]{3,})/layout[.]gds\Z')
STAMP = '/usr/local/bin/ic_atlas_stamp'


def entries():
    return [row for row in map(json.loads, LEDGER.read_text().splitlines())
            if PATTERN.fullmatch(row['path'])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--note', default='')
    parser.add_argument('--status', action='store_true')
    args = parser.parse_args()
    limits = json.loads(Path('/etc/ic_atlas/agent_limits.json').read_text())
    if (limits['trajectory_axis'] != 'agent_cpu_end_v1'
            or limits['work_budget_enabled'] is not False or limits['work_slot_cpu_s'] != 0):
        raise ValueError('inconsistent CPU-end policy')
    if len(args.note) > 16384:
        parser.error('note exceeds 16384 characters')
    start = json.loads((SESSION / 'start.json').read_text())
    if (SESSION / 'end.json').exists():
        raise ValueError('agent interval has ended')
    now = json.loads(subprocess.check_output([STAMP, '--clock'], text=True))
    elapsed = now['cpu_ns'] - start['start']['cpu_ns']
    if elapsed < 0:
        raise ValueError('CPU clock reversed')
    if args.status:
        print(json.dumps(dict(used=len(entries()), budget=limits['budget_n'],
            actual_cpu_ns=elapsed, cpu_cutoff=False, trajectory_axis='agent_cpu_end_v1')))
        return
    ROOT.mkdir(parents=True, exist_ok=True)
    with (ROOT.parent / '.checkpoint.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = entries()
        if len(rows) >= limits['budget_n']:
            raise ValueError('checkpoint count exhausted')
        used = {int(PATTERN.fullmatch(row['path'])[1]) for row in rows}
        iteration = next(i for i in range(limits['budget_n']) if i not in used)
        fd = os.open('/app/layout.gds', os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            if not stat.S_ISREG(before.st_mode) or before.st_uid != 2000 or before.st_nlink != 1 or before.st_size <= 0:
                raise ValueError('submit a nonempty, agent-owned regular GDS')
            archived = sum(path.stat().st_size for path in ROOT.glob('iter_*/layout.gds'))
            if archived + before.st_size > limits['storage_bytes']:
                raise ValueError('checkpoint storage limit exceeded')
            directory = ROOT / f'iter_{iteration:03d}'
            directory.mkdir(exist_ok=False)
            target = directory / 'layout.gds'
            digest = hashlib.sha256()
            with target.open('xb') as output:
                while block := os.read(fd, 1 << 20):
                    output.write(block)
                    digest.update(block)
                output.flush()
                os.fsync(output.fileno())
            after = os.fstat(fd)
            if any(getattr(before, key) != getattr(after, key)
                   for key in ('st_size', 'st_mtime_ns', 'st_ctime_ns')):
                raise ValueError('GDS changed while archiving')
        finally:
            os.close(fd)
        stamp = json.loads(subprocess.check_output([STAMP, str(target)], text=True))
        if stamp['sha256'] != digest.hexdigest() or stamp['size'] != before.st_size:
            raise ValueError('root stamp differs from copied GDS')
        print(json.dumps(dict(iter=iteration, stamp_seq=stamp['seq'],
            work_cpu_ns=stamp['cpu_ns'] - start['start']['cpu_ns'],
            artifact_sha256=stamp['sha256'], evaluation_status='PENDING_HIDDEN_EVALUATION')))


if __name__ == '__main__':
    main()
