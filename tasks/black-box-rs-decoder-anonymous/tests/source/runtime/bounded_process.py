"""Original trusted process-group runner; no hardware transformation."""
import os,signal,subprocess
TOOL_MEMORY_BYTES=6*1024**3

def _adopt_orphans():
    """Become a child subreaper (Linux PR_SET_CHILD_SUBREAPER): tool processes orphaned when a timed-out tool's
    process group is killed are reparented to this process, which reaps them, instead of to an outer supervisor."""
    try:
        import ctypes
        ctypes.CDLL(None, use_errno=True).prctl(36, 1, 0, 0, 0)
    except Exception:
        pass

def _group_members(pgid):
    members = []
    for entry in os.listdir('/proc'):
        if entry.isdigit():
            try:
                with open('/proc/%s/stat' % entry) as stream:
                    stat = stream.read()
                if int(stat[stat.rindex(')') + 2:].split()[2]) == pgid:
                    members.append(int(entry))
            except (OSError, ValueError, IndexError):
                pass
    return members

def run_bounded(command, *, cwd, uid=None, timeout, merge_output=False, memory=TOOL_MEMORY_BYTES):
    """Run one tool command in its own process group: (exit code, stdout, stderr), exit code None after a timeout.

    The command runs under an address-space limit (`memory` bytes). After a timeout the whole group is killed and
    every killed member is reaped here. A missing prlimit (OSError when starting it) propagates, and a missing tool
    makes prlimit exit 127, which the control design then shows to be a tool fault: never a verdict on the design."""
    options = {} if uid is None else {'user': uid, 'group': uid, 'extra_groups': []}
    _adopt_orphans()
    process = subprocess.Popen(['prlimit', '--as=%d' % memory] + list(command), cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                               stderr=subprocess.STDOUT if merge_output else subprocess.PIPE, start_new_session=True,
                               **options)
    try:
        output, errors = process.communicate(timeout=timeout)
        return process.returncode, output, errors or b''
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        output, errors = process.communicate()
        for pid in _group_members(process.pid):
            try:
                os.waitpid(pid, 0)
            except ChildProcessError:
                pass
        return None, output, errors or b''
