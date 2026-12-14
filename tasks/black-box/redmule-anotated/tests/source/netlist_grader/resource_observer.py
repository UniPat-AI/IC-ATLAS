"""Own-process resource observation; no DUT/state access."""
import json, os, threading
from pathlib import Path
def save(path,value):
    path.write_text(json.dumps(value,indent=2,sort_keys=True)+"\n")

def observe_children(function, label, output):
    """Read actual own child-tree RSS/HWM; do not change shared process runners."""
    stop = threading.Event()
    observations = {}
    peak = [0]

    def children(pid):
        found = set()
        for task in Path('/proc', str(pid), 'task').glob('*/children'):
            try:
                found.update(map(int, task.read_text().split()))
            except (OSError, ValueError):
                pass
        return found

    def scan():
        stack = list(children(os.getpid()))
        seen = set()
        total = 0
        while stack:
            pid = stack.pop()
            if pid in seen:
                continue
            seen.add(pid)
            try:
                status = dict(line.split(':', 1) for line in Path('/proc', str(pid), 'status').read_text().splitlines() if ':' in line)
                rss = int(status.get('VmRSS', '0 kB').split()[0]) * 1024
                hwm = int(status.get('VmHWM', '0 kB').split()[0]) * 1024
                start = Path('/proc', str(pid), 'stat').read_text().rsplit(')', 1)[1].split()[19]
                key = str(pid) + ':' + start
                previous = observations.get(key, {})
                observations[key] = {'pid': pid, 'start_ticks': start, 'name': status['Name'].strip(),
                    'uids': status['Uid'].split(), 'max_observed_RSS_bytes': max(rss, previous.get('max_observed_RSS_bytes', 0)),
                    'max_observed_kernel_HWM_bytes': max(hwm, previous.get('max_observed_kernel_HWM_bytes', 0))}
                total += rss
                stack.extend(children(pid))
            except (OSError, ValueError, IndexError, KeyError):
                pass
        peak[0] = max(peak[0], total)

    def monitor():
        while not stop.wait(.05):
            scan()
    thread = threading.Thread(target=monitor, name='actual-owned-RSS', daemon=True)
    thread.start()
    try:
        return function()
    finally:
        stop.set()
        thread.join()
        scan()
        save(output / (label + '-RSS.json'), {'format': 'redmule-actual-owned-process-RSS-v1',
            'source': 'kernel /proc own child tree, 50ms polling, per-process VmHWM retained',
            'maximum_observed_child_tree_RSS_bytes': peak[0], 'processes': list(observations.values()),
            'not_an_estimate_from_generic_bytecode': True})
