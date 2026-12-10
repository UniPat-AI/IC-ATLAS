"""Drain diagnostics into a bounded tail without a cumulative volume cutoff."""
from collections import deque
import threading

BUFFER_BYTES = 1024 * 1024

class BoundedLog:
    def __init__(self, source):
        self.source = source
        self.parts = deque()
        self.size = self.total_bytes = self.peak_bytes = 0
        self.error = None
        self.lock = threading.Lock()
        self.thread = threading.Thread(target=self._drain, daemon=True)
        self.thread.start()

    def _drain(self):
        try:
            while True:
                chunk = self.source.read(65536)
                if not chunk:
                    return
                with self.lock:
                    self.total_bytes += len(chunk)
                    self.parts.append(chunk)
                    self.size += len(chunk)
                    while self.size > BUFFER_BYTES:
                        excess = self.size - BUFFER_BYTES
                        first = self.parts.popleft()
                        if len(first) > excess:
                            self.parts.appendleft(first[excess:]); self.size -= excess
                        else:
                            self.size -= len(first)
                    self.peak_bytes = max(self.peak_bytes, self.size)
        except Exception as error:
            self.error = error

    def tail(self, count=4000):
        with self.lock:
            parts, left = [], count
            for chunk in reversed(self.parts):
                parts.append(chunk[-left:]); left -= len(parts[-1])
                if left <= 0:
                    break
            return b''.join(reversed(parts)).decode('utf-8', 'replace')

    def close(self):
        # Only bounds cleanup after the process stops, never normal operation.
        self.thread.join(timeout=5)
        if self.thread.is_alive():
            raise RuntimeError('diagnostic reader did not stop after process cleanup')
        self.source.close()
        if self.error is not None:
            raise RuntimeError('diagnostic reader failed') from self.error
