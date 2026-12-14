"""Bounded budgets shared by the harness and its outer score wrapper."""
import json
import os
from pathlib import Path
import re

PREP_SECONDS = 3600
CLEANUP_SECONDS = 5
FINALIZE_SECONDS = 120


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
    jobs = min(jobs, len(contract['decks']), contract.get('jobs_cap', len(contract['decks'])))
    # Distinct candidate/oracle invocations run concurrently and share the same
    # `jobs` case workers (measurement.py sets PERF_SHARED_LEGS=2), so one
    # invocation may wait for the other's chains: budget both legs' chains.
    legs = int(env.get('PERF_SHARED_LEGS', '1'))
    if legs not in (1, 2):
        raise ValueError('PERF_SHARED_LEGS must be 1 or 2')
    # Same declared chain order as the executor, conservatively allocate complete
    # per-stage budgets. Extraction and preprocessing share one finite budget. A
    # phase 2 chain starts only after every phase 1 chain has finished.
    phases = 0
    for phase in sorted({deck.get('phase', 1) for deck in contract['decks']}):
        loads = [0] * jobs
        for deck in [d for d in contract['decks'] if d.get('phase', 1) == phase] * legs:
            slot = min(range(jobs), key=loads.__getitem__)
            loads[slot] += len(deck['stages']) * (timeout + CLEANUP_SECONDS)
        phases += max(loads)
    default_total = PREP_SECONDS + phases + FINALIZE_SECONDS
    total = int(env.get('PERF_SCORE_TIMEOUT', str(default_total)))
    if total <= 0:
        raise ValueError('PERF_SCORE_TIMEOUT must be a positive integer')
    return {'per_stage_seconds': timeout, 'jobs': jobs, 'prep_seconds': PREP_SECONDS,
            'total_seconds': total, 'derived_total_seconds': default_total, 'shared_legs': legs}
