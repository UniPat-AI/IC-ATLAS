#!/usr/bin/env python3
"""Private complete-case comparison and bounded replay for the external pin boundary."""
import concurrent.futures
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from failure_types import CandidateError, InfrastructureError  # noqa: E402
from bounded_process import run_bounded  # noqa: E402
import subprocess

SUBMISSION = Path(os.environ.get('SUBMISSION', '/app/submission'))
GRADER = Path(os.environ.get('GRADER_DIR', '/opt/grader'))
REPORT = Path(os.environ.get('REPORT', '/logs/verifier/report.json'))
DRIVER = HERE / 'replay_tb.v'
EXPECTED_CASES = 49
AGENT_UID = 1000       # reads the package, as the agent left it
EVALUATOR_UID = 1002   # runs Yosys, Icarus Verilog and the model; it cannot read this directory or the hidden data

# Defaults are overridden by the exact actual mapped runtime profile.
DECLARED_CPUS = 64
DECLARED_MEMORY_MB = 32768
CASE_MEMORY_BYTES = 256 * 1024 ** 2
CASE_WALL_SEC = 120
REPLAY_BUDGET_SEC = 1500
CONTROL_WALL_SEC = 120
CONTROL_ROWS = 2000
WIDTHS = [8, 1, 1] + [8, 8, 8, 1, 1] * 8
ROW_BYTES = sum(WIDTHS) + len(WIDTHS)
ROW = re.compile(' '.join('[01xz]{%d}' % width for width in WIDTHS))


def read_rows(path, limit):
    """The trace lines of a file, or None when it is not a well-formed trace of at most `limit` lines."""
    try:
        with open(path, 'rb') as stream:
            data = stream.read(limit * ROW_BYTES + 1)
    except OSError:
        return None
    if len(data) > limit * ROW_BYTES or (data and not data.endswith(b'\n')):
        return None
    rows = data.decode('ascii', 'replace').split('\n')[:-1]
    return rows if all(ROW.fullmatch(row) for row in rows) else None


def load_cases():
    """The hidden cases with their expected rows; anything wrong with them is a fault of the task (no score)."""
    meta = json.loads((GRADER / 'cases.json').read_text())
    cases = meta['cases']
    ids = [case['id'] for case in cases]
    if len(ids) != EXPECTED_CASES or len(set(ids)) != len(ids):
        raise InfrastructureError('hidden corpus has the wrong case set')
    for case in cases:
        for key, name in (('stimulus_sha256', '.stim'), ('expected_sha256', '.expected')):
            path = GRADER / 'cases' / (case['id'] + name)
            if hashlib.sha256(path.read_bytes()).hexdigest() != case[key]:
                raise InfrastructureError('hidden data differs from its record: ' + path.name)
        case['stimulus'] = GRADER / 'cases' / (case['id'] + '.stim')
        case['expected'] = read_rows(GRADER / 'cases' / (case['id'] + '.expected'), case['cycles'])
        if case['expected'] is None or len(case['expected']) != case['cycles']:
            raise InfrastructureError('hidden data is malformed: ' + case['id'])
    return cases


def first_difference(got, expected):
    """Index of the first row with a compared bit that differs, or None. Bits the reference shows as x are not
    compared; anything else, also x or z from the design, must equal the reference."""
    for index, (have, want) in enumerate(zip(got, expected)):
        if have != want and any(w != 'x' and h != w for h, w in zip(have, want)):
            return index
    return None


def judge(case, trace):
    """(passed, detail) for the trace file of one finished simulation."""
    expected = case['expected']
    got = read_rows(trace, case['cycles'])
    if got is None:
        return False, 'trace missing or malformed'
    if len(got) != len(expected):
        return False, 'trace has %d of %d rows' % (len(got), len(expected))
    index = first_difference(got, expected)
    if index is not None:
        return False, 'row %d differs' % index
    return True, 'all %d rows match' % len(expected)


def replay(stimulus, model, directory, uid, wall):
    """Run the model on one stimulus in `directory`: (trace path, None) or (None, why the simulation failed)."""
    directory = Path(directory)
    stim = directory / 'in.stim'
    shutil.copyfile(stimulus, stim)
    if uid is not None:
        os.chown(stim, uid, uid)
        os.chown(directory, uid, uid)
    trace = directory / 'out.trace'
    code, output, _ = run_bounded(['vvp', '-n', str(model), '+stim=' + str(stim), '+out=' + str(trace)], cwd=directory,
                                  uid=uid, timeout=wall, merge_output=True, memory=CASE_MEMORY_BYTES)
    if code is None:
        return None, 'simulation exceeded %d s' % wall
    if code != 0 or b'REPLAY_DONE' not in output:
        return None, 'simulation ended early (exit %d)' % code
    return trace, None


def run_case(case, model, work, uid, deadline):
    record = {'name': case['id'], 'group': case['group'], 'evaluated': True, 'passed': False}
    left = deadline - time.monotonic()
    if left <= 0:
        record.update(evaluated=False, detail='not replayed: the %d s budget of all cases was used up' % REPLAY_BUDGET_SEC)
        return record
    directory = Path(tempfile.mkdtemp(prefix='case-', dir=work))
    try:
        trace, failure = replay(case['stimulus'], model, directory, uid, min(CASE_WALL_SEC, left))
        if failure is not None:
            record.update(detail=failure, failure='simulation')
        else:
            record['passed'], record['detail'] = judge(case, trace)
    finally:
        retained = directory / 'out.trace'
        if retained.is_file():
            record.update(output_trace_path=str(retained), output_trace_sha256=hashlib.sha256(retained.read_bytes()).hexdigest())
    return record


def replay_workers():
    """Cases at once: declared CPUs, limited by the CPUs of this process and the cgroup quota and by memory."""
    def read(path):
        try:
            return Path(path).read_text().split()
        except OSError:
            return None
    cpus = min(DECLARED_CPUS, len(os.sched_getaffinity(0)))
    fields = read('/sys/fs/cgroup/cpu.max')
    if fields and len(fields) == 2 and fields[0] != 'max':
        cpus = min(cpus, max(1, int(fields[0]) // int(fields[1])))
    quota, period = read('/sys/fs/cgroup/cpu/cpu.cfs_quota_us'), read('/sys/fs/cgroup/cpu/cpu.cfs_period_us')
    if quota and period and int(quota[0]) > 0:
        cpus = min(cpus, max(1, int(quota[0]) // int(period[0])))
    memory = DECLARED_MEMORY_MB
    for path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        fields = read(path)
        if fields and fields[0].isdigit() and int(fields[0]) < 1 << 60:
            memory = min(memory, int(fields[0]) // 1024 ** 2)
    return max(1, min(cpus, memory * 1024 ** 2 // CASE_MEMORY_BYTES))


def replay_cases(cases, model, work, uid):
    """{case id: record}. A trusted-side error ends the replay and is raised; a case failure is only recorded."""
    deadline = time.monotonic() + REPLAY_BUDGET_SEC
    order = sorted(cases, key=lambda case: -case['cycles'])  # longest first; ties keep the corpus order
    workers = replay_workers()
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(run_case, case, model, work, uid, deadline): case['id'] for case in order}
        done, _ = concurrent.futures.wait(futures, return_when=concurrent.futures.FIRST_EXCEPTION)
        records = {futures[future]: future.result() for future in done}
    return records, workers


def simulator_control(uid):
    """Diagnose trusted runtime faults independently of candidate cells."""
    directory=Path(tempfile.mkdtemp(prefix='control-'))
    try:
        interface=json.loads((HERE/'interface.json').read_text())
        ports=[];assigns=[]
        for direction,key in [('input','inputs'),('output','outputs')]:
            for name,width in interface[key].items():
                ports.append(direction+' '+('[%d:0] '%(width-1) if width>1 else '')+name)
                if direction=='output':assigns.append('assign %s=%d\'b0;'%(name,width))
        (directory/'dut.v').write_text('module dut('+','.join(ports)+');\n'+'\n'.join(assigns)+'\nendmodule\n')
        if uid is not None:os.chown(directory,uid,uid)
        argv=['/usr/bin/iverilog','-g2012','-s','tb','-o',str(directory/'sim.vvp'),str(directory/'dut.v'),str(DRIVER)]
        code,out,err=run_bounded(argv,cwd=directory,uid=uid,timeout=CONTROL_WALL_SEC,memory=CASE_MEMORY_BYTES,merge_output=True)
        if code!=0:raise InfrastructureError('trusted simulator control compile failed')
        stimulus=directory/'control.stim'
        stimulus.write_text(('0 0 00'+' 00000000'*4+'\n')*CONTROL_ROWS)
        run=directory/'run';run.mkdir()
        trace,failure=replay(stimulus,directory/'sim.vvp',run,uid,CONTROL_WALL_SEC)
        rows=read_rows(trace,CONTROL_ROWS) if trace is not None else None
        zero=' '.join('0'*w for w in WIDTHS)
        if failure is not None or rows is None or rows!=[zero]*CONTROL_ROWS:
            raise InfrastructureError(failure or 'trusted control trace differs')
    finally:
        shutil.rmtree(directory,ignore_errors=True)


def rejected(cases, reason):
    return {'status': 'candidate_rejected', 'score': 0.0, 'reason': reason[:4000], 'total': len(cases), 'passed': 0,
            'cases': [{'name': case['id'], 'passed': False, 'evaluated': False} for case in cases]}

