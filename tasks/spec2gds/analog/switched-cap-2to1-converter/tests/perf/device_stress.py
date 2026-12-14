"""Rated device-voltage stress from node voltages of the existing SC2 decks.

No analysis or DUT element is added. mk_perf_tb.py saves the terminal nodes of
every rated device of the bound extracted DUT and writes them with ngspice
`write` (binary raw, every accepted time point) from each existing transient:
the light-load 1.8 V run, its 1.6 V supply-tracking rerun and the 4.5 MOhm
loaded run. simulate.py reduces the accepted TT run and every process corner
here. Each transient must be complete from t = 0 (start-up included) to 25T;
missing node data is a measurement error.

The pinned PDK models carry no safe-operating-area limits, so the rating check
is explicit, at 1.1 x the absolute device rating:

* thin-oxide 1.8 V devices (``*_01v8*``, ``special_*``, ``cap_var_*``): 1.98 V;
* ``nfet_03v3_nvt``: 3.63 V;
* 5 V devices (``*g5v0d10v5*``, ``*05v0_nvt*``): 5.5 V.

A MOSFET's stress is max(|Vgs|, |Vgd|, |Vds|) from its d, g, s terminals, formed
at every time point; a varactor's is |V(c0) - V(c1)|. Bulk junctions and other
device types are not checked. Excursions shorter than 1 ns are ignored: a
device's value is the largest V for which its stress stays >= V over some
interval of at least 1 ns (linear interpolation between time points). A class
reports its largest device value over all transients, 0 when it is absent.
"""
from array import array
from bisect import bisect_left
from collections import Counter, deque
import json
import math
from operator import gt, sub
from pathlib import Path
import time

SCHEMA = 'sc2-device-voltage-stress-v1'
PDK_PREFIX = 'sky130_fd_pr__'
LIMITS_V = {'thin': 1.98, '3v3': 3.63, 'thick': 5.5}
MIN_HOLD_S = 1e-9
CHUNK = 64


def metric_key(cls):
    return 'device_overstress_' + cls + '_v'


def device_class(model):
    """Return (rating class, terminal kind) or (None, None) for an unchecked model."""
    name = model.lower()
    if not name.startswith(PDK_PREFIX):
        return None, None
    name = name[len(PDK_PREFIX):]
    if name.startswith('cap_var'):
        return 'thin', 'varactor'
    if '_01v8' in name or name.startswith('special_'):
        return 'thin', 'fet'
    if name.startswith('nfet_03v3_nvt'):
        return '3v3', 'fet'
    if 'g5v0d10v5' in name or '05v0_nvt' in name:
        return 'thick', 'fet'
    return None, None


def _logical(text):
    rows = []
    for raw in text.splitlines():
        line = raw.split(' $', 1)[0].strip()
        if not line or line.startswith('*'):
            continue
        if line.startswith('+'):
            if not rows:
                raise ValueError('device stress: continuation line without a card')
            rows[-1] += ' ' + line[1:].strip()
            continue
        rows.append(line)
    return rows


def _subckts(rows):
    defs, current = {}, None
    for row in rows:
        tokens = row.split()
        head = tokens[0].lower()
        if head == '.subckt':
            if current is not None or len(tokens) < 2:
                raise ValueError('device stress: malformed or nested .subckt')
            current = (tokens[1].lower(), [t.lower() for t in tokens[2:] if '=' not in t], [])
        elif head == '.ends':
            if current is None:
                raise ValueError('device stress: unmatched .ends')
            if current[0] in defs:
                raise ValueError('device stress: duplicate subcircuit ' + current[0])
            defs[current[0]] = (current[1], current[2])
            current = None
        elif current is not None:
            current[2].append(tokens)
    if current is not None:
        raise ValueError('device stress: unterminated .subckt')
    return defs


def devices(dut_text, instance_row):
    """Rated leaf devices under the deck's DUT call, with ngspice node names.

    A node is None for ground (node 0), the deck node for a top-level connection
    and `<instance path>.<node>` inside a subcircuit. Returns (devices, unchecked
    model counts).
    """
    defs = _subckts(_logical(dut_text))
    tokens = instance_row.split()
    if len(tokens) < 3 or tokens[-1].lower() not in defs:
        raise ValueError('device stress: deck instance does not call a bound subcircuit')
    found, unchecked = [], Counter()

    def expand(path, subckt, actual, depth):
        if depth > 32:
            raise ValueError('device stress: subcircuit nesting too deep')
        ports, body = defs[subckt]
        if len(actual) != len(ports):
            raise ValueError('device stress: port count mismatch for ' + path)
        mapping = dict(zip(ports, actual))

        def node(name):
            name = name.lower()
            if name == '0':
                return None
            return mapping[name] if name in mapping else path + '.' + name

        for card in body:
            if card[0][0].lower() != 'x':
                continue
            positional = [t for t in card[1:] if '=' not in t]
            if not positional:
                raise ValueError('device stress: malformed instance ' + card[0])
            model, nodes = positional[-1].lower(), positional[:-1]
            child = path + '.' + card[0].lower()
            if model in defs:
                expand(child, model, [node(n) for n in nodes], depth + 1)
                continue
            cls, kind = device_class(model)
            if cls is None:
                unchecked[model] += 1
                continue
            if len(nodes) != (4 if kind == 'fet' else 3):
                raise ValueError('device stress: unsupported rated-device terminals: ' + child)
            if kind == 'fet':
                d, g, s = map(node, nodes[:3])
                pairs = [('gs', g, s), ('gd', g, d), ('ds', d, s)]
            else:
                pairs = [('c0c1', node(nodes[0]), node(nodes[1]))]
            found.append({'path': child, 'model': model, 'class': cls, 'kind': kind, 'pairs': pairs})

    top = [None if t == '0' else t.lower() for t in tokens[1:-1]]
    expand(tokens[0].lower(), tokens[-1].lower(), top, 0)
    return found, unchecked


def native_names(binding):
    """Simulator node -> native extracted node or physical port, for the evidence."""
    path = binding['instance_path'].lower()
    names = {f'{path}.x_candidate.{safe.lower()}': native
             for native, safe in binding['native_node_to_spice_symbol'].items()}
    names.update({channel['voltage'][2:-1].lower(): channel['port'] for channel in binding['channels']})
    return names


def instrument(dut_path, instance_row, tag, endpoint):
    """Deck additions and phase record for one existing transient.

    Returns `.save` cards, control lines to run while that transient is the
    current plot and the phase record used by `reduce`. Devices with the same
    terminal pairs are one group: they have the same stress.
    """
    found, unchecked = devices(Path(dut_path).read_text(), instance_row)
    groups = {cls: {} for cls in LIMITS_V}
    for device in found:
        pairs = {}
        for label, a, b in device['pairs']:
            if a != b:
                pairs.setdefault(tuple(sorted((a or '', b or ''))), label)
        if pairs:
            entry = groups[device['class']].setdefault(tuple(sorted(pairs)), {
                'device': device['path'], 'model': device['model'], 'kind': device['kind'], 'count': 0,
                'pairs': [[a or None, b or None, label] for (a, b), label in sorted(pairs.items())]})
            entry['count'] += 1
    vectors = sorted({node for cls in groups for key in groups[cls] for pair in key for node in pair if node})
    saves, control, files = [], ['set filetype=binary'] if vectors else [], []
    for start in range(0, len(vectors), CHUNK):
        chunk = vectors[start:start + CHUNK]
        name = f'devstress_{tag}_{start // CHUNK}.raw'
        saves.append('.save ' + ' '.join('v(' + v + ')' for v in chunk))
        control.append('write ' + name + ' ' + ' '.join('v(' + v + ')' for v in chunk))
        files.append({'file': name, 'vectors': chunk})
    phase = {'tag': tag, 'endpoint_s': endpoint, 'files': files,
             'device_counts': {cls: sum(d['class'] == cls for d in found) for cls in LIMITS_V},
             'unchecked_models': dict(sorted(unchecked.items())),
             'groups': {cls: list(groups[cls].values()) for cls in LIMITS_V}}
    return saves, control, phase


def write_plan(path, deck, phases, names):
    Path(path).write_text(json.dumps({'schema': SCHEMA, 'deck': deck, 'phases': phases,
                                      'native_names': names}, indent=1) + '\n')


def plan_files(path):
    """Raw files of one deck's plan, for stale-output removal and run receipts."""
    path = Path(path)
    if not path.is_file():
        return []
    return [item['file'] for phase in json.loads(path.read_text())['phases'] for item in phase['files']]


def read_raw(path):
    """Read an ngspice real binary raw file written on this machine."""
    data = Path(path).read_bytes()
    marker = b'Binary:\n'
    index = data.find(marker)
    if index < 0:
        raise ValueError(f'device stress: {path} is not a binary ngspice raw file')
    nvars = npoints = flags = None
    names, in_variables = [], False
    for line in data[:index].decode('ascii', 'replace').splitlines():
        if line.startswith('Flags:'):
            flags = line.split(':', 1)[1].strip().lower()
        elif line.startswith('No. Variables:'):
            nvars = int(line.split(':', 1)[1])
        elif line.startswith('No. Points:'):
            npoints = int(line.split(':', 1)[1])
        elif line.startswith('Variables:'):
            in_variables = True
        elif in_variables and line.startswith('\t'):
            fields = line.split('\t')
            if len(fields) < 3:
                raise ValueError(f'device stress: {path}: malformed variable record')
            names.append(fields[2].strip().lower())
    if flags != 'real' or not nvars or not npoints or len(names) != nvars:
        raise ValueError(f'device stress: {path}: unsupported or inconsistent raw header')
    values = array('d')
    payload = memoryview(data)[index + len(marker):]
    if len(payload) != 8 * nvars * npoints:
        raise ValueError(f'device stress: {path}: truncated or oversized binary data')
    values.frombytes(payload)
    if not all(map(math.isfinite, values)):
        raise ValueError(f'device stress: {path}: nonfinite sample')
    columns = {}
    for k, name in enumerate(names):
        columns.setdefault(name, values[k::nvars])
    return names, columns


def _phase_data(phase, workdir):
    """Terminal voltages and time base of one transient, proven complete."""
    columns, times = {}, None
    for item in phase['files']:
        path = Path(workdir) / item['file']
        if not path.is_file():
            raise ValueError('device stress: missing native data file ' + item['file'])
        names, data = read_raw(path)
        if names[0] != 'time':
            raise ValueError('device stress: transient data without its time scale')
        if times is None:
            times = data['time']
        elif data['time'] != times:
            raise ValueError('device stress: inconsistent time bases across data files')
        for vector in item['vectors']:
            key = 'v(' + vector + ')'
            if key not in data:
                raise ValueError('device stress: missing saved terminal voltage ' + key)
            columns[vector] = data[key]
    if times is not None:
        endpoint = phase['endpoint_s']
        if len(times) < 10 or abs(times[0]) > 1e-12:
            raise ValueError('device stress: transient beginning is missing')
        if abs(times[-1] - endpoint) > 1e-10 * endpoint:
            raise ValueError('device stress: transient endpoint is missing')
        if any(map(gt, times[:-1], times[1:])):
            raise ValueError('device stress: nonmonotonic transient time')
    return columns, times


def sustained_max(t, s, window=MIN_HOLD_S):
    """Largest V such that the PWL signal stays >= V on an interval of length window.

    Exact for the linear interpolation of the samples. A zero-duration jump keeps
    the lower of its two values. Returns (value, interval start).
    """
    tt, ss = [t[0]], [s[0]]
    for x, y in zip(t[1:], s[1:]):
        if x == tt[-1]:
            if y < ss[-1]:
                ss[-1] = y
        else:
            tt.append(x)
            ss.append(y)
    n, last = len(tt), tt[-1] - window
    if n < 2 or last < tt[0]:
        raise ValueError('device stress: trace is shorter than the excursion window')

    def at(i, x):
        return ss[i] + (ss[i + 1] - ss[i]) * ((x - tt[i]) / (tt[i + 1] - tt[i]))

    a, b = 0, 0
    while b + 2 < n and tt[b + 1] <= tt[0] + window:
        b += 1
    interior = deque()
    for j in range(1, b + 1):
        while interior and ss[interior[-1]] >= ss[j]:
            interior.pop()
        interior.append(j)
    x, left, right = tt[0], ss[0], at(b, tt[0] + window)
    best, where = -math.inf, tt[0]
    while True:
        next_left, next_right = tt[a + 1], tt[b + 1] - window
        hi = min(next_left, next_right, last)
        left_hi = ss[a + 1] if hi == next_left else at(a, hi)
        right_hi = ss[b + 1] if hi == next_right else at(b, hi + window)
        value, place = (left if left < right else right), x
        end_value = left_hi if left_hi < right_hi else right_hi
        if end_value > value:
            value, place = end_value, hi
        d0, d1 = left - right, left_hi - right_hi
        if (d0 < 0 < d1) or (d1 < 0 < d0):
            fraction = d0 / (d0 - d1)
            crossing = left + (left_hi - left) * fraction
            if crossing > value:
                value, place = crossing, x + (hi - x) * fraction
        if interior and ss[interior[0]] < value:
            value = ss[interior[0]]
        if value > best:
            best, where = value, place
        if hi >= last:
            return best, where
        x, left, right = hi, left_hi, right_hi
        if hi == next_left:
            a += 1
            while interior and interior[0] <= a:
                interior.popleft()
        if hi == next_right:
            b += 1
            while interior and ss[interior[-1]] >= ss[b]:
                interior.pop()
            interior.append(b)


def longest_above(t, s, level):
    """Diagnostic: longest continuous time (s) with the PWL signal above level."""
    best, begin = 0.0, (t[0] if s[0] > level else None)
    for i in range(1, len(t)):
        a, b = s[i - 1], s[i]
        if begin is None and a <= level < b:
            begin = t[i - 1] + (t[i] - t[i - 1]) * ((level - a) / (b - a))
        elif begin is not None and a > level >= b:
            end = t[i - 1] + (t[i] - t[i - 1]) * ((a - level) / (a - b))
            best, begin = max(best, end - begin), None
    if begin is not None:
        best = max(best, t[-1] - begin)
    return best


def _reduce_phase(phase, workdir, names):
    columns, times = _phase_data(phase, workdir)
    zero = array('d', bytes(8 * (len(times) if times is not None else 1)))
    extrema = {}

    def column(node):
        return zero if node is None else columns[node]

    def span(node):
        if node not in extrema:
            data = column(node)
            extrema[node] = (min(data), max(data))
        return extrema[node]

    def bound(pair):
        (amin, amax), (bmin, bmax) = span(pair[0]), span(pair[1])
        return max(amax - bmin, bmax - amin)

    def trace(pair):
        return array('d', map(abs, map(sub, column(pair[0]), column(pair[1]))))

    def native(node):
        return '0' if node is None else names.get(node, node)

    def worst_of(groups, limit):
        ranked = sorted(((max(map(bound, group['pairs'])), i) for i, group in enumerate(groups)), reverse=True)
        best, peak, top, evaluated, over, longest = 0.0, 0.0, None, 0, 0, 0.0
        for ceiling, index in ranked:
            # A group cannot raise the value or cross the limit below its ceiling.
            if ceiling <= best and ceiling <= limit:
                break
            group = groups[index]
            traces = [trace(pair) for pair in group['pairs']]
            stress = list(map(max, *traces)) if len(traces) > 1 else traces[0]
            highest = max(stress)
            peak = max(peak, highest)
            if highest > limit:
                over += group['count']
                longest = max(longest, longest_above(times, stress, limit))
            if highest > best:
                value, start = sustained_max(times, stress)
                evaluated += 1
                if value > best:
                    best = value
                    top = {'group': group, 'interval_start_s': start,
                           'device_peak_v': highest, 'device_peak_time_s': times[stress.index(highest)]}
        worst = None
        if top is not None:
            group = top.pop('group')
            # Which terminal pair holds the worst level, and its node voltages there.
            held = [(sustained_max(times, trace(pair))[0], pair) for pair in group['pairs']]
            level, pair = max(held, key=lambda item: item[0])
            point = min(bisect_left(times, top['interval_start_s'] + MIN_HOLD_S / 2), len(times) - 1)
            worst = dict(top, device=group['device'], model=group['model'], identical_devices=group['count'],
                         worst_pair=pair[2], worst_pair_nodes=[native(pair[0]), native(pair[1])],
                         worst_pair_sustained_v=level,
                         worst_pair_node_v=[column(pair[0])[point], column(pair[1])[point]])
        return {'sustained_v': best, 'unfiltered_peak_v': peak, 'worst': worst, 'groups_evaluated': evaluated,
                'devices_above_limit_unfiltered': over, 'longest_excursion_above_limit_s': longest}

    classes = {}
    for cls, limit in LIMITS_V.items():
        groups = phase['groups'][cls]
        kinds = {kind: worst_of([group for group in groups if group['kind'] == kind], limit)
                 for kind in ('fet', 'varactor')}
        fet, varactor = kinds.values()
        classes[cls] = dict(max(fet, varactor, key=lambda entry: entry['sustained_v']), by_kind=kinds, limit_v=limit,
                            metric=metric_key(cls), devices=phase['device_counts'][cls], device_groups=len(groups),
                            unfiltered_peak_v=max(fet['unfiltered_peak_v'], varactor['unfiltered_peak_v']),
                            groups_evaluated=fet['groups_evaluated'] + varactor['groups_evaluated'],
                            devices_above_limit_unfiltered=(fet['devices_above_limit_unfiltered']
                                                            + varactor['devices_above_limit_unfiltered']),
                            longest_excursion_above_limit_s=max(fet['longest_excursion_above_limit_s'],
                                                                varactor['longest_excursion_above_limit_s']))
    return {'time_points': len(times) if times is not None else 0, 'classes': classes,
            'unchecked_models': phase['unchecked_models'], 'saved_nodes': len(columns)}


def reduce(plan_path, workdir):
    """Per-phase, per-class device stress of one deck from its saved raw files."""
    plan_path = Path(plan_path)
    if not plan_path.is_file():
        raise ValueError('device stress: missing plan ' + plan_path.name)
    plan = json.loads(plan_path.read_text())
    if plan.get('schema') != SCHEMA:
        raise ValueError('device stress: wrong plan schema')
    began = time.monotonic()
    phases = {phase['tag']: _reduce_phase(phase, workdir, plan['native_names']) for phase in plan['phases']}
    return {'deck': plan['deck'], 'phases': phases, 'reduction_seconds': time.monotonic() - began}


def summarize(conditions):
    """Worst value per class over {condition: [deck records]}; 0 when a class is absent."""
    values, worst, table = {}, {}, {}
    for cls in LIMITS_V:
        key, top = metric_key(cls), None
        for condition, records in conditions.items():
            for record in records:
                for tag, phase in record['phases'].items():
                    entry = phase['classes'][cls]
                    table.setdefault(condition, {}).setdefault(tag, {})[key] = entry['sustained_v']
                    if top is None or entry['sustained_v'] > top['sustained_v']:
                        top = dict(entry, condition=condition, phase=tag)
        if top is None:
            raise ValueError('device stress: no reduced transient')
        if not math.isfinite(top['sustained_v']) or top['sustained_v'] < 0:
            raise ValueError('device stress: nonfinite or negative stress for class ' + cls)
        values[key], worst[key] = top['sustained_v'], top
    return values, worst, table
