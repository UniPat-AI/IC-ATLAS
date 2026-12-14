"""Assemble /opt/chip of agent-common 20261107-r1 from its inputs, by content hash.
plan.tsv lists every entry of the original tree (path, type, mode, size, sha256 or link target). Each regular file is
taken from the first input pool holding identical bytes; the build fails if any file has no source, and the finished
tree is verified against the plan (paths, types, modes, sizes, sha256, link targets).
usage: assemble.py plan.tsv DEST POOL [POOL ...]"""
import hashlib, os, shutil, stat, sys
plan_path, dest, pools = sys.argv[1], sys.argv[2], sys.argv[3:]
plan = [l.rstrip('\n').split('\t') for l in open(plan_path) if l.strip()]
def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
need = {x: int(size) for path, t, mode, size, x in plan if t == 'f'}
sizes = set(need.values()); src = {}
for pool in pools:
    for dp, dn, fn in os.walk(pool):
        for f in fn:
            p = os.path.join(dp, f); st = os.lstat(p)
            if stat.S_ISREG(st.st_mode) and st.st_size in sizes:
                h = sha256(p)
                if h in need and h not in src: src[h] = p
missing = sorted(path for path, t, mode, size, x in plan if t == 'f' and x not in src)
if missing: sys.exit('assemble: no input holds these files:\n  ' + '\n  '.join(missing))
for path, t, mode, size, x in sorted(plan):
    p = os.path.join(dest, path)
    if t == 'd': os.makedirs(p, exist_ok=True)
    elif t == 'f': shutil.copyfile(src[x], p)
    elif t == 'l': os.symlink(x, p)
    else: sys.exit('assemble: unsupported type ' + t)
for path, t, mode, size, x in sorted(plan, reverse=True):
    if t != 'l': os.chmod(os.path.join(dest, path), int(mode, 8))
root = min(path for path, *_ in plan)
want = {path: (t, mode, x) for path, t, mode, size, x in plan}
got = {}
for dp, dn, fn in os.walk(os.path.join(dest, root)):
    for n in [''] + dn + fn:
        p = os.path.join(dp, n) if n else dp
        st = os.lstat(p); rel = os.path.relpath(p, dest)
        if stat.S_ISLNK(st.st_mode): got[rel] = ('l', '0o777', os.readlink(p))
        elif stat.S_ISDIR(st.st_mode): got[rel] = ('d', oct(st.st_mode & 0o7777), '-')
        else: got[rel] = ('f', oct(st.st_mode & 0o7777), sha256(p))
bad = sorted(k for k in set(want) | set(got) if want.get(k) != got.get(k))
if bad: sys.exit('assemble: tree differs from plan:\n  ' + '\n  '.join(bad[:50]))
print('assemble: %d entries, all match the plan' % len(plan))
