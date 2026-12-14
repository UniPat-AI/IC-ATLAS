"""Bounded budgets shared by the harness and its outer score wrapper."""
import json
import os
from pathlib import Path
import re

PREP_SECONDS = 3600
CLEANUP_SECONDS = 5
FINALIZE_SECONDS = 120
# Bounded reduction of one covered deck's saved device-terminal voltages.
DEVICE_STRESS_SECONDS = 900


def limits(perf_dir, env=None):
    env = os.environ if env is None else env
    root = Path(perf_dir)
    contract = json.loads((root / 'analysis_contract.json').read_text())
    timeout = env.get('PERF_TIMEOUT')
    explicit = timeout is not None   # PERF_TIMEOUT overrides every deck's own limit
    if timeout is None:
        file = root / 'tb/timeout.txt'
        rows = [r.split('#', 1)[0].strip() for r in file.read_text().splitlines()] if file.exists() else []
        timeout = next((r for r in rows if re.fullmatch(r'\d+', r)), '1800')
    timeout = int(timeout)
    # Every declared deck is an independent fresh simulator process. Decks run
    # concurrently up to the contract's per-leg cap (memory: each ngspice holds the
    # whole extracted DUT); PERF_JOBS can only lower it. Scheduling never changes a result.
    cap = int(contract.get('max_parallel_decks', len(contract['decks'])))
    jobs = min(int(env.get('PERF_JOBS', str(cap))), cap)
    if timeout <= 0 or jobs <= 0:
        raise ValueError('PERF_TIMEOUT and PERF_JOBS must be positive integers')
    jobs = min(jobs, len(contract['decks']))
    loads = [0] * jobs
    # Same declared chain order as the executor, conservatively allocate complete
    # per-stage budgets. Extraction and preprocessing share one finite budget.
    covered = contract.get('device_stress', {}).get('decks', [])
    # A deck may declare its own native stage limit (the long closed-loop lock decks do).
    stage = {deck['name']: timeout if explicit else int(deck.get('stage_seconds', timeout)) for deck in contract['decks']}
    if min(stage.values()) <= 0:
        raise ValueError('Every native stage limit must be positive')
    for deck in contract['decks']:
        slot = min(range(jobs), key=loads.__getitem__)
        loads[slot] += len(deck['stages']) * (stage[deck['name']] + CLEANUP_SECONDS)
        if deck['name'] in covered:
            loads[slot] += DEVICE_STRESS_SECONDS
    default_total = PREP_SECONDS + max(loads) + FINALIZE_SECONDS
    total = int(env.get('PERF_SCORE_TIMEOUT', str(default_total)))
    if total <= 0:
        raise ValueError('PERF_SCORE_TIMEOUT must be a positive integer')
    return {'per_stage_seconds': timeout, 'deck_stage_seconds': stage, 'jobs': jobs, 'prep_seconds': PREP_SECONDS,
            'total_seconds': total, 'derived_total_seconds': default_total}
