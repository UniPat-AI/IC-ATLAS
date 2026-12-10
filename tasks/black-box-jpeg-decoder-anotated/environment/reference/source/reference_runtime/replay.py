"""Stateless native batch replay of the documented full-width two-phase pin trace."""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import selectors
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time
import select
import socket
from output_qualification import qualify_words
from instance_quota import INSTANCE_QUOTA

from bundle_compile import CompilationSources, compilation_options

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / 'native_backend-runtime.json').read_text())
INTERFACE = json.loads((HERE / 'interface.json').read_text())
CLOCK = 'clk'
ROW_INPUTS = [name for name in INTERFACE['inputs'] if name != CLOCK]
OUTPUTS = INTERFACE['outputs']
TESTBENCH = HERE / 'replay_tb.v'
# sha256 of the black-box batch driver; replay_tb.v must be exactly that driver.
TESTBENCH_SHA256 = 'b6287d7298baa8e681e18fda5fc853dad93bcdb2722e2ef1458e294866fb87e0'
REFERENCE = Path(CONFIG['reference_directory'])
TOOL_PREFIX = CONFIG['tool_authority']['install_prefix']
DIAGNOSTICS = Path(os.environ.get('REFERENCE_DIAGNOSTICS', '/scratch/reference'))

MAX_ROWS = None
RUN_TIMEOUT = None
SOCKET_TIMEOUT = None
COMPILE_TIMEOUT = None
MAX_RUNS = 1                # runs executing at once; further requests are refused until one ends
DIAGNOSTIC_LOG_LIMIT = None


RESPONSE_INPUTS = []
OUTPUT_ORDER = ['output0', 'output1', 'output2', 'output3', 'output4', 'output5', 'output6', 'output7', 'output8', 'output9', 'sram0_we', 'sram0_addr', 'sram0_wdata', 'sram1_we', 'sram1_waddr', 'sram1_raddr', 'sram1_wdata', 'sram2_we', 'sram2_waddr', 'sram2_raddr', 'sram2_wdata', 'sram3_we', 'sram3_waddr', 'sram3_raddr', 'sram3_wdata', 'sram0_rdata', 'sram1_rdata', 'sram2_rdata', 'sram3_rdata']
ROW = re.compile(rb'[0-9a-fA-F]{10}')
MAX_ROW_BYTES = 10
SAMPLE = re.compile(rb'J (-?[0-9]+) ([LH]) ' + b' '.join(b'[01xz]{%d}' % width for width in [*[INTERFACE['inputs'][pin] for pin in RESPONSE_INPUTS], *OUTPUTS.values()]))
FINISH = re.compile(rb'[^\s:]+:[0-9]+: \$finish called at [0-9]+ \([0-9]+[munpf]?s\)')

NATIVE_RECORD_BYTES = sum(INTERFACE['inputs'][pin] for pin in RESPONSE_INPUTS) + sum(OUTPUTS.values()) + len(RESPONSE_INPUTS) + len(OUTPUTS) + 64
CONTROL = {}
LOCK = threading.Lock()
RUNS = {}   # token -> vvp process, or None while the run is receiving rows / compiling
WORK = {}   # token -> the run's private directory
PENDING = {}  # recoverable cleanup; retains exact process, lease and work directory


class Refused(Exception):
    """The request or its rows are invalid; reported to the client as an ordinary error."""


class ClientGone(Exception):
    pass


def _reap_managed(proc):
    if proc is None:
        return
    if proc.poll() is None:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    proc.wait(timeout=10)
    if proc.poll() is None:
        raise RuntimeError('owned batch process remains live')
    if proc.stdout is not None:
        proc.stdout.close()


def _cleanup_run(token, lease, proc, work):
    try:
        _stop_input(token)
        _reap_managed(proc)
    except BaseException:
        with LOCK:
            prior=PENDING.get(token)
            PENDING[token]={'lease':lease,'proc':proc,'work':work,
                'created':prior['created'] if prior else time.monotonic(),
                'lock':prior['lock'] if prior else threading.RLock()}
            RUNS[token]=proc
            if work is not None:WORK[token]=work
        return False
    if work is not None:
        shutil.rmtree(work,ignore_errors=True)
    with LOCK:
        PENDING.pop(token,None);RUNS.pop(token,None);WORK.pop(token,None);CONTROL.pop(token,None)
    lease.release()
    return True


def pending_sessions():
    with LOCK:
        now=time.monotonic()
        return [{'session':token,'cleanup_pending':True,'operation':'run','time_fs':0,
                 'idle_seconds':round(now-entry['created'],1)}for token,entry in PENDING.items()]


def close_pending(token):
    with LOCK:entry=PENDING.get(token)
    if entry is None:return False
    with entry['lock']:
        with LOCK:
            if token not in PENDING:return True
        if not _cleanup_run(token,entry['lease'],entry['proc'],entry['work']):
            raise RuntimeError('batch cleanup remains pending; retry close')
    return True


def close_all_pending():
    with LOCK:tokens=list(PENDING)
    return sum(bool(close_pending(token))for token in tokens)


def info():
    with LOCK:
        active = len(RUNS)
    return dict(max_rows=MAX_ROWS, timeout_sec=RUN_TIMEOUT, socket_idle_timeout_sec=SOCKET_TIMEOUT,
                max_concurrent=MAX_RUNS, active=active, max_file_bytes=None, max_samples=None,
                log_bytes_limit=None, log_buffer_bytes=16777216, request_bytes_limit=16777216,
                row_format='host40-hex-v2',
                host_fields=['rst', 'input0', 'input1', 'input4', 'input3', 'input2'],
                host_widths=[1, 1, 32, 4, 1, 1], response_order=RESPONSE_INPUTS,
                output_order=list(OUTPUTS), sram_read_data_outputs=['sram0_rdata', 'sram1_rdata', 'sram2_rdata', 'sram3_rdata'],
                row_period_ns=10, host_drive_ns=[0], sample_ns=[4,7],
                scheduled_clk_values=[[0,0],[5,1],[10,0]],
                output_row_format='phase_L_or_H_then_fullwidth_output_binary_words',
                state='fresh model per run')


def check_row(line, number):
    if ROW.fullmatch(line) is None:
        raise Refused('stimulus row %d must be exactly one 10-digit hex word' % number)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def _tool(path):
    return str(path).replace(CONFIG['tool_authority']['install_prefix'], TOOL_PREFIX, 1)


def verified_plan():
    """Check accepted gate sources, fixed cells, actual batch executable and native tools."""
    reference = REFERENCE.resolve()
    sources = [(REFERENCE / name).resolve() for name in CONFIG['ordered_sources']]
    for name, expected in CONFIG['original_files'].items():
        path = REFERENCE / name
        if path.is_symlink() or not path.resolve().is_relative_to(reference) or _sha256(path) != expected:
            raise RuntimeError('pinned reference source changed: ' + name)
    for name, expected in CONFIG['runtime_files'].items():
        if _sha256(HERE / name) != expected:
            raise RuntimeError('qualified reference runtime changed: ' + name)
    for path, expected in CONFIG['tool_files'].items():
        if _sha256(_tool(path)) != expected:
            raise RuntimeError('qualified reference toolchain changed: ' + path)
    if _sha256(TESTBENCH) != TESTBENCH_SHA256:
        raise RuntimeError('replay testbench differs from the grader testbench')
    if _sha256(REFERENCE/'manifest.json') != CONFIG['manifest_sha256']:
        raise RuntimeError('reference hardware binding changed')
    model = REFERENCE/CONFIG['batch_model']['path']
    if model.is_symlink() or _sha256(model) != CONFIG['batch_model']['sha256']:
        raise RuntimeError('qualified gate model changed')
    plan = CompilationSources(sources, [REFERENCE / name for name in CONFIG['include_dirs']], CONFIG['defines'],
                              [REFERENCE / name for name in CONFIG['original_files']])
    return plan


def active_sessions():
    with LOCK:
        return [{'session': token, 'operation': 'run', 'cleanup_pending': False,
                 'phase': control['phase'], 'rows_received': control['received'],
                 'samples_sent': control['sent'], 'time_fs': control['sent'] // 2 * 10000000}
                for token, control in CONTROL.items() if token not in PENDING]


def cancel_run(token):
    with LOCK:
        control = CONTROL.get(token)
        process = RUNS.get(token)
    if control is None:
        return False
    control['cancelled'] = True
    control['stop'].set()
    try:
        control['conn'].shutdown(socket.SHUT_RDWR)
    except OSError:
        pass
    if process is not None and process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    return True


def _stop_input(token):
    with LOCK:
        control = CONTROL.get(token)
    if control is None:
        return
    control['stop'].set()
    try:
        control['conn'].shutdown(socket.SHUT_RD)
    except OSError:
        pass
    receiver = control.get('receiver')
    if receiver is not None and receiver is not threading.current_thread():
        receiver.join(timeout=10)
        if receiver.is_alive():
            raise RuntimeError('owned batch input thread remains active; retry close')


def start(conn, request, rest):
    if set(request) != {'op', 'rows'}:
        raise ValueError('a run request has exactly the fields op and rows')
    rows = request['rows']
    if rows is not None and (type(rows) is not int or rows < 1):
        raise ValueError('rows must be a positive integer, or null for an EOF-terminated stream')
    lease = INSTANCE_QUOTA.acquire('batch')
    token = secrets.token_hex(8)
    control = {'conn': conn, 'stop': threading.Event(), 'done': threading.Event(),
        'phase': 'opening', 'received': 0, 'sent': 0, 'cancelled': False,
        'receiver': None, 'receiver_error': None}
    with LOCK:
        RUNS[token] = None
        CONTROL[token] = control
    try:
        threading.Thread(target=_serve, args=(conn, rest, rows, token, lease, control),
                         name='run-' + token, daemon=True).start()
    except BaseException:
        with LOCK:
            RUNS.pop(token, None)
            CONTROL.pop(token, None)
        lease.release()
        raise


def _environment(work):
    return {'PATH': str(Path(_tool(TOOL_PREFIX + '/bin'))) + ':/usr/bin:/bin',
            'TMPDIR': str(work), 'HOME': str(work), 'LC_ALL': 'C'}


def _receive_rows(conn, rest, rows, process, control):
    pending = rest
    control['phase'] = 'receiving'
    try:
        while not control['stop'].is_set():
            while b'\n' in pending:
                line, pending = pending.split(b'\n', 1)
                received = control['received']
                if rows is not None and received >= rows:
                    raise Refused('input exceeds its declared row count')
                check_row(line, received)
                # The compiled native driver uses a real unsigned 64-bit ps
                # clock. This is its representation, not a usage quota.
                if (received + 1) * 10000 >= 1 << 64:
                    raise Refused('time exceeds native simulator representation')
                value = memoryview(line + b'\n')
                while value:
                    written = process.stdin.write(value)
                    if not written:
                        raise RuntimeError('native input pipe ended')
                    value = value[written:]
                control['received'] = received + 1
                if rows is not None and control['received'] == rows:
                    if pending:
                        raise Refused('input exceeds its declared row count')
                    return
            if len(pending) > MAX_ROW_BYTES:
                raise Refused('stimulus row differs from its fixed field widths')
            block = conn.recv(1 << 20)
            if not block:
                if pending:
                    raise Refused('incomplete stimulus row')
                if rows is not None and control['received'] != rows:
                    raise Refused('input ended before its declared row count')
                if control['received'] == 0:
                    raise Refused('the stimulus has no rows')
                return
            pending += block
    except BaseException as error:
        control['receiver_error'] = error
        control['stop'].set()
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    finally:
        process.stdin.close()


def _serve(conn, rest, rows, token, lease, control):
    started = time.monotonic()
    sent = 0
    process = work = final = detail = None
    code = None
    stderr_tail = b''
    try:
        conn.settimeout(None)
        work = Path(tempfile.mkdtemp(prefix='replay-run-'))
        with LOCK:
            WORK[token] = work
        verified_plan()
        model = REFERENCE / CONFIG['batch_model']['path']
        if control['stop'].is_set():
            raise ClientGone('batch was cancelled during construction')
        with (work / 'vvp.stderr').open('wb') as stderr:
            # -i flushes native stdout; -n preserves noninteractive stop
            # semantics. The verified compiled model/driver bytes are reused.
            process = subprocess.Popen([_tool(TOOL_PREFIX + '/bin/vvp'), '-n', '-i',
                str(model), '+INPUT=/dev/stdin'], cwd=work, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=stderr, bufsize=0,
                env=_environment(work), start_new_session=True)
        with LOCK:
            RUNS[token] = process
        if control['stop'].is_set():
            raise ClientGone('batch was cancelled during construction')
        receiver = threading.Thread(target=_receive_rows, args=(conn, rest, rows, process, control), daemon=True)
        control['receiver'] = receiver
        receiver.start()
        pending = b''
        finished = False
        descriptor = process.stdout.fileno()
        with selectors.DefaultSelector() as selector:
            selector.register(descriptor, selectors.EVENT_READ)
            poller = select.poll()
            poller.register(conn, select.POLLHUP | select.POLLERR)
            while True:
                if control['receiver_error'] is not None:
                    raise control['receiver_error']
                if control['cancelled'] or poller.poll(0):
                    raise ClientGone('batch client disconnected or cancelled')
                if not selector.select(1.0):
                    continue
                block = os.read(descriptor, 1 << 20)
                if not block:
                    break
                lines = (pending + block).split(b'\n')
                pending = lines.pop()
                if len(pending) > NATIVE_RECORD_BYTES:
                    raise RuntimeError('native record differs from its fixed public widths')
                output = []
                for line in lines:
                    if not finished and SAMPLE.fullmatch(line):
                        fields = line.split()
                        index = sent + len(output)
                        # The original private diagnostic cycle integer wraps;
                        # public L/H rows have no cycle counter or usage limit.
                        native_cycle = ((index // 2 + (1 << 31)) % (1 << 32)) - (1 << 31)
                        if int(fields[1]) != native_cycle or fields[2] != (b'L' if index % 2 == 0 else b'H'):
                            raise RuntimeError('native sample phase/order mismatch')
                        words, _ = qualify_words([word.decode('ascii') for word in fields[3 + len(RESPONSE_INPUTS):]])
                        output.append(fields[2] + b' ' + ' '.join(words).replace('z', 'x').encode('ascii') + b'\n')
                    elif not finished and FINISH.fullmatch(line):
                        finished = True
                    else:
                        raise RuntimeError('unexpected reference model output')
                if output:
                    control['phase'] = 'running'
                    conn.sendall(b''.join(output))
                    sent += len(output)
                    control['sent'] = sent
        receiver.join()
        if control['receiver_error'] is not None:
            raise control['receiver_error']
        code = process.wait()
        actual_rows = control['received']
        if pending or code != 0 or sent != actual_rows * 2 or not finished:
            raise RuntimeError('reference model ended without its complete sample stream')
        final = {'ok': True, 'rows': actual_rows, 'samples': sent,
                 'elapsed_seconds': round(time.monotonic() - started, 3)}
    except Refused as error:
        final = {'ok': False, 'error': str(error)[:300], 'rows': control['received'], 'samples': sent}
    except ClientGone:
        final = None
    except Exception as error:
        detail = '%s: %s' % (type(error).__name__, str(error)[-2000:])
        final = {'ok': False, 'error': 'reference batch run failed',
                 'infrastructure_failure': True, 'rows': control['received'], 'samples': sent}
    finally:
        if process is not None and process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if work is not None:
            try:
                with (work / 'vvp.stderr').open('rb') as stream:
                    stream.seek(0, os.SEEK_END)
                    stream.seek(max(0, stream.tell() - 500))
                    stderr_tail = stream.read(500)
            except OSError:
                pass
        if not _cleanup_run(token, lease, process, work):
            final = {'ok': False, 'error': 'batch cleanup is pending; use sessions and close',
                     'infrastructure_failure': True, 'cleanup_pending': token,
                     'rows': control['received'], 'samples': sent}
        if process is not None and process.poll() is not None:
            code = process.returncode
        _record({'token': token, 'rows': control['received'], 'sent': sent, 'model_exit': code,
            'status': None if final is None else final['ok'], 'client_gone': final is None,
            'elapsed_seconds': round(time.monotonic() - started, 3), 'detail': detail,
            'stderr_tail': stderr_tail.decode(errors='replace')})
    try:
        if final is not None:
            conn.sendall(json.dumps(final).encode() + b'\n')
    except OSError:
        pass
    finally:
        conn.close()
        control['done'].set()


def _record(entry):
    try:
        DIAGNOSTICS.mkdir(parents=True, exist_ok=True)
        with (DIAGNOSTICS / 'replay-runs.jsonl').open('a') as stream:
            json.dump(entry, stream)
            stream.write('\n')
    except OSError:
        pass


def stop_all():
    with LOCK:
        entries = list(CONTROL.items())
    for token, control in entries:
        cancel_run(token)
    for token, control in entries:
        if not control['done'].wait(10):
            raise RuntimeError('batch shutdown cleanup is pending')
    close_all_pending()
