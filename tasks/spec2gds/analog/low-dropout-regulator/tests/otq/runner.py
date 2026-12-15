"""Root-only checkpoint evaluation with independent OTQ and native final scores."""
import fcntl
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ArtifactError, loads, read_json, regular_copy, sha, trusted_directory, write_json
from history_core import digest_json, evaluation_identity
from timing import read_agent_interval
from scoring import admission, aggregate, point_report

TESTS = Path('/tests')
PRIVATE = Path('/var/lib/ic_atlas/analog_cpu_end')
OUTPUT = Path('/logs/verifier')
LEDGER = Path('/var/lib/ic_atlas/stamps.jsonl')


def verify_sources():
    manifest = read_json(TESTS / 'native_manifest.json')
    for name, expected in manifest.items():
        path = TESTS / name
        if path.is_symlink() or sha(path) != expected:
            raise ValueError('native source changed: ' + name)
    return digest_json(manifest)


def freeze(config):
    interval = read_agent_interval()
    ledger = LEDGER
    trusted_directory(ledger.parent)
    info = ledger.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
            or info.st_nlink != 1 or info.st_size > 16 << 20):
        raise ValueError('untrusted root ledger')
    text = ledger.read_text()
    if text and not text.endswith('\n'):
        raise ValueError('partial root ledger record')
    ledger_sha = sha(ledger)
    path = PRIVATE / 'frozen.json'
    if path.exists():
        frozen = read_json(path)
        if frozen['interval'] != interval or frozen['ledger_sha256'] != ledger_sha:
            raise ValueError('sealed interval or ledger changed')
        for point in [*frozen['inventory']['admitted'], frozen['final']]:
            if point.get('frozen_path') and sha(point['frozen_path']) != point['input_artifact_sha256']:
                raise ValueError('frozen input changed')
        return frozen
    inventory = admission([loads(line) for line in text.splitlines()], config, interval)
    for point in inventory['admitted']:
        target = PRIVATE / 'inputs' / str(point['stamp']['seq']) / 'layout.gds'
        try:
            regular_copy(point['stamp']['path'], target,
                         expected=point['input_artifact_sha256'], limit=config['storage_bytes'])
            point['frozen_path'] = str(target)
        except ArtifactError as error:
            point['archive_error'] = str(error)
    final = dict(iter='final', checks=None)
    target = PRIVATE / 'inputs/final/layout.gds'
    try:
        final['input_artifact_sha256'] = regular_copy('/app/layout.gds', target, limit=config['storage_bytes'])
        final['frozen_path'] = str(target)
    except ArtifactError as error:
        final['archive_error'] = str(error)
    frozen = dict(interval=interval, ledger_sha256=ledger_sha, inventory=inventory, final=final)
    write_json(path, frozen)
    return frozen


def run_native(point, destination, timeout):
    existing = destination / 'native.json'
    if existing.exists():
        result = read_json(existing)
        if result['artifact_sha256'] != point['input_artifact_sha256']:
            raise ValueError('native measurement input changed')
        expected_sources = {name: sha(TESTS / name) for name in
                            ('verify_lib.py', 'perf_lib.py', 'continuous_score.py', 'candidate_fault.py')}
        if (result.get('final_scoring_policy') != 'direct-ratio-product-qualification-v3'
                or result.get('native_sources') != expected_sources):
            raise ValueError('cached native scoring policy or source changed; use a fresh grading output')
        return result
    if destination.exists():
        raise ValueError('incomplete native attempt retained: ' + str(destination))
    log = destination.with_suffix('.log')
    with log.open('x') as stream:
        process = subprocess.Popen([sys.executable, '-I', str(TESTS / 'otq/native.py'), 'measure',
            '--tests', str(TESTS), '--gds', point['frozen_path'], '--output', str(destination)],
            stdout=stream, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            status = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            raise ValueError('native verifier deadline exceeded; candidate fault is not established')
    result = read_json(existing)
    if status not in (0, 65) or (status == 0) != (result['grading_status'] == 'complete'):
        raise ValueError('native process status differs from its complete record')
    if result['artifact_sha256'] != point['input_artifact_sha256']:
        raise ValueError('native report GDS mismatch')
    return result


def evaluate(config, frozen):
    import continuous_score
    policy = read_json(TESTS / 'check_policy.json')
    policy_sha = digest_json(policy)
    fixed = dict(native_source=verify_sources(), reference_gds=sha(TESTS / 'reference_layout.gds'),
                 runtime=digest_json({path.name: sha(path) for path in sorted((TESTS / 'otq').glob('*.py'))}),
                 config=sha(TESTS / 'otq_config.json'))
    history, seen = [], {}
    admitted = frozen['inventory']['admitted']
    for point in admitted:
        point['evaluation_id'] = evaluation_identity(point['input_artifact_sha256'], policy_sha, fixed)
        key = ('raw', point['input_artifact_sha256'])
        if point.get('frozen_path'):
            try:
                proof, _ = continuous_score._gds_identity(point['frozen_path'])
                key = ('gds_timestamp_only', proof['timestamp_normalized_sha256'])
                point['content_identity'] = proof
            except ValueError:
                pass
        if key in seen:
            point['duplicate_of'] = seen[key]['iter']
        else:
            history.append(point)
            seen[key] = point
    final = frozen['final']
    native_root = OUTPUT / 'native'
    native_root.mkdir(exist_ok=True)
    binding = OUTPUT / 'evaluation_inputs.json'
    if binding.exists() and read_json(binding) != fixed:
        raise ValueError('evaluation context changed')
    write_json(binding, fixed)
    # Every unique historical point and the exact final get the original native
    # grade. No old baseline scalar or previous job observation is reused.
    for point in [*history, final]:
        if not point.get('frozen_path'):
            continue
        try:
            native = run_native(point, native_root / str(point['iter']), config['native_timeout_sec'])
            point['checks'] = point_report(point, native, policy_sha, fixed)
            point['native'] = native
        except (OSError, ValueError, KeyError, TypeError) as error:
            if point is final:
                raise
            point['measurement_error'] = f'{type(error).__name__}: {error}'
        write_json(OUTPUT / 'history_inventory.json', frozen)
    result = aggregate(config, policy, history, final, frozen['interval'], len(admitted), len(admitted) - len(history))
    result['history_inventory'] = frozen
    return result


def main():
    if os.geteuid() != 0 or not Path('/.dockerenv').exists():
        raise SystemExit('verifier must run as root inside its task container')
    trusted_directory(Path('/var/lib/ic_atlas'))
    PRIVATE.mkdir(mode=0o700, exist_ok=True)
    trusted_directory(PRIVATE)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    if OUTPUT.is_symlink():
        raise ValueError('verifier output is a symlink')
    with (PRIVATE / 'grade.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            config = read_json(TESTS / 'otq_config.json')
            if (config['trajectory_axis'] != 'agent_cpu_end_v1' or config['work_budget_enabled'] is not False
                    or config['work_slot_cpu_s'] != 0):
                raise ValueError('inconsistent CPU policy')
            verify_sources()
            frozen = freeze(config)
            for key in list(os.environ):
                if key.startswith(('PERF_', 'IC_ATLAS_', 'PYTHON')):
                    os.environ.pop(key)
            os.environ.update(PDK_ROOT='/root/.volare', PDKPATH='/root/.volare/sky130A',
                              PATH='/usr/local/bin:/usr/bin:/bin', PYTHONDONTWRITEBYTECODE='1')
            sys.path.insert(0, str(TESTS))
            result = evaluate(config, frozen)
            write_json(OUTPUT / 'grade_result.json', result)
            write_json(OUTPUT / 'history_coverage.json', result)
            if not result['final_score_available']:
                raise ValueError('incomplete final grading evidence: ' + repr(result['grading_errors']))
            rewards = dict(final_score=result['final_score'])
            if result['otq_score_available']:
                rewards['otq_score'] = result['otq_score']
            write_json(OUTPUT / 'reward.json', rewards)
            (OUTPUT / 'grading_error.json').unlink(missing_ok=True)
            print('Native final:', result['final_score'], 'OTQ:', result['otq_score'])
        except Exception as error:
            (OUTPUT / 'reward.json').unlink(missing_ok=True)
            write_json(OUTPUT / 'grading_error.json', dict(type=type(error).__name__, message=str(error)))
            raise


if __name__ == '__main__':
    main()
