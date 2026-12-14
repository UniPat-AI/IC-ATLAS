"""Extract and verify the frozen native simulator subset; no tool execution."""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import tarfile

ROOT = Path('/opt/ppa-cad')
manifest = json.loads((ROOT / 'manifest.json').read_text())
archive = ROOT / 'runtime.tar.gz'
assert hashlib.sha256(archive.read_bytes()).hexdigest() == manifest['archive_sha256']
with tarfile.open(archive) as source:
    members = source.getmembers()
    assert len(members) == len({m.name for m in members}) == len(manifest['files'])
    for member in members:
        path = PurePosixPath(member.name)
        assert not path.is_absolute() and '..' not in path.parts and str(path) == member.name
        assert member.isreg() or member.issym() or member.isdir()
        if member.issym():
            target = PurePosixPath(member.linkname)
            assert not target.is_absolute() and '..' not in target.parts
    source.extractall(ROOT, filter='data')
archive.unlink()
for item in manifest['files']:
    path = ROOT / item['path']
    if item['sha256'] is not None:
        assert path.is_file() and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest() == item['sha256']
    elif item['type'] == '2':
        assert path.is_symlink() and os.readlink(path) == item['link']
    else:
        assert item['type'] == '5' and path.is_dir() and not path.is_symlink()
    os.utime(path, ns=(0, 0), follow_symlinks=False)
