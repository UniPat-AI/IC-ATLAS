"""Bounded, lossless-when-possible electrical evidence; no simulation or oracle lookup.

Runner: 60 MiB including its manifest. Outer harness: 4 MiB including its
manifest. Required scalar/completion/process records fail closed; optional large
diagnostics explicitly retain hashes and a bounded excerpt instead of waveforms.
"""
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import threading

MIB = 1024**2


class EvidenceError(RuntimeError):
    pass


def file_sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(MIB), b''):
            digest.update(chunk)
    return digest.hexdigest()


def archive_directory(label):
    configured = os.environ.get('PERF_EVIDENCE_DIR')
    if configured and not Path(configured).is_absolute():
        raise EvidenceError('PERF_EVIDENCE_DIR must be an absolute persistent output path')
    roots = [Path(configured)] if configured else [Path('/logs/verifier/perf_evidence'),
             Path('/app/perf_evidence'), Path('/tmp/ams-perf-evidence')]
    errors = []
    for root in roots:
        try:
            root.mkdir(parents=True, exist_ok=True)
            return Path(tempfile.mkdtemp(prefix=re.sub(r'[^A-Za-z0-9_.-]', '_', label)[:80] + '.', dir=root))
        except OSError as error:
            errors.append(str(error))
    raise EvidenceError('No writable persistent evidence root: ' + '; '.join(errors))


class _BoundedWriter:
    def __init__(self, stream, limit):
        self.stream, self.limit, self.count = stream, limit, 0

    def write(self, data):
        remaining = max(0, self.limit - self.count)
        self.stream.write(data[:remaining])
        self.count += len(data)
        return len(data)

    def flush(self):
        self.stream.flush()


class AuditArchive:
    def __init__(self, directory, *, limit_bytes=60*MIB, file_limit_bytes=8*MIB,
                 manifest_bytes=MIB, reserve_bytes=8*MIB, max_entries=256):
        if not (0 < manifest_bytes < limit_bytes and 0 <= reserve_bytes < limit_bytes-manifest_bytes):
            raise EvidenceError('Invalid archive byte limits')
        self.path = Path(directory)
        self.path.mkdir(parents=True, exist_ok=True)
        self.limit, self.file_limit = limit_bytes, file_limit_bytes
        self.manifest_limit, self.reserve, self.max_entries = manifest_bytes, reserve_bytes, max_entries
        self.entries, self.used, self.outcome = {}, 0, {'state': 'in_progress'}
        self.lock = threading.RLock()
        self._flush()

    def _flush(self):
        result = {'schema': 'ams.bounded-electrical-audit.v1',
                  'limits': {'total_bytes': self.limit, 'file_bytes': self.file_limit,
                             'manifest_bytes': self.manifest_limit, 'critical_reserve_bytes': self.reserve,
                             'max_entries': self.max_entries},
                  'payload_bytes': self.used, 'outcome': self.outcome, 'files': self.entries}
        data = (json.dumps(result, indent=2, allow_nan=False) + '\n').encode()
        if len(data) > self.manifest_limit:
            raise EvidenceError('Evidence manifest byte limit exceeded')
        target = self.path / 'manifest.json'
        # Account for both manifest generations while publishing atomically.
        if self.used + 2*len(data) > self.limit:
            raise EvidenceError('Evidence aggregate byte limit exceeded')
        pending = self.path / '.manifest.pending'
        pending.write_bytes(data)
        pending.replace(target)

    def _key(self, name):
        path = Path(name)
        if path.is_absolute() or '..' in path.parts or not path.parts or len(str(path)) > 240:
            raise EvidenceError('Invalid archive member name')
        key = str(path)
        if key in ('manifest.json', '.manifest.pending') or key.startswith('.'):
            raise EvidenceError('Reserved archive member name')
        if key not in self.entries and len(self.entries) >= self.max_entries:
            raise EvidenceError('Evidence entry count limit exceeded')
        return key

    def _store(self, stream, size, source, name, required, identity=None, hash_only=False):
        with self.lock:
            key = self._key(name)
            old = self.entries.pop(key, {})
            if old.get('file'):
                (self.path / old['file']).unlink(missing_ok=True)
                self.used -= old['stored_bytes']
            record = {'source': str(source)[-1024:], 'source_bytes': size, 'required': required}
            self.entries[key] = record
            available = max(0, self.limit - 2*self.manifest_limit - self.used - (0 if required else self.reserve))
            allowance = min(self.file_limit, available)
            compressed = size > 256*1024 and not hash_only
            relative = key + ('.gz' if compressed else '')
            target = self.path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            digest, head, tail = hashlib.sha256(), b'', b''
            try:
                with target.open('wb') as output:
                    bounded = _BoundedWriter(output, 0 if hash_only else allowance)
                    encoded = gzip.GzipFile(filename='', mode='wb', compresslevel=1, mtime=0, fileobj=bounded) if compressed else bounded
                    try:
                        for chunk in iter(lambda: stream.read(MIB), b''):
                            digest.update(chunk)
                            if len(head) < 32768:
                                head = (head + chunk)[:32768]
                            tail = (tail + chunk)[-32768:]
                            encoded.write(chunk)
                    finally:
                        if compressed:
                            encoded.close()
                record['source_sha256'] = digest.hexdigest()
                if identity is not None:
                    current = os.fstat(stream.fileno())
                    if (current.st_ino, current.st_size, current.st_mtime_ns) != identity:
                        raise EvidenceError('Evidence source changed while reading: ' + str(source))
                if hash_only:
                    target.unlink()
                    record.update(status='hash_only', complete=False, reason='input_identity_only')
                elif bounded.count <= allowance:
                    record.update(status='complete', complete=True, encoding='gzip' if compressed else 'identity',
                                  file=relative, stored_bytes=bounded.count, stored_sha256=file_sha256(target))
                    self.used += bounded.count
                else:
                    target.unlink()
                    record.update(status='omitted_limit', complete=False, reason='stored_file_or_aggregate_byte_limit')
                    excerpt = head + b'\n[bounded audit: middle omitted]\n' + tail
                    if not required and len(excerpt) <= allowance:
                        relative = key + '.head_tail'
                        target = self.path / relative
                        target.write_bytes(excerpt)
                        record.update(status='head_tail', file=relative, stored_bytes=len(excerpt),
                                      stored_sha256=file_sha256(target))
                        self.used += len(excerpt)
            except BaseException as error:
                if target.exists() and not record.get('file'):
                    target.unlink()
                record.update(status='read_or_write_error', complete=False, error=str(error)[-2048:])
                self._flush()
                raise
            self._flush()
            if required and not record['complete']:
                raise EvidenceError('Required evidence did not fit archive: ' + key)
            return dict(record)

    def file(self, source, name=None, *, required=False, hash_only=False):
        source = Path(source)
        name = name or source.name
        try:
            with source.open('rb') as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode):
                    raise EvidenceError('Evidence source is not a regular file')
                return self._store(stream, info.st_size, source, name, required,
                                   (info.st_ino, info.st_size, info.st_mtime_ns), hash_only)
        except FileNotFoundError:
            with self.lock:
                key = self._key(name)
                old = self.entries.get(key, {})
                if old.get('file'):
                    (self.path / old['file']).unlink(missing_ok=True)
                    self.used -= old['stored_bytes']
                self.entries[key] = {'source': str(source)[-1024:], 'status': 'missing',
                                     'complete': False, 'required': required}
                self._flush()
            if required:
                raise EvidenceError('Required evidence is missing: ' + str(source)) from None
            return dict(self.entries[key])

    def text(self, data, name, *, required=False):
        data = data.encode() if isinstance(data, str) else data
        return self._store(io.BytesIO(data), len(data), '<in-memory>', name, required)

    def json(self, value, name, *, required=True):
        return self.text(json.dumps(value, indent=2, allow_nan=False) + '\n', name, required=required)

    def finish(self, **outcome):
        with self.lock:
            self.outcome = outcome
            self._flush()


def retain_blob(archive, source, *, required=True):
    """Retain one exact complete copy per SHA; callers retain original-path maps."""
    source = Path(source)
    digest = file_sha256(source)
    name = 'objects/' + digest + '.bin'
    with archive.lock:
        previous = archive.entries.get(name)
        if previous is not None and previous.get('complete') and previous.get('source_sha256') == digest:
            return dict(previous)
        result = archive.file(source, name, required=required)
        if result.get('source_sha256') != digest:
            raise EvidenceError('Input changed while creating its replay object: ' + str(source))
        return result
