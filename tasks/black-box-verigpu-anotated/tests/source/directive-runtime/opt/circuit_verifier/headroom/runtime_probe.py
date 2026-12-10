"""Validate inherited container resources immediately before exec; change no limits."""
import json,os,resource,sys
from pathlib import Path

def read(path):
    try:return Path(path).read_text().strip()
    except OSError:return None

def cpus(value):
    result=set()
    for span in (value or '').split(','):
        if not span:continue
        parts=span.split('-');result.update(range(int(parts[0]),int(parts[-1])+1))
    return sorted(result)

def inspect_resources(expected_cpus, expected_memory_mb):
    cgtext=read('/proc/self/cgroup');relative=next((line.split(':',2)[2] for line in (cgtext or '').splitlines() if line.startswith('0::')),None)
    errors=[];limits={};root=Path('/sys/fs/cgroup')
    if relative is None:errors.append('cgroupv2 authority unavailable');path=root
    else:
        path=root/relative.lstrip('/')
        if not path.is_dir():path=root  # Namespaced mount already starts at this container.
    leaf=path
    while path.is_relative_to(root):
        for name in ['memory.max','memory.high','memory.current','memory.peak','cpu.max','cpuset.cpus.effective']:
            value=read(path/name)
            if value is not None:limits[str(path/name)]=value
        if path==root:break
        path=path.parent
    memories=[int(value) for name,value in limits.items() if name.endswith('memory.max') and value!='max']
    quotas=[int(value.split()[0])/int(value.split()[1]) for name,value in limits.items() if name.endswith('cpu.max') and value.split()[0]!='max']
    memory_limit=min(memories) if memories else None;cpu_limit=min(quotas) if quotas else None
    affinity=sorted(os.sched_getaffinity(0));effective=cpus(read(leaf/'cpuset.cpus.effective'))
    if memory_limit is None:errors.append('finite container memory limit required')
    if not effective or not set(affinity)<=set(effective) :errors.append('inherited affinity lies outside the container cpuset')
    aslim=list(resource.getrlimit(resource.RLIMIT_AS));cpulim=list(resource.getrlimit(resource.RLIMIT_CPU))
    if aslim!=[-1,-1]:errors.append('unexpected per-process RLIMIT_AS')
    if cpulim!=[-1,-1]:errors.append('unexpected per-process RLIMIT_CPU')
    return {'cgroup':{'proc_self_cgroup':cgtext,'limits':limits},'effective_cpu_quota':cpu_limit,'effective_memory_limit_bytes':memory_limit,'container_memory_current_path':str(leaf/'memory.current'),'container_memory_peak_path':str(leaf/'memory.peak'),'affinity':affinity,'container_effective_cpus':effective,'rlimit_as':aslim,'rlimit_cpu':cpulim,'restriction_errors':errors,'declared_container_cpus':expected_cpus,'declared_container_memory_mb':expected_memory_mb,'container_allocation_verified':not errors}

if __name__=='__main__':
    out=Path(sys.argv[1]);expected_cpus=int(os.environ['CHIP_ALLOCATED_CPUS']);expected_memory=int(os.environ['CHIP_ALLOCATED_MEMORY_MB'])
    result=inspect_resources(expected_cpus,expected_memory)
    result.update(pid=os.getpid(),thread_environment={k:os.environ.get(k) for k in ['YOSYS_MAX_THREADS','OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','GOMAXPROCS']},argv=sys.argv[2:])
    out.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
    if result['restriction_errors']:raise RuntimeError('; '.join(result['restriction_errors']))
    os.execvpe(sys.argv[2],sys.argv[2:],os.environ)
