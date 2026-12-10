"""Filesystem boundary for HDL tools, including unprivileged check-submission.

Linux Landlock is inherited across exec and by tool children. Candidate files can only be opened inside their
snapshot; the compiler installation and OS loader are the other read-only inputs. Yosys's own dependency record
then verifies that source/data reads belong to the package. No procfs descriptors or private grader files are
readable by the frontend. Writes are bounded separately by the tool runner's file-size limit.
"""
import json
import hashlib
import stat
import os
from pathlib import Path
import shutil
import sys

CHILD = r'''
import ctypes,json,os,sys,resource
libc=ctypes.CDLL(None,use_errno=True)
class Ruleset(ctypes.Structure): _fields_=[('handled_access_fs',ctypes.c_uint64)]
class PathBeneath(ctypes.Structure):
 _pack_=1
 _fields_=[('allowed_access',ctypes.c_uint64),('parent_fd',ctypes.c_int32)]
def call(number,*args):
 value=libc.syscall(number,*args)
 if value<0: raise OSError(ctypes.get_errno(),'filesystem sandbox setup failed')
 return value
policy=json.loads(sys.argv[1]); self_cmdline_rule=None
mask=(1<<0)|(1<<2)|(1<<3) # execute, read_file, read_dir
rules=Ruleset(mask)
fd=call(444,ctypes.byref(rules),ctypes.sizeof(rules),0)
try:
 for name in policy['allowed']:
  if not os.path.exists(name): continue
  target=os.open(name,os.O_PATH|os.O_CLOEXEC)
  try:
   access=mask if os.path.isdir(name) else (1<<0)|(1<<2)
   rule=PathBeneath(access,target)
   call(445,fd,1,ctypes.byref(rule),0)
  finally: os.close(target)
 if policy.get('trusted_self_cmdline'):
  target=os.open('/proc/self/cmdline',os.O_PATH|os.O_CLOEXEC)
  try:
   info=os.fstat(target);rule=PathBeneath(1<<2,target) # exact current-PID regular file; read_file only
   call(445,fd,1,ctypes.byref(rule),0)
   self_cmdline_rule={'pid':os.getpid(),'inode':info.st_ino,'device':info.st_dev,'access':'read_file_only','path':'/proc/self/cmdline','trusted_wrapper':policy['trusted_self_cmdline']}
  finally:os.close(target)
 if libc.prctl(38,1,0,0,0): raise OSError(ctypes.get_errno(),'no_new_privs failed')
 call(446,fd,0)
finally: os.close(fd)
os.environ['TMPDIR']='.' # Same cwd inode; works after UID change through restricted ancestors.
fd=int(os.environ.pop('CHIP_HEADROOM_AUDIT_FD'))
r={'phase':'after_landlock_before_exec','pid':os.getpid(),'uid':os.getuid(),'rlimit_as':list(resource.getrlimit(resource.RLIMIT_AS)),'rlimit_cpu':list(resource.getrlimit(resource.RLIMIT_CPU)),'rlimit_fsize':list(resource.getrlimit(resource.RLIMIT_FSIZE)),'affinity':sorted(os.sched_getaffinity(0))}
r['self_cmdline_inode_rule']=self_cmdline_rule
os.write(fd,(json.dumps(r)+'\n').encode());os.close(fd)
if any(r[k]!=[-1,-1] for k in ['rlimit_as','rlimit_cpu','rlimit_fsize']):raise RuntimeError('inherited taskhardlimit aftersandbox')
os.execvp(sys.argv[2],sys.argv[2:])
'''

TRUSTED_CMDLINE_WRAPPER_SHA256='46972f0b5623d9c8b986160c79509e59cc40b4c559fbb9710102755536a4722d'
def trusted_self_cmdline_wrapper(command,cwd):
    # A fixed root-owned compiler packager needs real kernel argv. Never grant
    # this to arbitrary Python, candidate paths, writable parents or symlinks.
    if not command or Path(command[0]).resolve()!=Path(sys.executable).resolve():return None
    index=1
    while index<len(command) and command[index] in ('-I','-B','-S','-u'):index+=1
    if index>=len(command) or not isinstance(command[index],str) or command[index].startswith('-'):return None
    path=Path(command[index])
    if not path.is_absolute() or path.is_symlink() or path.resolve()!=path:return None
    try:
        info=path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid!=0 or info.st_nlink!=1 or info.st_mode&0o7022:return None
        for parent in path.parents:
            state=parent.stat()
            if state.st_uid!=0:return None
            if state.st_mode&0o022 and not(parent==Path('/tmp') and state.st_mode&stat.S_ISVTX):return None
        with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
        if digest!=TRUSTED_CMDLINE_WRAPPER_SHA256:return None
        return {'path':str(path),'sha256':digest,'uid':info.st_uid,'mode':oct(info.st_mode&0o777),'protected_root_owned_path':True}
    except OSError:return None

def sandbox_command(command, cwd):
    root = Path(cwd).resolve()
    # Popen chdir(cwd) precedes credentials. '.' names exactly the same package
    # inode even when an ancestor is not traversable after the UID switch.
    allowed = ['/opt/resource-tools','.',str(root), str(root.parent / 'synth.ys'), str(root.parent / 'normalized.v'), '/usr', '/lib', '/lib64', '/bin', '/sbin',
               '/dev/null', '/dev/urandom']
    for name in ('yosys', 'yosys-abc', 'abc', 'iverilog','sv2v'):
        executable = shutil.which(name)
        if executable:
            # Bundled toolchain wrappers locate their own libexec/lib/share siblings.
            allowed.append(str(Path(executable).resolve().parent.parent))
    executable=Path(command[0]).resolve()
    allowed.append(str(executable.parent.parent))
    for arg in command[1:]:
        if isinstance(arg,str) and arg.startswith('/') and Path(arg).is_file(): allowed.extend([arg,str(Path(arg).parent)])
    # Only the fixed script is a trusted input in its parent; siblings (including test data) stay inaccessible.
    policy={'allowed':allowed,'trusted_self_cmdline':trusted_self_cmdline_wrapper(command,cwd)}
    return [sys.executable, '-I', '-B', '-S', '-c', CHILD, json.dumps(policy), *command]

