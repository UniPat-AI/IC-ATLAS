"""Disk-backed control replies and bounded transport buffers."""
import json
import os
from pathlib import Path
import tempfile
import signal
import time

MAX_REQUEST_BYTES = 16 * 1024 * 1024
BLOCK_BYTES = 64 * 1024
SPOOL = Path(os.environ.get('REFERENCE_DIAGNOSTICS', '/scratch/reference'))


def reap_process(process):
    """Explicit cancellation only: kill the owned session group and reap it."""
    if process is None:
        return
    if process.poll() is None:
        try:os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:pass
    process.wait(timeout=5)
    deadline = time.monotonic() + 5
    while True:
        # The service is PID 1 in its container and adopts orphaned compiler
        # children. A batch/group lease cannot be released before these exit.
        try:
            while os.waitpid(-process.pid, os.WNOHANG)[0]:pass
        except ChildProcessError:pass
        members = []
        for entry in Path('/proc').iterdir():
            if not entry.name.isdecimal():continue
            try:
                fields = (entry/'stat').read_text().rsplit(')',1)[1].split()
                if int(fields[2]) == process.pid:members.append(entry.name)
            except (OSError,ValueError,IndexError):pass
        if not members:return
        if time.monotonic() >= deadline:
            raise RuntimeError('owned process group cleanup incomplete')
        time.sleep(.01)


class FileReply:
    def __init__(self):
        SPOOL.mkdir(parents=True, exist_ok=True)
        self.stream = tempfile.TemporaryFile(dir=SPOOL, mode='w+b')

    def write(self, value):
        self.stream.write(value)

    def json(self, value):
        for part in json.JSONEncoder(separators=(',', ':')).iterencode(value):
            self.write(part.encode('utf-8'))

    def send(self, connection):
        self.stream.seek(0)
        while block := self.stream.read(BLOCK_BYTES):
            connection.sendall(block)

    def close(self):
        self.stream.close()


def read_request(connection):
    """The bound applies to the JSON control line, including its newline only."""
    data = bytearray()
    while True:
        block = connection.recv(BLOCK_BYTES)
        if not block:
            raise ValueError('incomplete request')
        marker = block.find(b'\n')
        if marker >= 0:
            if len(data) + marker + 1 > MAX_REQUEST_BYTES:
                raise ValueError('request line exceeds 16777216 bytes')
            data.extend(block[:marker])
            return bytes(data), block[marker + 1:]
        if len(data) + len(block) >= MAX_REQUEST_BYTES:
            raise ValueError('request line exceeds 16777216 bytes')
        data.extend(block)
