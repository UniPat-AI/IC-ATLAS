"""Private exact sequential headroom/common event composition. No hardware math."""
import hashlib
import importlib.util
from pathlib import Path
import threading

BOUNDED_SHA = 'bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
HEADROOM_SHA = '001f5b7af6ff0ca59029b18e6779c02aee159cc8f008026b03a39f8263b94416'


def module(ref, expected, name):
    path = Path(ref['path']).resolve(strict=True)
    if ref['sha256'] != expected or hashlib.sha256(path.read_bytes()).hexdigest() != expected:
        raise ValueError('exact common runtime source required')
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def create_manager(bounded_ref, headroom_ref):
    bounded = module(bounded_ref, BOUNDED_SHA, '_composition_inherited_runtime')
    headroom = module(headroom_ref, HEADROOM_SHA, '_composition_headroom_runtime')

    class RunManager(bounded.RunManager):
        # run_process and cancel_owned remain the actual bdef functions. In
        # particular, the event producer's method-owner SHA is unchanged.
        def run(self, argv, cwd, log, limits):
            if threading.current_thread() is not threading.main_thread():
                raise ValueError('headroom tool stage must run sequentially on main thread')
            if any(t is not threading.current_thread() and t.is_alive() for t in threading.enumerate()):
                raise ValueError('join all event workers before entering sequential nohard phase')
            with self._lock:
                if self._calls:
                    raise ValueError('registered event supervisors must finish before nohard phase')
                if self._cancelled:
                    raise bounded.RuntimeCancelled('this run manager was cancelled')
            if (limits.get('runtime_mode') != 'no_task_hard_limits'
                    or limits.get('memory_mb') is not None):
                raise ValueError('explicit headroom policy required; no bounded fallback')
            # The original v5 guard checks all fixed memory-headroom thresholds,
            # applies its explicit nohard child policy, checkpoints the actual
            # child limits, and reaps only its own exact descendants.
            receipt = headroom.run(argv, cwd, log, limits)
            if (receipt['status'] != 'passed' or receipt['cleanup_errors']
                    or receipt['owned_remaining']):
                raise RuntimeError('headroom execution or owned cleanup failed')
            # Numeric launchers requiring stdout must receive actual log bytes,
            # rather than a string representation of an execution receipt.
            return Path(log).read_text(errors='replace')

    result = RunManager()
    result._composition_sources = {'bounded_runtime': dict(bounded_ref), 'headroom_runtime': dict(headroom_ref)}
    return result
