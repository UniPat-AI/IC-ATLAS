"""Terminal-voltage stress of the extracted DUT devices in the nominal supply deck.

No new simulation. The nominal `supply_ramp_power` deck additionally saves the
voltage of every DUT net that is a non-bulk terminal of a rated device and
writes those saved vectors with the same 17-digit `wrdata` convention as the
other traces. Corner decks are not used.

Device classes (absolute rating x 1.1; bulk junctions are not checked):
  thin  1.98 V  sky130_fd_pr FETs named *_01v8*, special_* FETs, cap_var_lvt/hvt,
                and sky130_fd_sc_* standard cells other than hvl
  3v3   3.63 V  sky130_fd_pr__nfet_03v3_nvt
  thick 5.50 V  sky130_fd_pr FETs named *g5v0d10v5* or *05v0_nvt*, and
                sky130_fd_sc_hvl standard cells
FET stress is max(|Vgs|, |Vgd|, |Vds|) (terminal order d g s b). A varactor's
stress is |V(c0)-V(c1)|. A standard-cell instance is one device whose stress is
the largest |dV| between any two of its non-bulk pins (VPB/VNB excluded); its
internal nodes are not saved. Every other model is not checked.

Each device's stress is formed at every accepted time point and linearly
interpolated between them. Excursions shorter than 1 ns are ignored: a device's
value is the largest V for which its stress stays >= V over some interval of at
least 1 ns within 0-4 ms. A class reports the largest device value, 0 when the
class is absent.
"""
from array import array
from collections import Counter, deque
from itertools import combinations
import math
from operator import gt, sub
from pathlib import Path
import re
import time as clock

WINDOW_S = 1e-9
ENDPOINT_S = 0.004
CHUNK = 48
PREFIX = 'supply_ramp_device_nodes'
LIMITS = {'thin': 1.98, '3v3': 3.63, 'thick': 5.5}
METRICS = {name: f'supply_ramp_power.device_overstress_{name}_v' for name in LIMITS}
CELL_LIBRARIES = {
    'sky130_fd_sc_hd': '/root/.volare/sky130A/libs.ref/sky130_fd_sc_hd/spice/sky130_fd_sc_hd.spice',
    'sky130_fd_sc_hvl': '/root/.volare/sky130A/libs.ref/sky130_fd_sc_hvl/spice/sky130_fd_sc_hvl.spice'}
BULK_PINS = {'vpb', 'vnb'}
GROUND = {'0', 'gnd'}


def classify(model):
    """Return (class, kind) or (None, None) for an unchecked model."""
    m = model.lower()
    if m.startswith('sky130_fd_pr__'):
        device = m[len('sky130_fd_pr__'):]
        if device in ('cap_var_lvt', 'cap_var_hvt'):
            return 'thin', 'varactor'
        if 'fet' not in device:
            return None, None
        if '_01v8' in device or device.startswith('special_'):
            return 'thin', 'fet'
        if 'nfet_03v3_nvt' in device:
            return '3v3', 'fet'
        if 'g5v0d10v5' in device or '05v0_nvt' in device:
            return 'thick', 'fet'
        return None, None
    if m.startswith('sky130_fd_sc_hvl__'):
        return 'thick', 'cell'
    if m.startswith('sky130_fd_sc_'):
        return 'thin', 'cell'
    return None, None


def _rows(text):
    text = re.sub(r'\n[ \t]*\+[ \t]*', ' ', text)
    return [row.split() for row in text.splitlines() if row.split() and not row.split()[0].startswith('*')]


def _cell_pins(models):
    """Pin order of every used standard cell, from the deck's own cell libraries."""
    wanted = {m for m in models}
    pins = {}
    for library, path in CELL_LIBRARIES.items():
        if not any(m.startswith(library + '__') for m in wanted):
            continue
        for tokens in _rows(Path(path).read_text()):
            if tokens[0].lower() == '.subckt' and tokens[1].lower() in wanted:
                pins[tokens[1].lower()] = [p.lower() for p in tokens[2:] if '=' not in p]
    missing = sorted(wanted - set(pins))
    if missing:
        raise ValueError('Standard-cell pin order unavailable for: ' + ', '.join(missing))
    return pins


def plan(dut_path, binding):
    """Classified devices of the actual simulated DUT and the vectors they need."""
    instance = binding['instance_path'].lower()
    subckts, current = {}, None
    for tokens in _rows(Path(dut_path).read_text()):
        head = tokens[0].lower()
        if head == '.subckt':
            current = tokens[1].lower()
            subckts[current] = {'ports': [p.lower() for p in tokens[2:]], 'rows': []}
        elif head == '.ends':
            current = None
        elif current is not None:
            subckts[current]['rows'].append(tokens)
    wrapper = subckts.get(binding['wrapper'].lower())
    calls = [t for t in (wrapper or {}).get('rows', []) if t[0].lower() == 'x_candidate']
    if len(calls) != 1 or calls[0][-1].lower() not in subckts:
        raise ValueError('Device stress: cannot locate the bound candidate subcircuit')
    pins = [p.lower() for p in calls[0][1:-1]]
    candidate = subckts[calls[0][-1].lower()]
    if len(pins) != len(candidate['ports']):
        raise ValueError('Device stress: candidate call does not match its ports')
    formal = dict(zip(candidate['ports'], pins))

    def vector(net):
        net = net.lower()
        if net in GROUND:
            return None
        if net in formal:
            return f'v({instance}.{formal[net]})'
        return f'v({instance}.x_candidate.{net})'

    rated, unchecked, cells = [], Counter(), set()
    for tokens in candidate['rows']:
        if tokens[0][0].lower() != 'x':
            continue
        end = next((i for i, p in enumerate(tokens) if '=' in p or p.lower() == 'params:'), len(tokens))
        model, terminals = tokens[end - 1].lower(), tokens[1:end - 1]
        if model in subckts:
            raise ValueError('Device stress requires a flat extracted DUT: ' + tokens[0])
        cls, kind = classify(model)
        if cls is None:
            unchecked[model] += 1
            continue
        if kind == 'cell':
            cells.add(model)
        rated.append((tokens[0], model, cls, kind, terminals))
    cell_pins = _cell_pins(cells) if cells else {}
    devices = []
    for name, model, cls, kind, terminals in rated:
        if kind == 'fet':
            if len(terminals) != 4:
                raise ValueError(f'Device stress: {name} is not a four-terminal FET')
            d, g, s = terminals[:3]
            nets = [(g, s), (g, d), (d, s)]
        elif kind == 'varactor':
            if len(terminals) < 2:
                raise ValueError(f'Device stress: {name} lacks two capacitor terminals')
            nets = [(terminals[0], terminals[1])]
        else:
            order = cell_pins[model]
            if len(order) != len(terminals):
                raise ValueError(f'Device stress: {name} does not match the {model} pin order')
            live = [n for p, n in zip(order, terminals) if p not in BULK_PINS]
            nets = list(combinations(live, 2))
        pairs = sorted({tuple(sorted((vector(a) or '', vector(b) or ''))) for a, b in nets
                        if (vector(a) or '') != (vector(b) or '')})
        devices.append({'name': name, 'model': model, 'class': cls, 'kind': kind,
                        'terminals': terminals, 'pairs': pairs})
    vectors = sorted({v for d in devices for pair in d['pairs'] for v in pair if v})
    chunks = [vectors[i:i + CHUNK] for i in range(0, len(vectors), CHUNK)]
    files = [f'{PREFIX}_{i}.data' for i in range(len(chunks))]
    saved = {c['voltage'].lower() for c in binding['channels']}
    extra = [v for v in vectors if v not in saved]
    save = ''.join('.save ' + ' '.join(extra[i:i + CHUNK]) + '\n' for i in range(0, len(extra), CHUNK))
    control = ''.join(f'set wr_singlescale\nwrdata ./{f} ' + ' '.join(c) + '\n' for f, c in zip(files, chunks))
    native = {v: k for k, v in binding.get('native_node_to_spice_symbol', {}).items()}
    return {'devices': devices, 'vectors': vectors, 'files': files, 'chunks': chunks,
            'save': save, 'control': control, 'unchecked_models': dict(sorted(unchecked.items())),
            'native_names': native}


def _read(path, count):
    values, rows = array('d'), 0
    with open(path) as stream:
        for line in stream:
            parts = line.split()
            if not parts:
                continue
            if len(parts) != count + 1:
                raise ValueError(f'{path}: invalid device-voltage trace row')
            values.extend(map(float, parts))
            rows += 1
    if not all(map(math.isfinite, values)):
        raise ValueError(f'{path}: nonfinite device-voltage sample')
    width = count + 1
    time = values[0::width]
    if rows < 10 or abs(time[0]) > 1e-12:
        raise ValueError(f'{path}: missing transient beginning')
    if abs(time[-1] - ENDPOINT_S) > 1e-10 * ENDPOINT_S:
        raise ValueError(f'{path}: incomplete transient endpoint')
    if any(map(gt, time[:-1], time[1:])):
        raise ValueError(f'{path}: nonmonotonic time')
    return time, [values[i::width] for i in range(1, width)]


def sustained_max(t, s, window=WINDOW_S):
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
        raise ValueError('Device-voltage trace is shorter than the excursion window')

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


def reduce(device_plan, work):
    """Return (record, values) for the three class maxima."""
    work, began = Path(work), clock.monotonic()
    columns, time = {}, None
    for name, chunk in zip(device_plan['files'], device_plan['chunks']):
        t, data = _read(work / name, len(chunk))
        if time is None:
            time = t
        elif t != time:
            raise ValueError(f'{name}: device-voltage time base differs between files')
        columns.update(zip(chunk, data))
    zero = None

    def series(pair):
        nonlocal zero
        a, b = pair
        if a and b:
            return array('d', map(abs, map(sub, columns[a], columns[b])))
        if a or b:
            return array('d', map(abs, columns[a or b]))
        if zero is None:
            zero = array('d', bytes(8 * len(time)))
        return zero

    peaks = {}
    for device in device_plan['devices']:
        for pair in device['pairs']:
            if pair not in peaks:
                peaks[pair] = max(series(pair)) if time is not None else 0.0
    native = device_plan.get('native_names', {})
    record = {'window_s': WINDOW_S, 'interval_s': [0.0, ENDPOINT_S], 'limits_v': LIMITS,
              'unchecked_models': device_plan['unchecked_models'], 'classes': {}}
    values = {}
    for cls in LIMITS:
        members = [d for d in device_plan['devices'] if d['class'] == cls]
        ranked = sorted(members, key=lambda d: max((peaks[p] for p in d['pairs']), default=0.0), reverse=True)
        best, worst, evaluated = 0.0, None, 0
        for device in ranked:
            peak = max((peaks[p] for p in device['pairs']), default=0.0)
            if peak <= best:
                break
            stress = list(map(max, *(series(p) for p in device['pairs']))) if len(device['pairs']) > 1 \
                else series(device['pairs'][0])
            value, start = sustained_max(time, stress)
            evaluated += 1
            if value > best:
                best = value
                worst = {'device': device, 'sustained_v': value, 'interval_start_s': start,
                         'unfiltered_peak_v': peak}
        if worst is not None:
            device = worst.pop('device')
            # Diagnostic only: which terminal pair holds the worst sustained level.
            held = {pair: sustained_max(time, series(pair))[0] for pair in device['pairs']}
            pair = max(held, key=held.get)
            worst = dict(worst, device=device['name'], model=device['model'],
                         terminals=[native.get(n.lower(), n) for n in device['terminals']],
                         worst_pair=[native.get(v[len(v.rsplit('.', 1)[0]) + 1:-1], v) if v else '0' for v in pair],
                         worst_pair_sustained_v=held[pair])
        values[METRICS[cls]] = best
        # Diagnostic only: unfiltered excursions above the limit and their longest duration.
        over = [d for d in ranked if max((peaks[p] for p in d['pairs']), default=0.0) > LIMITS[cls]]
        longest = max((longest_above(time, list(map(max, *(series(p) for p in d['pairs'])))
                                     if len(d['pairs']) > 1 else series(d['pairs'][0]), LIMITS[cls])
                       for d in over), default=0.0)
        record['classes'][cls] = {
            'metric': METRICS[cls], 'limit_v': LIMITS[cls], 'devices': len(members),
            'models': dict(sorted(Counter(d['model'] for d in members).items())),
            'unfiltered_peak_v': max((max((peaks[p] for p in d['pairs']), default=0.0) for d in members), default=0.0),
            'sustained_v': best, 'devices_evaluated': evaluated, 'worst': worst,
            'devices_above_limit_unfiltered': len(over), 'longest_excursion_above_limit_s': longest}
    record['saved_vectors'] = len(device_plan['vectors'])
    record['time_points'] = 0 if time is None else len(time)
    record['reduction_seconds'] = clock.monotonic() - began
    return record, values
