"""Assemble the payload of a black-box verifier image from its inputs, by content hash, and verify it against its pinned build plan.

usage: python3 -I -B assemble.py PLAN.tsv DEST POOL [POOL ...]

PLAN.tsv lists every payload entry of the original image (path, type d/f/l, mode, uid, gid, size, sha256 | link target).
The payload is everything outside the Ubuntu system tree (plus a few task paths inside it, e.g. /run/pilot or files in /tmp);
the plan's roots are its entries whose parent is not itself in the plan. Each regular file is copied from the first pool that
holds identical bytes: the task's tests/ files, public downloads unpacked in earlier build stages, and our own small files.
The build fails if any file has no source. Entries under a root that the plan does not list are removed. Finally every root
is compared with the plan (paths, types, modes, owners, sizes, sha256, link targets) and DEST may hold no other top-level
entry outside the system tree; any difference fails the build."""
import hashlib, os, shutil, stat, sys

SYSTEM = {'usr', 'etc', 'var', 'bin', 'sbin', 'lib', 'lib32', 'lib64', 'libx32', 'boot', 'root', 'run', 'srv', 'mnt', 'media',
          'home', 'dev', 'proc', 'sys', 'tmp', 'cpb-mnt', '.dockerenv'}
plan_path, dest, pools = sys.argv[1], sys.argv[2], sys.argv[3:]
plan = {}
for line in open(plan_path):
    if line.strip():
        p, t, mode, uid, gid, size, x = line.rstrip('\n').split('\t')
        plan[p] = (t, int(mode, 8), int(uid), int(gid), int(size), x)
roots = sorted(p for p in plan if os.path.dirname(p) not in plan)


def sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()


def kind(st):
    return 'l' if stat.S_ISLNK(st.st_mode) else 'd' if stat.S_ISDIR(st.st_mode) else 'f' if stat.S_ISREG(st.st_mode) else 'o'


def entries(root):
    """Yield (relpath, lstat) for root and everything below it (no symlink following)."""
    q = os.path.join(dest, root)
    if not os.path.lexists(q): return
    stack = [q]
    while stack:
        cur = stack.pop(); st = os.lstat(cur)
        yield os.path.relpath(cur, dest), st
        if stat.S_ISDIR(st.st_mode): stack += [os.path.join(cur, n) for n in os.listdir(cur)]


# 1. inputs by content
need = {}
for p, (t, mode, uid, gid, size, x) in plan.items():
    if t == 'f': need.setdefault(x, size)
sizes = set(need.values()); src = {}
for pool in pools:
    for dp, dn, fn in os.walk(pool):
        dn.sort()
        for f in sorted(fn):
            q = os.path.join(dp, f); st = os.lstat(q)
            if stat.S_ISREG(st.st_mode) and st.st_size in sizes:
                h = sha256(q)
                if h in need and h not in src: src[h] = q
missing = sorted(p for p, e in plan.items() if e[0] == 'f' and e[5] not in src)
if missing: sys.exit('assemble: no input holds these %d files:\n  ' % len(missing) + '\n  '.join(missing[:200]))

# 2. under each root, remove what the plan does not list (or lists with another type); links are always recreated
for root in roots:
    for rel, st in sorted(entries(root), key=lambda e: -len(e[0])):
        e = plan.get(rel); k = kind(st)
        if e is None or e[0] != k or k == 'l':
            q = os.path.join(dest, rel)
            if not os.path.lexists(q): continue
            shutil.rmtree(q) if k == 'd' else os.unlink(q)

# 3. create, then owners and modes (deepest first, so read-only directories are closed last)
for p in sorted(plan):
    t, mode, uid, gid, size, x = plan[p]; q = os.path.join(dest, p)
    if t == 'd': os.makedirs(q, exist_ok=True)
    elif t == 'f':
        if os.path.lexists(q): os.unlink(q)
        shutil.copyfile(src[x], q)
    elif t == 'l': os.symlink(x, q)
    else: sys.exit('assemble: unsupported type %s for %s' % (t, p))
for p in sorted(plan, reverse=True):
    t, mode, uid, gid, size, x = plan[p]; q = os.path.join(dest, p)
    os.lchown(q, uid, gid)
    if t != 'l': os.chmod(q, mode)

# 4. verify
got = {}
for root in roots:
    for rel, st in entries(root):
        k = kind(st); q = os.path.join(dest, rel)
        got[rel] = (k, 0o777 if k == 'l' else st.st_mode & 0o7777, st.st_uid, st.st_gid, st.st_size if k == 'f' else 0,
                    os.readlink(q) if k == 'l' else sha256(q) if k == 'f' else '-')
exp = {p: (t, 0o777 if t == 'l' else mode, uid, gid, size if t == 'f' else 0, '-' if t == 'd' else x)
       for p, (t, mode, uid, gid, size, x) in plan.items()}
bad = sorted(k for k in set(exp) | set(got) if exp.get(k) != got.get(k))
stray = sorted(n for n in os.listdir(dest) if n not in SYSTEM and n not in roots)
if bad or stray:
    sys.exit('assemble: payload differs from plan:\n  ' + '\n  '.join(
        ['%s want=%s got=%s' % (k, exp.get(k), got.get(k)) for k in bad[:50]] + ['unexpected top-level entry /' + n for n in stray]))
print('assemble: %d payload entries under %d roots from %d pools, all match the plan' % (len(plan), len(roots), len(pools)))
