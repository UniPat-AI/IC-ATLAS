"""Run the pinned grader in the isolated verifier. Export numeric results only."""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

out = Path('/logs/verifier')
out.mkdir(exist_ok=True, parents=True)
stage = {}
value = None
error = 'runner_error'
outputs = {'reward.txt', 'reward.json', 'wlm-stage.json', 'functional-result.json', 'functional-summary.json',
           'functional-progress.json'}
before = {p.name for p in out.iterdir()} - outputs
for name in outputs:
    (out / name).unlink(missing_ok=True)


def functional_summary():
    for name in ('functional-summary.json', 'functional-result.json', 'functional-progress.json'):
        path = out / name
        if not path.is_file() or path.is_symlink():
            continue
        report = json.loads(path.read_text())
        passed, total = report.get('passed'), report.get('total')
        if type(total) is not int or type(passed) is not int or not 0 <= passed <= total or total < 1:
            raise ValueError('invalid functional case counts')
        score = report.get('functional_score')
        if name == 'functional-progress.json':
            completed = report.get('completed', total if passed == total else None)
            if type(completed) is not int or not passed <= completed <= total:
                raise ValueError('invalid functional progress')
            if completed != total or (score is None and 0 < passed < total):
                return dict(completed=completed, passed=passed, total=total)
            if score is None:
                score = float(passed == total)
        if (type(score) not in (int, float) or not math.isfinite(score) or not 0 <= score <= 1
                or (passed == total) != (score == 1) or (passed == 0) != (score == 0)):
            raise ValueError('invalid completed functional score')
        return dict(functional_score=score, passed=passed, total=total)
    return {}


functional = {}
try:
    # The entry point runs in a new process so the read-only test material
    # can be copied to its usual, writable working directory.
    subprocess.run(['cp', '-a', '/run/material/.', '/tests/'], check=True)
    with tempfile.TemporaryFile() as log:
        run = subprocess.run(['/bin/sh', '/tests/test.sh'], stdout=log, stderr=log)
        functional = functional_summary()
        if run.returncode:
            error = 'measurement_error'
            if os.environ.get('PRIVATE_DIAGNOSTICS') == '1':
                log.seek(max(0,log.tell()-3000))
                print(log.read().decode(errors='replace'),file=sys.stderr)
            raise RuntimeError
    report = json.loads((out / 'wlm-stage.json').read_text())
    for k in ['status','functional_score','ppa_status','controls_reproduced','cost_ratio','seconds','wire_load_model']:
        if k in report:
            stage[k] = report[k]
    for k in ['candidate_metrics_wlm','reference_metrics_wlm']:
        if k in report:
            stage[k] = {a:float(report[k][a]) for a in ('power','area','delay')}
    if 'hold' in report:
        stage['hold'] = {k:report['hold'][k] for k in ('violating_endpoints','worst_slack_ns')}
    if report['status'] not in ('functional_incomplete_kept','graded'):
        raise RuntimeError
    score = float((out / 'reward.txt').read_text())
    if not math.isfinite(score) or score != report['reward']:
        raise RuntimeError
    if 'functional_score' in functional and stage.get('functional_score') != functional['functional_score']:
        raise ValueError('functional score differs from the completed test result')
    stage.update(functional)
    value = score
    stage['reward'] = score
except Exception as exc:
    if os.environ.get('PRIVATE_DIAGNOSTICS') == '1':
        import traceback
        traceback.print_exc()
    stage = {'status': error, **functional}
    if functional.get('functional_score') == 1:
        stage['ppa_status'] = 'error'
finally:
    # Raw case traces and timing reports belong to the trusted grading process.
    for p in out.iterdir():
        if p.name in before:
            continue
        if p.is_symlink() or not p.is_dir():
            p.unlink()
        else:
            shutil.rmtree(p)
(out / 'wlm-stage.json').write_text(json.dumps(stage,indent=2,allow_nan=False)+'\n')
if value is None:
    print(error,file=sys.stderr)
    sys.exit(1)
(out / 'reward.txt').write_text(str(value)+'\n')
print(json.dumps(stage))
