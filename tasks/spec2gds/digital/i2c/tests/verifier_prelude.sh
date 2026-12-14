if [ "$(/usr/bin/id -u)" != 0 ]; then
    echo 'IC_ATLAS_ISOLATION_ERROR=verifier_requires_root' >&2
    exit 86
fi
if ! /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin /usr/bin/python3 -I - <<'IC_ATLAS_ROOT_PRELUDE'
import os
from pathlib import Path
import shutil
import stat

parent = Path('/logs').lstat()
if not stat.S_ISDIR(parent.st_mode):
    raise RuntimeError('untrusted logs parent')
                                                                      
os.chown('/logs', 0, 0, follow_symlinks=False)
os.chmod('/logs', 0o755)
root = Path('/logs/verifier')
entry = root.lstat()
if not stat.S_ISDIR(entry.st_mode):
    raise RuntimeError('verifier log root is a symlink or special file')
os.chown(root, 0, 0, follow_symlinks=False)
root.chmod(0o700)
                                                                        
names = ['reward.txt', 'reward.json']
names.extend(path.name for path in root.iterdir() if path.name not in names)
for name in names:
    path = root / name
    try:
        entry = path.lstat()
    except FileNotFoundError:
        continue
    if (name == 'test-stdout.txt' and stat.S_ISREG(entry.st_mode)
            and entry.st_uid == 0 and not entry.st_mode & 0o022 and entry.st_nlink == 1):
        continue
    if stat.S_ISDIR(entry.st_mode):
        shutil.rmtree(path)
    else:
        path.unlink()
IC_ATLAS_ROOT_PRELUDE
then
    echo 'IC_ATLAS_ISOLATION_ERROR=unsafe_verifier_logs' >&2
    exit 86
fi
if ! /usr/bin/env -i PATH=/usr/local/bin:/usr/bin:/bin \
    /usr/bin/python3 -I /etc/ic_atlas/runner_guard.py begin-grading; then
    echo 'IC_ATLAS_ISOLATION_ERROR=trusted_launcher_preflight_required' >&2
    exit 86
fi
