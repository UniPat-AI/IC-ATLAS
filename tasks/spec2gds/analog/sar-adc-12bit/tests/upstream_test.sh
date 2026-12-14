#!/bin/bash
# Only a complete, explicit grade result may publish a numeric reward.
set -u
# Fixed public concurrency/stage budgets cover all 22 adaptive case chains.
export PERF_JOBS=8 PERF_TIMEOUT=900
unset PERF_SCORE_TIMEOUT
mkdir -p /logs/verifier || exit 65
rm -f /logs/verifier/score.txt /logs/verifier/reward.txt /logs/verifier/grading_error.json /logs/verifier/grade_result.json /logs/verifier/report.txt || exit 65
cd /tests || exit 65
python3 -m pytest -x -q -s /tests/test_reference.py 2>&1 | tee /logs/verifier/pytest.log
pipeline_status=("${PIPESTATUS[@]}")
python3 - "${pipeline_status[0]}" "${pipeline_status[1]}" <<'PYEND'
import json
import hashlib
import math
from pathlib import Path
import sys

output = Path('/logs/verifier')
try:
    pytest_status, tee_status = map(int, sys.argv[1:])
    if (output / 'grading_error.json').exists():
        raise ValueError('The Python grader reported an explicit grading error')
    result = json.loads((output / 'grade_result.json').read_text())
    score, passed = result.get('score'), result.get('physical_passed')
    if (result.get('schema') != 'ams.spec-gds.grade-result.v3' or result.get('completed') is not True
            or result.get('scoring_policy') != 'direct-ratio-product-qualification-v3'
            or type(passed) is not bool or type(score) not in (int, float) or not math.isfinite(score)):
        raise ValueError('Missing or malformed explicit grade result')
    functional = result.get('functional_passed', 'missing')
    if (passed and type(functional) is not bool) or (not passed and functional is not None):
        raise ValueError('Explicit grade result lacks a valid functional verdict')
    qualified = passed and functional is True
    expected = 'physical_reject' if not passed else 'function_fail' if functional is False else 'scored'
    if score < 0 or (not qualified and score != 0):
        raise ValueError('Explicit grade result violates the score contract')
    if result.get('qualification_passed') is not qualified:
        raise ValueError('Explicit grade result has inconsistent qualification flags')
    if result.get('outcome') != expected or result.get('score_text') != repr(float(score)):
        raise ValueError('Explicit grade result is internally inconsistent')
    if result.get('entry_sha256') != hashlib.sha256(Path('/tests/test_reference.py').read_bytes()).hexdigest():
        raise ValueError('Explicit grade result was not produced by this entry source')
    if tee_status != 0 or pytest_status not in (0, 1) or passed and pytest_status != 0:
        raise ValueError(f'Unexpected pytest/logging failure: pytest={pytest_status}, tee={tee_status}')
    text = (output / 'score.txt').read_text().strip()
    if text != result['score_text']:
        raise ValueError('Score artifact differs from the completed grade result')
    temporary = output / 'reward.txt.tmp'
    temporary.write_text(text)
    temporary.replace(output / 'reward.txt')
except Exception as error:
    for name in ('score.txt', 'reward.txt', 'grade_result.json'):
        (output / name).unlink(missing_ok=True)
    if not (output / 'grading_error.json').exists():
        (output / 'grading_error.json').write_text(json.dumps({
            'schema': 'ams.spec-gds.grading-error.v1', 'type': 'entry_incomplete',
            'message': str(error)}, indent=2) + '\n')
    detail = json.loads((output / 'grading_error.json').read_text()).get('message', str(error))
    (output / 'report.txt').write_text('GRADING ERROR: ' + detail + '\n')
    print('GRADING ERROR:', error)
    raise SystemExit(65)
PYEND
finish_status=$?
if [ "$finish_status" -ne 0 ]; then
    rm -f /logs/verifier/score.txt /logs/verifier/reward.txt
    exit 65
fi

# Artifact rendering is independent of the accepted reward.
if [ -s /app/layout.gds ]; then
    cp /app/layout.gds /logs/verifier/layout.gds || echo "GDS artifact copy failed"
    QT_QPA_PLATFORM=offscreen timeout -k 5 120 python3 - <<'PYPNG' 2>&1 | tail -2
import os
try:
    import klayout.lay as lay
    view = lay.LayoutView()
    view.load_layout('/app/layout.gds', 0)
    layers = os.path.expandvars('$PDKPATH/libs.tech/klayout/tech/sky130A.lyp')
    if os.path.exists(layers):
        try:
            view.load_layer_props(layers)
        except Exception:
            pass
    view.max_hier()
    view.zoom_fit()
    view.save_image('/logs/verifier/layout.png', 2000, 1600)
    print('exported layout.gds + layout.png')
except Exception as error:
    print('PNG render skipped:', error)
PYPNG
else
    echo "no /app/layout.gds to export"
fi
exit 0
