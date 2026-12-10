"""Resource budget for native independent case replay."""
import os
from pathlib import Path

DECLARED_CPUS=8
DECLARED_MEMORY_MB=8192
CASE_PEAK_MB=512
MEMORY_SHARE=0.5

def _read(path):
    try:
        return Path(path).read_text().split()
    except OSError:
        return None

def cgroup_cpus():
    """CPU quota of this container (cgroup v2 cpu.max or v1 cfs quota/period), or None when unlimited/unknown."""
    fields = _read('/sys/fs/cgroup/cpu.max')
    if fields and len(fields) == 2 and fields[0] != 'max':
        return int(fields[0]) / int(fields[1])
    quota, period = _read('/sys/fs/cgroup/cpu/cpu.cfs_quota_us'), _read('/sys/fs/cgroup/cpu/cpu.cfs_period_us')
    if quota and period and int(quota[0]) > 0:
        return int(quota[0]) / int(period[0])
    return None

def cgroup_memory_mb():
    """Memory limit of this container (cgroup v2 memory.max or v1 memory.limit_in_bytes), or None."""
    for path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        fields = _read(path)
        if fields and fields[0].isdigit() and int(fields[0]) < 1 << 60:
            return int(fields[0]) // (1024 * 1024)
    return None

def replay_workers():
    """min(declared CPUs, CPUs this process may use, cgroup CPU quota, memory share / peak memory of one case)."""
    cpus = min(DECLARED_CPUS, len(os.sched_getaffinity(0)))
    quota = cgroup_cpus()
    if quota is not None:
        cpus = min(cpus, max(1, int(quota)))
    memory = min(DECLARED_MEMORY_MB, cgroup_memory_mb() or DECLARED_MEMORY_MB)
    return max(1, min(cpus, int(memory * MEMORY_SHARE) // CASE_PEAK_MB))
