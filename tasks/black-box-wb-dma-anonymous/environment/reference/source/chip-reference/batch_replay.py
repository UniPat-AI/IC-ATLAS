"""Reference-only fixed-cell netlist batch replay using the grading row timing and pin interface."""
import hashlib
from single_instance import GATE, require_one
import json
import os
from pathlib import Path
import re
import select
import selectors
import shlex
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time

from bundle_compile import CompilationSources, compilation_options
import sim
from probe_stream import reap_process
from output_visibility import qualify

HERE = Path(__file__).resolve().parent
INTERFACE = sim.INTERFACE
ROW_INPUTS = list(sim.INPUTS)            # every input except clk, in interface order
ROW_OUTPUTS = list(sim.OUTPUTS)
OUTPUT_WIDTHS = [INTERFACE['outputs'][name] for name in ROW_OUTPUTS]
# sha256 of sim.testbench() for the pinned sim.py; the verifier generates the identical text.
TESTBENCH_SHA256 = '13bcdb506bd06a6033a14336c5854d0c1915ec16f478ca8a760f0cd2e010ff1c'
# Runtime files the replay executes or reads (others belong to the session engine).
REPLAY_RUNTIME_FILES = ('sim.py', 'bundle_compile.py', 'rtl_paths.py', 'interface.json')

MAX_ROWS = None
RUN_TIMEOUT_SEC = None
RECEIVE_TIMEOUT_SEC = None
SEND_TIMEOUT_SEC = None
COMPILE_TIMEOUT_SEC = None
MAX_CONCURRENT = require_one("PROBE_MAX_RUNS")
_DIGITS = r'(?:0|[1-9][0-9]{0,%d})'
INPUT_ROW = re.compile((r' '.join(_DIGITS % (len(str((1 << INTERFACE['inputs'][n]) - 1)) - 1)
                                   for n in ROW_INPUTS)).encode())
MAX_INPUT_LINE_BYTES = sum(len(str((1<<INTERFACE['inputs'][n])-1)) for n in ROW_INPUTS)+len(ROW_INPUTS)-1
INPUT_LIMITS = [(1 << INTERFACE['inputs'][n]) - 1 for n in ROW_INPUTS]
SAMPLE_LINE = re.compile( rb' '.join(rb'([01xzXZ]{%d})' % w for w in OUTPUT_WIDTHS))
FINISH_LINE = re.compile(rb'\S+: \$finish called at [0-9]+ \([0-9]+[munpf]?s\)')
UNKNOWN = bytes.maketrans(b'zXZ', b'xxx')

LOCK = threading.Lock()
ACTIVE = {}          # token -> replay process (None until the model starts)
RUNS = {}            # active upload/packing/execution and cancellation ownership
PENDING_CLEANUP = {}
RECOVERY_LOCK = threading.RLock()
DIAGNOSTICS = Path(os.environ.get('REFERENCE_DIAGNOSTICS', '/scratch/reference'))
LOG_LIMIT = None  # cumulative diagnostics stream to private disk


class RunRejected(ValueError):
    """The caller's request or stimulus is invalid; reported as an ordinary error."""


class ClientGone(Exception):
    pass


def info():
    with LOCK:
        active = len(ACTIVE)
    return {'max_rows': MAX_ROWS, 'timeout_sec': RUN_TIMEOUT_SEC, 'max_concurrent': MAX_CONCURRENT,
            'active': active, 'max_file_bytes': None, 'max_output_bytes': None,
            'max_log_bytes': None, 'receive_timeout_sec': None, 'send_timeout_sec': None, 'input_row': ' '.join(ROW_INPUTS) + ' (decimal)',
            'output_row': ' '.join(ROW_OUTPUTS) + ' (binary, x = unknown)',
            'row_timing_ns': {'inputs_and_clk_low': 0, 'sample': 4, 'clk_high': 5, 'period': 10}}


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def pinned_sources():
    from native_backend_runtime import verify_binding
    return verify_binding()


def _kill_group(proc):
    reap_process(proc)


def pending_sessions():
    with LOCK:
        now=time.monotonic()
        result=[dict(session=token,operation='run',status=item['status'],time_fs=0,
                     idle_seconds=round(now-item['created'],1),cleanup_pending=False)
                for token,item in RUNS.items() if token not in PENDING_CLEANUP]
        result += [dict(session=token,cleanup_pending=True,operation='run',time_fs=0,
                        idle_seconds=round(now-item['created'],1))
                   for token,item in PENDING_CLEANUP.items()]
        return result


def _cleanup_run(token,lease,proc,work):
    """Do not release ownership until the actual child has exited and been reaped."""
    with RECOVERY_LOCK:
        try:
            _kill_group(proc)
            if proc is not None and proc.poll() is None:
                raise RuntimeError('owned replay process was not reaped')
        except Exception:
            with LOCK:
                old=PENDING_CLEANUP.get(token)
                PENDING_CLEANUP[token]=dict(proc=proc,lease=lease,work=work,
                    created=old['created'] if old else time.monotonic())
            return False
        if work is not None:
            shutil.rmtree(work,ignore_errors=True)
        with LOCK:
            PENDING_CLEANUP.pop(token,None)
            ACTIVE.pop(token,None)
            RUNS.pop(token,None)
        lease.release()
        return True


def close_pending(token):
    with LOCK:
        control=RUNS.get(token)
        pending=PENDING_CLEANUP.get(token)
    if control is not None:
        control['cancelled'].set()
        with control['lock']:
            connection=control.get('connection')
            if connection is not None:
                try:connection.shutdown(socket.SHUT_RDWR)
                except OSError:pass
            process=control.get('process')
            if process is not None:
                _kill_group(process)
        if not control['done'].wait(5):
            raise RuntimeError('run cancellation cleanup incomplete; instance remains busy')
        with LOCK:pending=PENDING_CLEANUP.get(token)
    if pending is not None:
        if not _cleanup_run(token,pending['lease'],pending['proc'],pending['work']):
            raise RuntimeError('reference cleanup is incomplete; instance remains busy')
    return control is not None or pending is not None


def close_all_pending():
    with LOCK:
        tokens=set(RUNS)|set(PENDING_CLEANUP)
    return sum(close_pending(token) for token in tokens)


def compile_model(work):
    config=pinned_sources()
    return {'model_sha256':config['batch_model']['sha256'],'same_validated_gate_model':True}


def _pack_stimulus(source,destination,cancelled=None):
    pins=[(name,INTERFACE['inputs'][name])for name in ROW_INPUTS]
    digits=(sum(width for _,width in pins)+3)//4
    with open(source,'rb')as rows,open(destination,'w')as encoded:
        for row in rows:
            if cancelled is not None and cancelled.is_set():raise RunRejected("run cancelled")
            word=0
            for value,(_,width)in zip(row.split(),pins):word=(word<<width)|int(value)
            encoded.write(format(word,'0'+str(digits)+'x')+'\n')


def _model_argv(work):
    config=json.loads((HERE/'native_backend-runtime.json').read_text())
    plugin=Path(config['batch_plugin']['path'])
    return ['/opt/ppa-cad/bin/vvp','-n','-M',str(plugin.parent),'-m',plugin.stem,
            config['batch_model']['path'],'+INPUT='+str(work/'stimulus.hex'),'+OUTPUT='+str(work/'observed.txt')]


def _environment(work):
    return {'PATH': '/usr/bin:/bin', 'TMPDIR': str(work), 'LC_ALL': 'C', 'HOME': str(work)}


def check_rows(value):
    if type(value) is not int or value < 1:
        raise RunRejected("rows must be a positive integer")
    return value


def reserve():
    lease = GATE.acquire("run")
    with LOCK:
        if len(ACTIVE) >= MAX_CONCURRENT:
            lease.release()
            raise RunRejected('at most %d batch runs can execute at once; retry when one finishes' % MAX_CONCURRENT)
        token = os.urandom(8).hex()
        ACTIVE[token] = None
        RUNS[token] = dict(cancelled=threading.Event(),done=threading.Event(),
                           lock=threading.RLock(),process=None,created=time.monotonic(),status='receiving')
    return token, lease


def start(conn, rest, request):
    """Take over a run connection from the accepting thread; the run (or its rejection) uses its own thread."""
    try:
        if set(request) - {'op', 'rows'}:
            raise RunRejected('unexpected request field')
        rows = check_rows(request.get('rows'))
        token, lease = reserve()
    except (RunRejected, ValueError) as error:
        threading.Thread(target=finish, args=(conn, {'ok': False, 'error': str(error)[:300], 'rows': 0, **({'busy': True} if getattr(error, 'busy', False) else {})}, True),
                         daemon=True).start()
        return
    try:
        with LOCK:RUNS[token]['connection']=conn
        threading.Thread(target=serve, args=(conn, rest, rows, token, lease), daemon=True).start()
    except BaseException:
        with LOCK:
            ACTIVE.pop(token, None)
            RUNS.pop(token, None)
        lease.release()
        raise


def finish(conn, final, drain):
    """No transfer deadline; cancellation/shutdown closes the owned socket."""
    try:
        conn.settimeout(None)
        if final is not None:
            conn.sendall(json.dumps(final).encode()+b'\n')
        if drain:
            conn.shutdown(socket.SHUT_WR)
            while conn.recv(1 << 16):
                pass
    except OSError:
        pass
    finally:
        conn.close()


def _validate_row(line, number):
    if not INPUT_ROW.fullmatch(line):
        raise RunRejected('input row %d must be "%s": decimal integers separated by one space, no leading zeros'
                          % (number, ' '.join(ROW_INPUTS).upper()))
    for value, limit, name in zip(line.split(b' '), INPUT_LIMITS, ROW_INPUTS):
        if int(value) > limit:
            raise RunRejected('input row %d: %s exceeds %d' % (number, name, limit))


def serve(conn, rest, rows, token, lease):
    """Receive the rows, replay them on a fresh model, stream one output row per input row, end with status."""
    started = time.monotonic()
    sent = 0
    proc = None
    final = None
    record = {'rows': rows, 'run_token': token, 'model_launches': 0}
    work = None
    with LOCK:control=RUNS[token]
    output_digest = hashlib.sha256()

    def check_cancelled():
        if control['cancelled'].is_set():raise RunRejected('run cancelled')

    def send(data):
        check_cancelled()
        try:
            conn.sendall(data)
        except OSError as error:
            raise ClientGone(repr(error)) from error

    try:
        DIAGNOSTICS.mkdir(parents=True, exist_ok=True)
        work = Path(tempfile.mkdtemp(prefix='batch-run-', dir=DIAGNOSTICS))
        conn.settimeout(RECEIVE_TIMEOUT_SEC)
        stimulus_path = work / 'stimulus.txt'
        with open(stimulus_path, 'wb') as stimulus:
            received, pending = 0, rest
            while True:
                check_cancelled()
                lines = pending.split(b'\n')
                pending = lines.pop()
                for line in lines:
                    if received == rows:
                        raise RunRejected('input has more than the declared %d rows' % rows)
                    _validate_row(line, received)
                    stimulus.write(line + b'\n')
                    received += 1
                if received == rows:
                    if pending:
                        raise RunRejected('input has more than the declared %d rows' % rows)
                    break
                if len(pending) > MAX_INPUT_LINE_BYTES:
                    raise RunRejected('input row exceeds its maximum encoded length')
                try:
                    block = conn.recv(1 << 20)
                except OSError as error:
                    raise RunRejected('input failed after %d of %d rows: %r' % (received, rows, error))
                if not block:
                    raise RunRejected('input ended after %d of %d rows' % (received, rows))
                pending += block
        record.update(compile_model(work))
        record['actual_stimulus_sha256'] = _sha256(stimulus_path)
        record['bulk_input_bytes'] = stimulus_path.stat().st_size
        record['received_rows'] = received
        control['status']='packing'
        _pack_stimulus(stimulus_path,work/'stimulus.hex',control['cancelled'])
        conn.settimeout(SEND_TIMEOUT_SEC)
        with control['lock']:
            check_cancelled()
            with open(work/'model.stdout','wb')as stdout,open(work/'model.stderr','wb')as stderr:
                proc=subprocess.Popen(_model_argv(work),cwd=work,stdin=subprocess.DEVNULL,stdout=stdout,
                                      stderr=stderr,env=_environment(work),start_new_session=True)
            control['process']=proc
            control['status']='executing'
            record['model_launches'] += 1
            with LOCK:ACTIVE[token]=proc
        observed=None;pending=b'';exit_observed=False
        try:
            while True:
                check_cancelled()
                if observed is None and (work/'observed.txt').exists():
                    observed=open(work/'observed.txt','rb')
                block=b'' if observed is None else observed.read(1<<20)
                if block:
                    lines=(pending+block).split(b'\n');pending=lines.pop()
                    if len(pending)>4096:raise RuntimeError('oversized four-state output row')
                    output=[]
                    for line in lines:
                        match=SAMPLE_LINE.fullmatch(line)
                        if not match:raise RuntimeError('invalid four-state reference output row')
                        fields = qualify(dict(zip(ROW_OUTPUTS, (v.decode('ascii') for v in match.groups()))))
                        output.append(' '.join(fields[name] for name in ROW_OUTPUTS).encode('ascii').translate(UNKNOWN))
                    if sent+len(output)>rows:raise RuntimeError('reference netlist produced extra rows')
                    if output:
                        encoded=b'\n'.join(output)+b'\n'
                        output_digest.update(encoded)
                        send(encoded);sent+=len(output)
                code=proc.poll()
                if code is not None:
                    # An empty read can precede the producer's final flush.
                    # Only EOF read after an already observed exit is final.
                    if exit_observed and not block:break
                    exit_observed=True
                if select.select([conn],[],[],0)[0]:
                    extra=conn.recv(1,socket.MSG_PEEK)
                    if extra==b'':raise ClientGone('client disconnected during model execution')
                    if extra:raise RunRejected('input has more than declared rows')
                if not block:time.sleep(.025)
        finally:
            if observed is not None:observed.close()
        record['model_exit']=proc.returncode
        if pending or proc.returncode or sent!=rows:
            raise RuntimeError('reference netlist ended with invalid complete row count or process exit')
        final = {'ok': True, 'rows': sent, 'elapsed_seconds': round(time.monotonic() - started, 3)}
    except RunRejected as error:
        final = {'ok': False, 'error': str(error)[:300], 'rows': sent}
    except ClientGone as error:
        final = None
        record['client_gone'] = str(error)[:200]
    except Exception as error:
        # The detail (paths and tool output of the reference image) stays in the service log only.
        record['diagnostics'] = str(error)[:300]
        final = {'ok': False, 'error': 'reference run failed', 'infrastructure_failure': True, 'rows': sent}
    finally:
        cleaned = _cleanup_run(token, lease, proc, work)
        if not cleaned:
            final = {'ok':False,'error':'reference cleanup failed; use sessions to recover',
                     'infrastructure_failure':True,'cleanup_pending':token,'rows':sent}
        record.update(sent=sent, elapsed_seconds=round(time.monotonic() - started, 3),
                      output_sha256=output_digest.hexdigest(),
                      status=None if final is None else final['ok'],
                      error=None if final is None else final.get('error'), finished_at=time.time())
        _log(record)
        control['done'].set()
    finish(conn, final, final is not None and not final['ok'])


def _log(record):
    try:
        path = DIAGNOSTICS / 'batch-runs.jsonl'
        with LOCK:
            with open(path, 'a') as log:
                log.write(json.dumps(record) + '\n')
    except OSError:
        pass


def self_test():
    DIAGNOSTICS.mkdir(parents=True,exist_ok=True)
    work=Path(tempfile.mkdtemp(prefix='batch-self-test-',dir=DIAGNOSTICS));proc=None
    try:
        compile_model(work)
        row=' '.join('1'if name=='rst'else'0'for name in ROW_INPUTS)+'\n'
        (work/'stimulus.txt').write_text(row*3);_pack_stimulus(work/'stimulus.txt',work/'stimulus.hex')
        with open(work/'stdout','wb')as stdout,open(work/'stderr','wb')as stderr:
            proc=subprocess.Popen(_model_argv(work),cwd=work,stdin=subprocess.DEVNULL,
                                  stdout=stdout,stderr=stderr,env=_environment(work),start_new_session=True)
        proc.wait()
        with open(work/'observed.txt','rb')as observed:
            samples=[SAMPLE_LINE.fullmatch(observed.readline(4096).rstrip(b'\n'))for _ in range(3)]
            extra=observed.read(1)
        if proc.returncode or extra or not all(samples):
            raise RuntimeError('batch reference self-test failed')
    finally:
        _kill_group(proc);shutil.rmtree(work,ignore_errors=True)


def stop_all():
    """Cancel uploads as well as executing models; retain failed ownership."""
    close_all_pending()
