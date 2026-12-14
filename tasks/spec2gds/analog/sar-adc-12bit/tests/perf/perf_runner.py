#!/usr/bin/env python3
"""Bounded subprocess and native-evidence helpers for the multipoint runner."""
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import threading
import time

from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256, retain_blob


STOP = threading.Event()
STOP_REASON = ''


class PerfError(RuntimeError):
    pass


def sha(path):
    return file_sha256(path)


def save(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)



EXPORT = None
REPLAY = {}
REPLAY_LOCK = threading.RLock()


def start_evidence(source, metric):
    global EXPORT, REPLAY
    EXPORT = AuditArchive(archive_directory(metric.stem if metric else 'selfcheck'),
                          file_limit_bytes=16*1024**2, reserve_bytes=16*1024**2,
                          max_entries=1536)
    REPLAY = {}
    EXPORT.json({'role': os.environ.get('PERF_AUDIT_ROLE', 'public_selfcheck'),
                 'input': str(source), 'input_sha256': sha(source)}, 'input.json')
    print('retained performance evidence -> ' + str(EXPORT.path), flush=True)


def retain_input(path, role):
    """A complete blob must exist before the unique executed input can be cleaned."""
    path = Path(path)
    item = retain_blob(EXPORT, path, required=True)
    reference = {'role': role, 'original_path': str(path.absolute()),
                 'resolved_path': str(path.resolve()), 'source_sha256': item['source_sha256'],
                 'source_bytes': item['source_bytes'], 'archive_file': item['file'],
                 'encoding': item['encoding'], 'complete': True}
    with REPLAY_LOCK:
        REPLAY[str(path.absolute())] = reference
        EXPORT.json({'schema': 'ams.electrical-replay-map.v1', 'files': REPLAY,
                     'model_policy': 'Exact pinned-model paths and SHA closure are retained in binding/model audit; model bytes remain in the pinned runtime.',
                     'no_unique_executed_dut_is_hash_only': True}, 'replay-map.json')
    return reference


def retain_stage_inputs(deck, payload=None):
    result = {'deck': retain_input(deck, 'actual_instrumented_deck')}
    dut = Path(payload) if payload else Path(deck).with_suffix('.dut.spice')
    result['dut'] = retain_input(dut, 'actual_executed_DUT')
    for suffix, role in (('.native_input.spice', 'native_namespace_input'),
                         ('.binding.json', 'exact_binding_namespace_and_model_closure')):
        source = Path(deck).with_suffix(suffix)
        if source.is_file():
            result[role] = retain_input(source, role)
    return result


def retain_native_evidence(generated, log, deck_name, stage_number, tag):
    """Original stage input was already saved before launching native analysis."""
    result = {'archive': str(EXPORT.path), 'stage': f'{deck_name}/{stage_number}'}
    for source in (Path(log), Path(str(log) + '.process.json')):
        result[source.name] = EXPORT.file(source, 'native/' + source.name,
                                         required=source.name.endswith('.process.json'))
    return result


def retain_model_closure(deck):
    """Bind actual include/lib bytes without changing model or global semantics."""
    import re
    import shlex
    pending, found, total = [Path(deck).resolve()], {}, 0
    while pending:
        path = pending.pop()
        if str(path) in found:
            continue
        data = path.read_bytes()
        total += len(data)
        if len(found) >= 4096 or total > 256*1024**2:
            raise EvidenceError('Bounded actual model dependency audit exceeded its read budget')
        found[str(path)] = {'sha256': file_sha256(path), 'bytes': len(data)}
        for line in re.sub(r'\n\s*\+\s*', ' ', data.decode()).splitlines():
            if not re.match(r'^\s*\.(?:include|inc|lib)\b', line, re.I):
                continue
            tokens = shlex.split(line, comments=False)
            if len(tokens) < 2 or tokens[0].lower() == '.lib' and len(tokens) < 3:
                continue
            target = Path(os.path.expandvars(tokens[1]))
            pending.append((target if target.is_absolute() else path.parent / target).resolve())
    result = {'schema': 'ams.actual-model-dependency-closure.v1',
              'root_deck': str(Path(deck).resolve()), 'files': found, 'bytes_read': total,
              'scope': 'Actual include/lib references and SHA; no model/global behavior modification'}
    EXPORT.json(result, 'model-closure.json')
    return result


def finish_evidence(work, evidence, metric, summary):
    """Retain original completion and finite stage records before work cleanup."""
    EXPORT.file(evidence / 'completion.json', 'completion.json', required=True)
    audit_path = os.environ.get('PERF_AUDIT_FILE')
    if audit_path and Path(audit_path).is_file():
        EXPORT.file(audit_path, 'port-current-energy.json', required=True)
    if metric is not None:
        EXPORT.file(metric, 'metrics.txt', required=summary['complete'])
    for source in sorted(evidence.iterdir()):
        if not source.is_file() or source.name == 'completion.json':
            continue
        if source.suffix == '.json':
            EXPORT.file(source, 'records/' + source.name, required=True)
        elif source.suffix in ('.spice', '.ext'):
            retain_input(source, 'prepared_input_or_extraction')
        elif source.suffix == '.log':
            EXPORT.file(source, 'native/' + source.name)
        elif source.name.endswith('.port_audit.data'):
            # These 22 complete transient V/I tables are waveform-sized. Their
            # validated full summaries are in completion; do not silently claim
            # the full waveform is archived under the small-diagnostics policy.
            item = EXPORT.file(source, 'waveform-identities/' + source.name, hash_only=True)
            EXPORT.json({'source_sha256': item.get('source_sha256'),
                         'source_bytes': item.get('source_bytes'),
                         'complete_waveform_retained': False,
                         'reason': 'full transient port waveforms excluded by bounded audit policy'},
                        'waveform-identities/' + source.name + '.policy.json')
    # Native extraction proofs are finite named diagnostics; no raw waveform glob.
    for suffix in ('.extraction.json', '.capacitance_audit.json',
                   '.topology_preservation.json', '.physical_ports.json', '.native_interface.json'):
        source = work / ('pex.spice' + suffix)
        if source.is_file():
            EXPORT.file(source, 'extraction/' + source.name, required=True)
    for directory in sorted(work.glob('pex.spice.extraction.*')):
        if directory.is_dir():
            for name in ('receipt.json', 'physical_ports.json', 'native_interface.json',
                         'capacitance_audit.json', 'topology_preservation.json',
                         'extract.log', 'flatten.log', 'physical_port_api.log',
                         'topology_guard.log', 'capacitance_guard.log'):
                source = directory / name
                if source.is_file():
                    EXPORT.file(source, 'extraction_artifacts/' + directory.name + '/' + name,
                                required=name.endswith('.json'))
    EXPORT.finish(state='complete' if summary['complete'] else 'failed',
                  required_analysis_complete=summary['complete'], issues=summary['issues'])


def processes():
    result = {}
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = path.read_text().rsplit(')', 1)[1].split()
            result[int(path.parent.name)] = (int(fields[1]), fields[19])
        except (OSError, ValueError, IndexError):
            continue
    return result


def terminate_tree(process):
    """Retain descendant identities before their parents exit/reparent them."""
    table = processes()
    selected = {process.pid}
    while True:
        children = {pid for pid, (parent, _) in table.items() if parent in selected}
        if children <= selected:
            break
        selected |= children
    identities = {pid: table[pid][1] for pid in selected if pid in table}
    for sig in (signal.SIGTERM, signal.SIGKILL):
        current = processes()
        for pid, start in identities.items():
            if pid in current and current[pid][1] == start:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
        if sig == signal.SIGTERM:
            time.sleep(0.5)
    process.wait(timeout=3)


def command(args, cwd, log, timeout, env=None):
    began = time.monotonic()
    timed_out, cancelled = False, False
    process, failure = None, None
    try:
        with Path(log).open('w') as stream:
            if STOP.is_set():
                cancelled = True
                raise PerfError(STOP_REASON or 'harness interrupted')
            process = subprocess.Popen(args, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
            while process.poll() is None:
                if STOP.is_set() or time.monotonic() - began >= timeout:
                    timed_out = not STOP.is_set()
                    cancelled = STOP.is_set()
                    terminate_tree(process)
                    break
                time.sleep(0.1)
    except BaseException as error:
        failure = {'type': type(error).__name__, 'message': str(error)}
        if process is not None and process.poll() is None:
            terminate_tree(process)
        raise
    finally:
        result = {'command': [str(a) for a in args],
                  'exit_code': process.returncode if process is not None else None,
                  'timed_out': timed_out, 'cancelled': cancelled,
                  'launched': process is not None, 'exception': failure,
                  'elapsed_seconds': time.monotonic() - began,
                  'log_sha256': sha(log) if Path(log).is_file() else None}
        receipt = Path(str(log) + '.process.json')
        save(receipt, result)
        if EXPORT is not None:
            EXPORT.file(receipt, 'native/' + receipt.name, required=True)
            EXPORT.file(log, 'native/' + Path(log).name)
    return result


@contextlib.contextmanager
def case_worker(jobs):
    """Hold one of the `jobs` case workers shared with a concurrent invocation.

    measurement.py runs distinct candidate and live-oracle invocations at once
    and points both at one directory (PERF_SHARED_SLOTS); each case chain then
    holds one flock()ed worker file, so both invocations together run at most
    `jobs` case chains, exactly like one invocation's own `jobs` workers. The
    kernel releases a worker held by a process that ends. Without the variable
    this is a no-op. A total-deadline or signal stop ends the wait; the chain's
    first native launch then reports that stop as before.
    """
    directory = os.environ.get('PERF_SHARED_SLOTS')
    if not directory:
        yield
        return
    held = None
    while held is None and not STOP.is_set():
        for number in range(jobs):
            handle = open(Path(directory) / f'worker{number}.lock', 'a')
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                handle.close()
                continue
            held = handle
            break
        else:
            time.sleep(0.1)
    try:
        yield
    finally:
        if held is not None:
            fcntl.flock(held, fcntl.LOCK_UN)
            held.close()


def checked(args, cwd, log, timeout, env=None):
    result = command(args, cwd, log, timeout, env)
    text = Path(log).read_text(errors='replace')
    for line in text.splitlines():
        if line.startswith('PEX_ERROR:') or line.startswith('PEX ASLR'):
            print(line, flush=True)
    if result['exit_code'] or result['timed_out'] or result['cancelled']:
        raise PerfError(f'{Path(log).name}: command failed; exit={result["exit_code"]}, timeout={result["timed_out"]}\n' + text[-1500:])
    return result


