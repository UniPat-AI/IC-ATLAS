"""Read-only case-outcome classification after an event producer wrote its receipt.

The caller pins its actual model profile and the independently rendered complete
source/payload digests. No simulation, output comparison or power is performed.
"""
import hashlib
import json
import math
from pathlib import Path
import re


def sha(p):
    with Path(p).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def checked(ref):
    if type(ref)is not dict or not isinstance(ref.get('path'),str):raise ValueError('artifact reference required')
    p=Path(ref['path'])
    if not p.is_absolute() or not p.is_file() or p.is_symlink() or sha(p)!=ref.get('sha256'):
        raise ValueError('actual artifact changed or is not a regular absolute file')
    return p.resolve()


def classify_case(execution_ref,profile_ref,*,expected_normalized_source_sha256,expected_stimulus_sha256,expected_case_timeout_sec=None,expected_case_uid=None):
    """Return completed/candidate_failure/infrastructure_error; never mark F pass.

    Expected digests are trusted renderer outputs recorded before launch. A clean
    owned per-case timeout is a failed candidate case only with the trusted
    configured budget and matching isolated-runner evidence. Unknown exits
    are infrastructure errors; complete comparisons remain the caller's work.
    Changed inputs/tools, failed cleanup, signals, missing receipts and trusted
    TB/input/plugin failures remain infrastructure errors. Caller exceptions
    before the execution receipt exists also remain infrastructure errors.
    """
    try:
        ep=checked(execution_ref);profile=json.loads(checked(profile_ref).read_text());r=json.loads(ep.read_text())
        if type(profile)is not dict or type(r)is not dict:raise ValueError('model profile and execution must be objects')
        if r.get('format')!='chip-direct-netlist-event-execution-v1':raise ValueError('not an actual event execution')
        for ref in (profile['model'],profile['vvp'],profile['plugin'],profile['compile_receipt']):checked(ref)
        if r['compiled_model']!=profile['model'] or r['compile_receipt']!=profile['compile_receipt'] or r['plugin']!=profile['plugin']:
            raise ValueError('actual compile/runtime identity differs from trusted profile')
        comp=json.loads(checked(profile['compile_receipt']).read_text())
        if (type(comp)is not dict or type(comp.get('exit_code'))is not int or comp['exit_code']!=0 or comp.get('timed_out')is not False
                or comp.get('inputs_unchanged')is not True or comp.get('cleanup_errors',[])!=[]):
            raise ValueError('trusted compilation did not complete cleanly')
        if (r.get('inputs_unchanged')is not True or r.get('no_state_initialization')is not True
                or r.get('cleanup_errors',[])!=[] or type(r.get('timed_out'))is not bool
                or type(r.get('exit_code'))is not int):
            raise ValueError('changed inputs, failed cleanup or malformed execution status')
        source=checked(r['normalized_source_events']);stim=checked(r['stimulus'])
        if sha(source)!=expected_normalized_source_sha256 or sha(stim)!=expected_stimulus_sha256:
            raise ValueError('complete original renderer inputs differ from prelaunch identity')
        cwd=Path(r['cwd']).resolve(strict=True)
        if cwd!=ep.parent:raise ValueError('receipt and actual case cwd differ')
        plugin=checked(profile['plugin']);argv=r['argv'];prefix=[profile['vvp']['path'],'-n','-M',str(plugin.parent),'-m',plugin.stem,profile['model']['path']]
        if type(argv)is not list or argv[:7]!=prefix:raise ValueError('actual runtime argv role mismatch')
        args={}
        for token in argv[7:]:
            if not isinstance(token,str) or not token.startswith('+') or '='not in token:raise ValueError('untrusted runtime option')
            key,value=token[1:].split('=',1)
            if key in args:raise ValueError('duplicate runtime argument')
            args[key]=value
        if not {'INPUT','OUTPUT'}<=set(args) or set(args)-{'INPUT','OUTPUT','FINISH_TIME_FS','OWN_VCD','OWN_START_FS'}:
            raise ValueError('event producer argv has missing/foreign roles')
        def absolute(value):
            p=Path(value);return (p if p.is_absolute()else cwd/p).resolve()
        if absolute(args['INPUT'])!=stim:raise ValueError('actual INPUT path differs')
        out=absolute(args['OUTPUT'])
        if out.parent!=cwd or out==stim or out in (source,checked(profile['model'])):raise ValueError('observed output role aliases source/model')
        if 'output'in r and checked(r['output'])!=out:raise ValueError('actual output path/hash differs')
        if r.get('owned_process_tree_reaped') is not True or r.get('runtime_source_sha256') not in {
                'a8b2ffc134d04db97428f42933adb7795054e7ff0b61ab1a1823905ba20fd34f',
                'f3da541ff130f719fe6a1379bc76fef780e387ffa4997df42bf1d28b4d44437c'}:
            raise ValueError('qualified isolated runtime cleanup receipt required')
        actual=json.loads(checked(r['runtime_receipt']).read_text())
        if type(actual)is not dict:raise ValueError('isolated runtime receipt must be an object')
        legacy_path=cwd/'case-replay-execution.json'
        if not legacy_path.is_file()or legacy_path.is_symlink():raise ValueError('original legacy case receipt absent')
        legacy=json.loads(legacy_path.read_text())
        if type(legacy)is not dict:raise ValueError('original legacy case receipt must be an object')
        for field in ('argv','cwd','compiler_uid','exit_code','timed_out','cleanup_errors','elapsed_seconds',
                'stdout_sha256','stderr_sha256','cleanup_scope','owned_process_tree_reaped','runtime_receipt','runtime_source_sha256'):
            if (field not in legacy or field not in r or type(legacy[field])is not type(r[field])or legacy[field]!=r[field]):
                raise ValueError('original legacy and event receipt differ: '+field)
        if (actual.get('format')!='chip-bounded-subtree-runtime-v1'
                or actual.get('runtime_sha256')!=r['runtime_source_sha256']
                or actual.get('argv')!=r['argv'] or actual.get('cwd')!=r['cwd']
                or type(actual.get('exit_code'))is not int or actual.get('exit_code')!=r['exit_code'] or actual.get('timed_out')is not r['timed_out']
                or actual.get('owned_process_tree_reaped')is not True
                or actual.get('owned_remaining')!=[] or actual.get('cleanup_errors')!=[]):
            raise ValueError('actual isolated runtime disagrees with event receipt')
        if (actual.get('execution_policy')!='inherited_file_stdio_v1'
                or actual.get('subreaper_isolated_per_call')is not True
                or actual.get('owned_process_group_reaped')is not True):
            raise ValueError('isolated owned event-case execution policy differs')
        uid=r.get('compiler_uid')
        if (type(uid)is not int or uid<0 or type(comp.get('compiler_uid'))is not int
                or comp['compiler_uid']!=uid or type(actual.get('tool_uid'))is not int or actual['tool_uid']!=uid):
            raise ValueError('trusted compiler/event/native user identity differs')
        if expected_case_uid is not None and (type(expected_case_uid)is not int or expected_case_uid<0 or uid!=expected_case_uid):
            raise ValueError('case user differs from trusted task configuration')
        cancel=actual.get('cancel_signal')
        if cancel is not None and (type(cancel)is not int or cancel!=0):
            raise ValueError('outer cancellation is not a candidate case failure')
        forbidden=('cancel_signal','external_signal','guard_triggered','resource_guard_triggered','oom','oom_killed','supervisor_error')
        if any(item.get(key)for item in (legacy,r,actual)for key in forbidden):
            raise ValueError('outer cancellation, guard, OOM or supervisor failure')
        limits=actual.get('limits')
        if type(limits)is not dict:raise ValueError('isolated case budget schema differs')
        seconds=limits.get('timeout_sec')
        def positive_seconds(value):
            return type(value)in(int,float) and math.isfinite(value) and value>0
        if not positive_seconds(seconds):raise ValueError('isolated case budget is not positive finite seconds')
        if expected_case_timeout_sec is not None and (not positive_seconds(expected_case_timeout_sec)
                or seconds!=expected_case_timeout_sec):
            raise ValueError('isolated case budget differs from trusted task configuration')
        texts=[]
        for field in ('stdout','stderr'):
            if field in r:log=checked(r[field])
            else:log=cwd/('case-replay.'+field)
            if not log.is_file() or sha(log)!=r.get(field+'_sha256'):
                raise ValueError('actual native diagnostics absent or changed')
            texts.append(log.read_text(errors='replace'))
        diagnostics='\n'.join(texts)
        infrastructure_markers=(r'capture boundary absent|case paths absent|case open failed|invalid trusted event record|backward physical time|invalid operation',
            r'(?i)unable to (?:open|find|load)|cannot open|can.t open|failed to (?:open|load)|invalid option|vpi.*(?:not found|failed|error)')
        if any(re.search(pattern,diagnostics)for pattern in infrastructure_markers):raise ValueError('trusted input/TB/plugin/tool failure in original diagnostics')
        code=r['exit_code']
        if r['timed_out']:
            elapsed=actual.get('seconds')
            if (expected_case_timeout_sec is None or expected_case_uid is None or actual.get('status')!='failed'
                    or actual.get('error_type')!='TimeoutExpired'
                    or limits!={'timeout_sec':expected_case_timeout_sec}
                    or type(elapsed)not in(int,float) or not math.isfinite(elapsed) or elapsed<seconds):
                raise ValueError('strict owned task-defined per-case timeout is not proven')
            event_elapsed=r.get('elapsed_seconds')
            if type(event_elapsed)not in(int,float) or not math.isfinite(event_elapsed) or event_elapsed<seconds:
                raise ValueError('event receipt does not establish the configured case deadline')
            pid=actual.get('pid');start=actual.get('pid_start_ticks');owned=actual.get('owned_pid_start_ticks')
            if (type(pid)is not int or pid<=0 or type(start)is not int or start<=0
                    or type(owned)is not dict or type(owned.get(str(pid)))is not int or owned[str(pid)]!=start):
                raise ValueError('owned case tool PID/start binding is absent')
            signals=actual.get('signals')
            if type(signals)is not list:raise ValueError('owned timeout cleanup signal schema differs')
            for sent in signals:
                if (type(sent)is not dict or type(sent.get('signal'))is not int or sent['signal']not in(9,15)
                        or type(sent.get('pid'))is not int or type(sent.get('start'))is not int
                        or owned.get(str(sent['pid']))!=sent['start']):
                    raise ValueError('timeout cleanup signal PID/start identity differs')
            if actual.get('log')!=str(cwd/'case-replay.stdout'):
                raise ValueError('owned timeout stdout transport differs')
            return dict(format='chip-event-case-classification-v1',category='candidate_failure',passed=False,reason='owned_case_budget_exhausted',execution=execution_ref)
        if code<0:raise ValueError('native process terminated by signal')
        if code>0:raise ValueError('unexpected positive native simulator exit without supported candidate diagnosis')
        if actual.get('status')!='passed' or actual.get('error_type')is not None:
            raise ValueError('isolated native execution did not finish successfully')
        if r.get('completed_original_events')is not True or 'output'not in r:
            raise ValueError('successful simulator exit omitted trusted completion/output')
        return dict(format='chip-event-case-classification-v1',category='completed',passed=None,reason='original_comparator_still_required',execution=execution_ref)
    except (ValueError,KeyError,TypeError,OSError,json.JSONDecodeError) as error:
        return dict(format='chip-event-case-classification-v1',category='infrastructure_error',passed=None,reason=str(error),execution=execution_ref)
