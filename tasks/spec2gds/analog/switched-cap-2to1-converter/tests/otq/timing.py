from pathlib import Path
import stat
from common import read_json

def read_agent_interval(root=Path('/var/lib/ic_atlas/agent_session')):
    root = Path(root)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError('untrusted agent interval directory')
    records = []
    for name in ('start.json', 'end.json'):
        path = root / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted agent interval file')
        records.append(read_json(path))
    start, end = records
    if (not isinstance(start, dict) or not isinstance(end, dict)
            or end.get('schema_version') != 1 or end.get('state') != 'complete'
            or not isinstance(end.get('trial_id'), str) or not end['trial_id']
            or type(end.get('allocated_cpus')) is not int or end['allocated_cpus'] <= 0
            or end.get('reason') not in ('finished', 'failed', 'cancelled')
            or {k: v for k, v in end.items() if k not in ('end', 'reason', 'state')} != start):
        raise ValueError('incomplete or inconsistent agent interval')
    for boundary in ('start', 'end'):
        clock = end.get(boundary)
        if not isinstance(clock, dict) or any(type(clock.get(k)) is not int or clock[k] < 0
                                              for k in ('cpu_ns', 'mono_ns')):
            raise ValueError('invalid agent boundary clock')
    cpu = end['end']['cpu_ns'] - end['start']['cpu_ns']
    wall = end['end']['mono_ns'] - end['start']['mono_ns']
    if cpu <= 0 or wall <= 0:
        raise ValueError('empty or reversed agent interval')
    return dict(end, total_cpu_ns=cpu, wall_elapsed_ns=wall,
                allocated_core_time_ns=wall * end['allocated_cpus'])
