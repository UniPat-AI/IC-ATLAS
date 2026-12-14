"""Private scheduling only; preserve each window's existing numerical producer.

The caller supplies one shared, qualified RunManager and a measure_one callback.
Do not invoke a whole-job entry point in that callback: whole-job cleanup belongs
to the main thread after every window has completed or cancellation has drained.
"""
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import json
import os
from pathlib import Path
import tempfile
import time


def run_windows(cases, measure_one, *, max_workers, cancel_owned, progress_path=None):
    """Measure bounded concurrent windows and return their original plan order.

    No values, weights, windows or input references are changed here. Only the
    main thread admits replacements and publishes progress. A failure cancels
    owned tools before waiting for in-flight Python callbacks to unwind; queued
    windows are never silently started after an observed failure.
    """
    items = tuple(cases)
    if type(max_workers) is not int or max_workers < 1:
        raise ValueError('positive integer numeric worker count required')
    if not items or any(not isinstance(item, dict) or not isinstance(item.get('id'), str)
                        or not item['id'] for item in items):
        raise ValueError('nonempty identified fixed power cases required')
    ids = [item['id'] for item in items]
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate power window identity')
    if not callable(measure_one) or not callable(cancel_owned):
        raise ValueError('measurement and owned-cancellation callbacks required')
    workers = min(max_workers, len(items))
    target = None if progress_path is None else Path(progress_path)
    if target is not None and target.exists():
        raise ValueError('fresh numeric scheduling progress path required')
    states = [{'ordinal': i, 'id': item['id'], 'status': 'pending'}
              for i, item in enumerate(items)]
    results = [None] * len(items)
    started = time.monotonic()

    def progress(status, failure=None, cancellation=None):
        if target is None:
            return
        value = {'format': 'chip-parallel-power-window-progress-v1', 'status': status,
                 'workers': workers, 'planned': len(items),
                 'completed': sum(row['status'] == 'complete' for row in states),
                 'elapsed_seconds': time.monotonic() - started, 'windows': states}
        if failure is not None:
            value['error_type'] = type(failure).__name__
            value['error'] = str(failure)
            value['cancellation'] = cancellation
            value['partial_aggregate_produced'] = False
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=target.name + '.', dir=target.parent)
        try:
            with os.fdopen(fd, 'w') as stream:
                json.dump(value, stream, allow_nan=False, sort_keys=True, indent=2)
                stream.write('\n')
            os.replace(name, target)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix='native-power')
    pending = {}
    next_ordinal = 0
    try:
        while next_ordinal < len(items) or pending:
            while next_ordinal < len(items) and len(pending) < workers:
                ordinal = next_ordinal
                states[ordinal]['status'] = 'running'
                pending[pool.submit(measure_one, ordinal, items[ordinal])] = ordinal
                next_ordinal += 1
            progress('running')
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            ordered_done = sorted(done, key=lambda future: pending[future])
            # Observe every completed failure before admitting another window.
            for future in ordered_done:
                if future.exception() is not None:
                    states[pending[future]]['status'] = 'failed'
                    future.result()
            for future in ordered_done:
                ordinal = pending.pop(future)
                result = future.result()
                if not isinstance(result, dict) or result.get('id') != ids[ordinal]:
                    states[ordinal]['status'] = 'failed'
                    raise ValueError('numerical result belongs to another power window')
                results[ordinal] = result
                states[ordinal]['status'] = 'complete'
        if any(result is None for result in results):
            raise RuntimeError('incomplete power-window measurements')
    except BaseException as failure:
        cancellation = None
        try:
            cancellation = cancel_owned()
        finally:
            for future, ordinal in pending.items():
                if future.cancel():
                    states[ordinal]['status'] = 'cancelled_before_start'
            for row in states:
                if row['status'] == 'pending':
                    row['status'] = 'not_started'
            progress('failed', failure, cancellation)
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    progress('complete')
    return results
