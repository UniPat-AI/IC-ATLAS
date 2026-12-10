"""Cycle replay runner shared by the verifier and the reference probe service.

A stimulus file is text: one '#config' header line followed by one input row per
clock period.  The runner validates the text strictly, writes a canonical copy and
runs the compiled replay driver with GHDL.  The driver writes one output row per
input row.  Same code, same driver, same GHDL flags on both sides.
"""
import os
import re
import resource
import signal
import subprocess
import threading
import time

GHDL = "/usr/bin/ghdl"
GHDL_FLAGS = ["--std=08", "-fsynopsys"]
CFG_KEYS = ("NPOINTS", "BITREV", "DATAW", "COEFW", "HINT")
MAX_LOG_BYTES = 8 * 1024 * 1024
LOG_TAIL = 4000
FIXED_CONFIGURATION = {'NPOINTS': 1024, 'BITREV': 0, 'DATAW': 16, 'COEFW': 18, 'HINT': 64}
LIMITS = {key: (value, value) for key, value in FIXED_CONFIGURATION.items()}

MAX_ROWS = 1_000_000
_HDR = re.compile(r"^#config( [A-Z]+=[0-9]+)+$")


class StimulusError(ValueError):
    pass


def nibbles(width):
    return (width + 3) // 4


def parse_stimulus(text, max_rows=MAX_ROWS):
    """Return (config dict, list of canonical rows). Raises StimulusError."""
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    cfg = None
    rows = []
    row_re = None
    for lineno, line in enumerate(lines, 1):
        line = line.rstrip("\r")
        if cfg is None:
            if not line or (line.startswith("#") and not line.startswith("#config")):
                continue
            if not _HDR.match(line):
                raise StimulusError(f"line {lineno}: first non-comment line must be '#config NPOINTS=.. BITREV=.. DATAW=.. COEFW=.. HINT=..'")
            pairs = dict(kv.split("=", 1) for kv in line.split()[1:])
            if sorted(pairs) != sorted(CFG_KEYS):
                raise StimulusError(f"line {lineno}: #config needs exactly the keys {' '.join(CFG_KEYS)}")
            cfg = {k: int(pairs[k]) for k in CFG_KEYS}
            for k, (lo, hi) in LIMITS.items():
                if not lo <= cfg[k] <= hi:
                    raise StimulusError(f"line {lineno}: {k}={cfg[k]} outside {lo}..{hi}")
            if cfg["NPOINTS"] & (cfg["NPOINTS"] - 1):
                raise StimulusError(f"line {lineno}: NPOINTS must be a power of two")
            n = nibbles(cfg["DATAW"])
            response_pattern = " ".join("[01x]{%d}" % w for w in (34,36,34))
            row_re = re.compile(r"^[01] [01] [0-9a-f]{%d} [0-9a-f]{%d} [01] " % (n,n) + response_pattern + "$")
            continue
        if not line or line.startswith("#"):
            continue
        if not row_re.match(line):
            raise StimulusError(f"line {lineno}: row needs rst, input0, two four-digit lowercase hex fields, input3 and three 0/1/x SRAM read-data fields of widths 34,36,34")
        f = line.split()
        if int(f[2], 16) >> cfg["DATAW"] or int(f[3], 16) >> cfg["DATAW"]:
            raise StimulusError(f"line {lineno}: data value wider than DATAW={cfg['DATAW']} bits")
        rows.append(line)
        if len(rows) > max_rows:
            raise StimulusError(f"more than {max_rows} rows")
    if cfg is None:
        raise StimulusError("missing #config header")
    if not rows:
        raise StimulusError("no input rows")
    return cfg, rows


def canonical_text(cfg, rows):
    return "#config " + " ".join(f"{k}={cfg[k]}" for k in CFG_KEYS) + "\n" + "\n".join(rows) + "\n"


def ghdl_run_argv(libdir, top, stim, out, cfg):
    return ([GHDL, "-r"] + GHDL_FLAGS + [f"--workdir={libdir}", top,
             f"-gSTIM={stim}", f"-gOUTF={out}", f"-gLEGACYF={out}.legacy"] +
            [f"-g{k}={cfg[k]}" for k in CFG_KEYS] +
            ["--ieee-asserts=disable"])


def _limits(mem_bytes):
    def pre():
        os.setsid()
        # Many replays can share one memory limit.  If they exhaust it, the kernel kills a
        # simulator (its case fails) and never the grader or the probe service.
        try:
            fd = os.open("/proc/self/oom_score_adj", os.O_WRONLY)
            try:
                os.write(fd, b"1000")
            finally:
                os.close(fd)
        except OSError:
            pass
        if mem_bytes:
            resource.setrlimit(resource.RLIMIT_AS, (mem_bytes, mem_bytes))
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    return pre


def run_replay(libdir, top, stim, out, cfg, timeout, mem_bytes=0, user_prefix=(), cwd=None, popen_hook=None):
    """Run one replay in a fresh session, with a wall-clock timeout and a bounded capture of
    the simulator's own log (the output rows go to the OUT file, not here).  A design that
    floods the log is killed when the cap is reached (status log_excess); one that hangs is
    killed at the timeout (status timeout).  Returns dict(status, returncode, seconds, log_tail)."""
    argv = list(user_prefix) + ghdl_run_argv(libdir, top, stim, out, cfg)
    t0 = time.monotonic()
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, preexec_fn=_limits(mem_bytes), cwd=cwd)
    if popen_hook:
        popen_hook(proc)
    buf = bytearray()
    total = [0]
    flooded = [False]

    def reader():
        while True:
            chunk = proc.stdout.read(65536)
            if not chunk:
                break
            total[0] += len(chunk)
            buf.extend(chunk)
            if len(buf) > 2 * LOG_TAIL:
                del buf[:-LOG_TAIL]
            if total[0] > MAX_LOG_BYTES and not flooded[0]:
                flooded[0] = True
                kill_group(proc)
    rt = threading.Thread(target=reader, daemon=True)
    rt.start()
    try:
        proc.wait(timeout=timeout)
        status = "ok" if proc.returncode == 0 else "error"
    except subprocess.TimeoutExpired:
        kill_group(proc)
        status = "timeout"
    proc.wait()
    rt.join(timeout=5)
    try:
        proc.stdout.close()
    except OSError:
        pass
    if flooded[0]:
        status = "log_excess"
    return {"status": status, "returncode": proc.returncode,
            "seconds": round(time.monotonic() - t0, 3),
            "log_tail": bytes(buf).decode("utf-8", "replace")}


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
