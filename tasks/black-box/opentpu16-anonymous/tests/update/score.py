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
before = {p.name for p in out.iterdir()} - {'reward.txt', 'reward.json', 'wlm-stage.json'}
for name in ('reward.txt','reward.json','wlm-stage.json'):
    (out / name).unlink(missing_ok=True)
try:
    # The entry point runs in a new process so the read-only test material
    # can be copied to its usual, writable working directory.
    subprocess.run(['cp', '-a', '/run/material/.', '/tests/'], check=True)
    with tempfile.TemporaryFile() as log:
        run = subprocess.run(['/bin/sh', '/tests/test.sh'], stdout=log, stderr=log)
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
    value = score
    stage['reward'] = score
except Exception as exc:
    if os.environ.get('PRIVATE_DIAGNOSTICS') == '1':
        import traceback
        traceback.print_exc()
    stage = {'status':error}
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
