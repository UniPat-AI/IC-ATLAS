"""Bounded budgets shared by the harness and its outer score wrapper."""
import json
import os
from pathlib import Path
import re

PREP_SECONDS = 3600
CLEANUP_SECONDS = 5
FINALIZE_SECONDS = 120
JUNCTION_SECONDS = 120
MAX_JOBS = 16


def limits(perf_dir, env=None):
    env = os.environ if env is None else env
    root = Path(perf_dir)
    contract = json.loads((root / 'analysis_contract.json').read_text())
    timeout = env.get('PERF_TIMEOUT')
    if timeout is None:
        file = root / 'tb/timeout.txt'
        rows = [r.split('#', 1)[0].strip() for r in file.read_text().splitlines()] if file.exists() else []
        timeout = next((r for r in rows if re.fullmatch(r'\d+', r)), '1800')
    timeout = int(timeout)
    jobs = int(env.get('PERF_JOBS', str(len(os.sched_getaffinity(0)) if hasattr(os, 'sched_getaffinity') else os.cpu_count() or 1)))
    if timeout <= 0 or jobs <= 0:
        raise ValueError('PERF_TIMEOUT and PERF_JOBS must be positive integers')
    jobs = min(jobs, len(contract['decks']), MAX_JOBS)
    loads = [0] * jobs
    # Same declared chain order as the executor, conservatively allocate complete
    # per-stage budgets. Extraction and preprocessing share one finite budget.
    for deck in contract['decks']:
        slot = min(range(jobs), key=loads.__getitem__)
        stage_timeouts = [int(stage.get('timeout_seconds', timeout)) for stage in deck['stages']]
        if any(value <= 0 for value in stage_timeouts):
            raise ValueError('Declared stage timeout must be positive')
        loads[slot] += sum(value + CLEANUP_SECONDS for value in stage_timeouts) + (JUNCTION_SECONDS if deck.get('junction_bias') else 0)
    default_total = PREP_SECONDS + max(loads) + FINALIZE_SECONDS
    total = int(env.get('PERF_SCORE_TIMEOUT', str(default_total)))
    if total <= 0:
        raise ValueError('PERF_SCORE_TIMEOUT must be a positive integer')
    return {'per_stage_seconds': timeout, 'jobs': jobs, 'prep_seconds': PREP_SECONDS,
            'total_seconds': total, 'derived_total_seconds': default_total}
