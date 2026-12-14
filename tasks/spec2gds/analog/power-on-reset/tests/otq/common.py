"""Bounded artifacts and strict records for the CPU-end analog task version."""
import hashlib
import json
import os
from pathlib import Path
import stat


class ArtifactError(ValueError):
    """A missing, changed or disallowed submission, not a storage failure."""


def loads(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError('duplicate JSON key: ' + key)
            result[key] = value
        return result
    def invalid(value):
        raise ValueError('nonfinite JSON value: ' + value)
    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid)


def read_json(path):
    path = Path(path)
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > 32 << 20:
        raise ValueError('not a bounded regular JSON file: ' + str(path))
    return loads(path.read_text())


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name('.' + path.name + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def trusted_directory(path):
    path = Path(path)
    for parent in [*reversed(path.parents), path]:
        info = parent.lstat()
        if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted directory: ' + str(parent))


def regular_copy(source, destination, *, expected=None, limit=20 * 1024**3):
    source, destination = Path(source), Path(destination)
    if any(parent.is_symlink() for parent in [*source.parents, source]):
        raise ArtifactError('symlink in submitted path')
    try:
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except (FileNotFoundError, NotADirectoryError) as error:
        raise ArtifactError('submitted artifact is missing: ' + str(source)) from error
    try:
        before = os.fstat(fd)
        if (not stat.S_ISREG(before.st_mode) or before.st_uid != 2000 or before.st_nlink != 1
                or not 0 < before.st_size <= limit):
            raise ArtifactError('invalid artifact owner, type, links, or size')
        destination.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256()
        with destination.open('xb') as output:
            while block := os.read(fd, 1 << 20):
                digest.update(block)
                output.write(block)
        after = os.fstat(fd)
        if any(getattr(before, key) != getattr(after, key)
               for key in ('st_size', 'st_mtime_ns', 'st_ctime_ns')):
            raise ArtifactError('artifact changed while freezing')
        value = digest.hexdigest()
        if expected is not None and value != expected:
            raise ArtifactError('archive differs from its root stamp')
        destination.chmod(0o400)
        return value
    finally:
        os.close(fd)
