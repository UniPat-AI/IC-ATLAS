"""Rated device-voltage stress from voltages the existing decks already simulate.

No analysis is added. The deck builder saves the terminal nodes of every rated
device of the candidate's canonical extracted netlist and writes them with
ngspice ``write`` (binary raw) at the end of the existing analyses; the runner
reduces those native samples here. The pinned PDK corner models carry no
safe-operating-area limits, so the rating check is explicit, at 1.1 x the
absolute device rating:

* thin-oxide 1.8 V devices (``*_01v8*``, ``special_*``, ``cap_var_lvt``,
  ``cap_var_hvt``): 1.98 V;
* ``nfet_03v3_nvt``: 3.63 V;
* 5 V devices (``*g5v0d10v5*``, ``*05v0_nvt*``): |Vgs| <= 5.6 V; for
  ``*g5v0d10v5*`` |Vds| and |Vgd| <= 11.55 V; for ``*05v0_nvt*`` (drain rated
  5 V) |Vds| and |Vgd| also <= 5.6 V, counted in the same 5.6 V group.

The 5 V split follows the g5v0d10v5 ratings: 5.0 V gate and 10.5 V drain,
each x1.1 (5.5 V and 11.55 V). The gate limit is 5.6 V rather than 5.5 V
because the live oracle family itself holds |Vgs| at 5.5095 V (installed v10)
and 5.531 V (upstream) for hundreds of nanoseconds on bootstrapped internal
nodes above VCC_IO; 5.6 V still rejects real gate overdrive. The drain limit
covers the same oracles' bootstrapped drains (up to 5.89 V and 7.03 V).

For thin and 3v3 devices a MOSFET's stress is max(|Vgs|, |Vgd|, |Vds|) from its
d, g, s terminals; a varactor's is |V(c0) - V(c1)|. Bulk junctions and other device types are not
checked. In a transient a level counts only when it is held for at least 1 ns:
each terminal pair's value is the maximum, over every 1 ns window that starts
or ends at a native sample time, of the window's minimum |V| (linear
interpolation between native samples). Sub-nanosecond numerical ringing
therefore cannot fail a design. An operating point is a single sample.
"""
import array
from collections import deque
import json
import math
from pathlib import Path
import sys

SCHEMA = 'ams.device-voltage-stress.v1'
# Metric group -> ((rating class, terminal pairs or None for all), ...), gate limit V.
# Only g5v0d10v5 (10.5 V drain) uses the 11.55 V drain group; 05v0_nvt has a
# 5 V drain rating, so all of its terminal pairs fall in the 5.6 V group.
GROUPS = {
    'thin': ((('thin', None),), 1.98),
    '3v3': ((('3v3', None),), 3.63),
    'thick_vgs': ((('thick', ('vgs',)), ('thick_nvt', None)), 5.6),
    'thick_vds': ((('thick', ('vds', 'vgd')),), 11.55),
}
CLASSES = ('thin', '3v3', 'thick', 'thick_nvt')
LIMITS_V = {group: limit for group, (_selectors, limit) in GROUPS.items()}
MIN_HOLD_S = 1e-9
CHUNK = 64


def metric_key(cls):
    return 'device_overstress_' + cls + '_v'


def device_class(model):
    """Return (rating class, terminal kind) or (None, None) for unchecked devices."""
    name = model.lower()
    if name.startswith('sky130_fd_pr__'):
        name = name[len('sky130_fd_pr__'):]
    if name in ('cap_var_lvt', 'cap_var_hvt'):
        return 'thin', 'varactor'
    if '01v8' in name or name.startswith('special_'):
        return 'thin', 'fet'
    if 'nfet_03v3_nvt' in name:
        return '3v3', 'fet'
    if '05v0_nvt' in name:
        return 'thick_nvt', 'fet'
    if 'g5v0d10v5' in name:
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
    """Rated leaf devices under one deck instance, with ngspice vector names.

    instance_row is the deck's own call, e.g. ``xdut n0 n1 ... layout_f``.
    A node is ``None`` for ground (node 0), the deck node for a top-level
    connection, and ``<instance path>.<node>`` inside a subcircuit.
    """
    defs = _subckts(_logical(dut_text))
    tokens = instance_row.split()
    if len(tokens) < 3 or tokens[-1].lower() not in defs:
        raise ValueError('device stress: deck instance does not call a candidate subcircuit')
    found = []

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
                continue
            need = 3 if kind == 'fet' else 2
            if len(nodes) < need:
                raise ValueError('device stress: rated device with too few terminals: ' + child)
            terms = [node(n) for n in nodes[:need]]
            if kind == 'fet':
                d, g, s = terms
                pairs = [('vgs', g, s), ('vgd', g, d), ('vds', d, s)]
            else:
                pairs = [('vc0c1', terms[0], terms[1])]
            found.append({'path': child, 'model': model, 'class': cls, 'pairs': pairs})

    top = [None if t == '0' else t.lower() for t in tokens[1:-1]]
    expand(tokens[0].lower(), tokens[-1].lower(), top, 0)
    return found


def instrument(dut_path, instance_row, tag, kind):
    """Deck additions for one instance and one existing analysis result.

    Returns ``.save`` cards, control lines (run where that analysis result is
    the current plot) and the phase record used by ``reduce``.
    """
    if kind not in ('tran', 'op'):
        raise ValueError('device stress: unsupported analysis kind ' + str(kind))
    found = devices(Path(dut_path).read_text(), instance_row)
    pairs = {group: {} for group in GROUPS}
    for device in found:
        for label, a, b in device['pairs']:
            if a == b:
                continue
            key = tuple(sorted((a or '', b or '')))
            for group, (selectors, _limit) in GROUPS.items():
                if any(device['class'] == cls and (labels is None or label in labels) for cls, labels in selectors):
                    pairs[group].setdefault(key, [label, device['path'], device['model']])
    vectors = sorted({name for group in pairs for key in pairs[group] for name in key if name})
    saves, control, files = [], ['set filetype=binary'], []
    for start in range(0, len(vectors), CHUNK):
        chunk = vectors[start:start + CHUNK]
        name = f'devstress_{tag}_{start // CHUNK}.raw'
        saves.append('.save ' + ' '.join('v(' + v + ')' for v in chunk))
        control.append('write ' + name + ' ' + ' '.join('v(' + v + ')' for v in chunk))
        files.append({'file': name, 'vectors': chunk})
    if not vectors:
        control = []
    phase = {'tag': tag, 'kind': kind, 'instance': instance_row.split()[0].lower(), 'files': files,
             'device_counts': {cls: sum(d['class'] == cls for d in found) for cls in CLASSES},
             'pairs': {group: [[a or None, b or None] + info for (a, b), info in sorted(pairs[group].items())]
                       for group in GROUPS}}
    return saves, control, phase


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
    values = array.array('d')
    payload = data[index + len(marker):]
    if len(payload) != 8 * nvars * npoints:
        raise ValueError(f'device stress: {path}: truncated or oversized binary data')
    values.frombytes(payload)
    if not all(map(math.isfinite, values)):
        raise ValueError(f'device stress: {path}: nonfinite sample')
    columns = {}
    for k, name in enumerate(names):
        columns.setdefault(name, values[k::nvars])
    return names, columns, npoints


def _anchored(times, values, width):
    """Max over windows [t_i, t_i + width] of the window minimum."""
    n, best, k = len(times), None, 0
    window, end = deque(), times[-1]
    for i in range(n):
        right = times[i] + width
        if right > end:
            break
        while k < n and times[k] <= right:
            while window and values[window[-1]] >= values[k]:
                window.pop()
            window.append(k)
            k += 1
        while window[0] < i:
            window.popleft()
        if k < n:
            ta, tb = times[k - 1], times[k]
            edge = values[k] if tb == ta else values[k - 1] + (values[k] - values[k - 1]) * (right - ta) / (tb - ta)
        else:
            edge = values[n - 1]
        level = min(values[window[0]], edge)
        if best is None or level > best:
            best = level
    return best


def sustained(times, values, width=MIN_HOLD_S):
    """Largest level held for at least width (windows anchored at native samples)."""
    if len(times) < 2 or times[-1] - times[0] < width:
        raise ValueError('device stress: transient shorter than the minimum hold time')
    forward = _anchored(times, values, width)
    backward = _anchored([-t for t in reversed(times)], list(reversed(values)), width)
    return max(level for level in (forward, backward) if level is not None)


def _phase_data(phase, workdir):
    columns, scale, count = {}, None, None
    for item in phase['files']:
        path = Path(workdir) / item['file']
        if not path.is_file():
            raise ValueError('device stress: missing native data file ' + item['file'])
        names, data, npoints = read_raw(path)
        if count is None:
            count = npoints
        elif npoints != count:
            raise ValueError('device stress: inconsistent sample counts across data files')
        if phase['kind'] == 'tran':
            if names[0] != 'time':
                raise ValueError('device stress: transient data without its time scale')
            if scale is None:
                scale = data['time']
            elif data['time'] != scale:
                raise ValueError('device stress: inconsistent time scales across data files')
        elif npoints != 1:
            raise ValueError('device stress: operating-point data must have one sample')
        for vector in item['vectors']:
            key = 'v(' + vector + ')'
            if key not in data:
                raise ValueError('device stress: missing saved terminal voltage ' + key)
            columns[vector] = data[key]
    if phase['kind'] == 'tran' and scale is not None:
        if any(b < a for a, b in zip(scale, scale[1:])):
            raise ValueError('device stress: decreasing transient time')
    return columns, scale, count or 1


def reduce(plan_path, workdir):
    """Per-class maximum terminal-pair stress (V) over every planned phase."""
    plan = json.loads(Path(plan_path).read_text())
    if plan.get('schema') != SCHEMA:
        raise ValueError('device stress: wrong plan schema')
    best = {group: 0.0 for group in GROUPS}
    worst = {group: None for group in GROUPS}
    evaluated = {group: 0 for group in GROUPS}
    for phase in plan['phases']:
        columns, scale, count = _phase_data(phase, workdir)
        zero = array.array('d', bytes(8 * count))
        extrema = {}

        def column(name):
            return zero if name is None else columns[name]

        def span(name):
            if name not in extrema:
                data = column(name)
                extrema[name] = (min(data), max(data))
            return extrema[name]

        for cls in GROUPS:
            ranked = []
            for a, b, label, path, model in phase['pairs'][cls]:
                (amin, amax), (bmin, bmax) = span(a), span(b)
                ranked.append((max(amax - bmin, bmax - amin), a, b, label, path, model))
            ranked.sort(key=lambda item: -item[0])
            for bound, a, b, label, path, model in ranked:
                if bound <= best[cls]:
                    break
                stress = [abs(x - y) for x, y in zip(column(a), column(b))]
                if max(stress) <= best[cls]:
                    continue
                evaluated[cls] += 1
                level = sustained(scale, stress) if phase['kind'] == 'tran' else stress[0]
                if level > best[cls]:
                    best[cls] = level
                    worst[cls] = {'phase': phase['tag'], 'instance': phase['instance'], 'device': path,
                                  'model': model, 'pair': label, 'nodes': [a, b], 'stress_v': level}
    return {'schema': SCHEMA, 'limits_v': LIMITS_V, 'min_hold_s': MIN_HOLD_S,
            'metrics': {metric_key(group): best[group] for group in GROUPS},
            'worst': worst, 'pairs_fully_evaluated': evaluated,
            'device_counts': {cls: sum(p['device_counts'][cls] for p in plan['phases']) for cls in CLASSES},
            'phases': [{'tag': p['tag'], 'kind': p['kind'], 'instance': p['instance'],
                        'files': [f['file'] for f in p['files']],
                        'pairs': {group: len(p['pairs'][group]) for group in GROUPS}} for p in plan['phases']]}


def combine(summaries):
    """Maximum of each group over several decks' reduced summaries."""
    if not summaries:
        raise ValueError('device stress: no deck summary to combine')
    metrics, worst = {}, {}
    for group in GROUPS:
        key = metric_key(group)
        deck, summary = max(summaries.items(), key=lambda item: item[1]['metrics'][key])
        metrics[key] = summary['metrics'][key]
        worst[group] = dict(summary['worst'][group], deck=deck) if summary['worst'][group] else None
    return {'schema': SCHEMA, 'limits_v': LIMITS_V, 'min_hold_s': MIN_HOLD_S, 'decks': sorted(summaries),
            'metrics': metrics, 'worst': worst}


def write_plan(path, deck, phases):
    Path(path).write_text(json.dumps({'schema': SCHEMA, 'deck': deck, 'phases': phases}, indent=1) + '\n')


if __name__ == '__main__':
    print(json.dumps(reduce(sys.argv[1], sys.argv[2]), indent=1))
