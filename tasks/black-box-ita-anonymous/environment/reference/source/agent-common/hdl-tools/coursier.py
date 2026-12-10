"""Rebuild the warmed coursier cache of agent-common 20261107-r1 (/opt/hdl-tools/coursier).
Every artifact, .sha1 and .md5 file comes from Maven Central and is checked against the sha256 in maven.tsv
(cache path X <- URL; cache path .X__sha1 <- URL.sha1; .X__md5 <- URL.md5). The only exception is
chisel_2.13/maven-metadata.xml and its two checksum files: that metadata is mutable on Maven Central, so the copy
cached on 2026-11-07 is shipped in maven-snapshot/. Coursier's own bookkeeping is regenerated: an empty .X.checked
and .X__sha1.computed (the raw 20-byte SHA-1 of X) for every artifact X, plus the empty directory left by the
failed repo.scala-lang.org nightly lookup.  usage: coursier.py maven.tsv maven-snapshot/ DEST"""
import hashlib, os, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
inv, snap, dest = sys.argv[1:4]
rows = [l.split() for l in open(inv) if l.strip()]
def get(row):
    sha, rel, url = row
    out = os.path.join(dest, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    subprocess.run(['cpb-fetch', out, sha, url], check=True)
with ThreadPoolExecutor(8) as ex: list(ex.map(get, rows))
for dp, dn, fn in os.walk(snap):
    for f in fn:
        src = os.path.join(dp, f); out = os.path.join(dest, os.path.relpath(src, snap))
        os.makedirs(os.path.dirname(out), exist_ok=True); shutil.copyfile(src, out)
for dp, dn, fn in os.walk(dest):
    for f in fn:
        if f.startswith('.'): continue                      # checksum files and markers
        data = open(os.path.join(dp, f), 'rb').read()
        open(os.path.join(dp, '.' + f + '.checked'), 'wb').close()
        open(os.path.join(dp, '.' + f + '__sha1.computed'), 'wb').write(hashlib.sha1(data).digest())
os.makedirs(os.path.join(dest, 'https/repo.scala-lang.org/artifactory/maven-nightlies/org/scala-lang/scala2-sbt-bridge/2.13.18'), exist_ok=True)
for dp, dn, fn in os.walk(dest):
    os.chmod(dp, 0o755)
    for f in fn: os.chmod(os.path.join(dp, f), 0o644)
print('coursier cache:', sum(len(fn) for _, _, fn in os.walk(dest)), 'files')
