"""Device terminal-voltage stress from node voltages the LDO decks already save.

The pinned PDK corner models carry no safe-operating-area parameters, so the
rating check is explicit. Every checked device of the flat canonical extracted
netlist (dut.spice) is located through its simulator node names. Its stress is
max(|Vgs|, |Vgd|, |Vds|) for MOSFETs and |V(c0) - V(c1)| for the gate-oxide
varactors; bulk junctions are not checked. In a transient, an excursion
shorter than MIN_DURATION_S is ignored: a terminal pair's transient stress is
the largest V for which |V_xy| >= V holds without interruption for at least
MIN_DURATION_S (linear interpolation between the native time points). At an
operating point it is the value itself. No simulation is added or changed.
"""
import math
import re
from pathlib import Path

PDK_PREFIX = 'sky130_fd_pr__'
# Absolute device rating x 1.1, per checked device class.
CLASS_LIMITS_V = {'thin': 1.98, '3v3': 3.63, 'thick': 5.5}
CLASS_KEYS = {'thin': 'device_overstress_thin_v', '3v3': 'device_overstress_3v3_v',
              'thick': 'device_overstress_thick_v'}
MIN_DURATION_S = 1e-9
_TOLERANCE_V = 1e-9


def device_class(model):
    """Checked rating class of a PDK device model, or None (not checked)."""
    name = model.lower()
    if not name.startswith(PDK_PREFIX):
        return None
    name = name[len(PDK_PREFIX):]
    if name in ('cap_var_lvt', 'cap_var_hvt') or '_01v8' in name or name.startswith('special_'):
        return 'thin'
    if name.startswith('nfet_03v3_nvt'):
        return '3v3'
    if 'g5v0d10v5' in name or '05v0_nvt' in name:
        return 'thick'
    return None


def _logical_lines(text):
    return re.sub(r'\n[ \t]*\+[ \t]*', ' ', text).splitlines()


def _instance_nodes(tokens):
    end = next((i for i, p in enumerate(tokens) if '=' in p or p.lower() == 'params:'), len(tokens))
    if end < 3:
        raise ValueError('Malformed subcircuit instance: ' + ' '.join(tokens)[:200])
    return [t.lower() for t in tokens[1:end - 1]], tokens[end - 1].lower()


def dut_devices(dut_path, deck_path, instance='x_dut'):
    """Checked devices of the bound DUT with the simulator node names of their terminals."""
    subckts, current = {}, None
    for line in _logical_lines(Path(dut_path).read_text()):
        tokens = line.split()
        if not tokens or tokens[0].startswith('*'):
            continue
        head = tokens[0].lower()
        if head == '.subckt':
            if current is not None or len(tokens) < 2 or tokens[1].lower() in subckts:
                raise ValueError('Ambiguous subcircuit definition in the bound DUT')
            current = tokens[1].lower()
            ports = [t.lower() for t in tokens[2:]]
            if any('=' in p for p in ports):
                raise ValueError('Parameterized subcircuit in the bound DUT')
            subckts[current] = (ports, [])
        elif head == '.ends':
            current = None
        elif current is not None and head.startswith('x'):
            nodes, model = _instance_nodes(tokens)
            subckts[current][1].append((tokens[0].lower(), nodes, model))
    top = None
    for line in _logical_lines(Path(deck_path).read_text()):
        tokens = line.split()
        if tokens and tokens[0].lower() == instance:
            if top is not None:
                raise ValueError('Repeated DUT instance in the fixture deck')
            top = _instance_nodes(tokens)
    if top is None or top[1] not in subckts or len(subckts[top[1]][0]) != len(top[0]):
        raise ValueError('The fixture DUT instance does not match the bound DUT wrapper')
    devices, counts = [], {name: 0 for name in CLASS_LIMITS_V}

    def expand(name, path, actual, depth):
        if depth > 64:
            raise ValueError('Bound DUT hierarchy is too deep')
        ports, elements = subckts[name]

        def resolve(node):
            if node == '0':
                return '0'
            return actual[node] if node in actual else path + '.' + node
        for element, nodes, model in elements:
            if model in subckts:
                child = subckts[model][0]
                if len(child) != len(nodes):
                    raise ValueError('Bound DUT instance/terminal count mismatch: ' + element)
                expand(model, path + '.' + element, dict(zip(child, map(resolve, nodes))), depth + 1)
                continue
            kind = device_class(model)
            if kind is None:
                continue
            short = model[len(PDK_PREFIX):]
            if short.startswith('cap_var_'):
                if len(nodes) != 3:
                    raise ValueError('Unsupported varactor terminals: ' + element)
                pairs = {'c0c1': (resolve(nodes[0]), resolve(nodes[1]))}
            else:
                if len(nodes) != 4:
                    raise ValueError('Unsupported MOSFET terminals: ' + element)
                d, g, s = map(resolve, nodes[:3])
                pairs = {'gs': (g, s), 'gd': (g, d), 'ds': (d, s)}
            devices.append({'instance': path + '.' + element, 'model': model, 'class': kind, 'pairs': pairs})
            counts[kind] += 1
    expand(top[1], instance, dict(zip(subckts[top[1]][0], top[0])), 0)
    return {'devices': devices, 'class_device_counts': counts}


def _pair_table(raw, devices):
    """Unique node pairs per class with their raw columns; missing nodes are errors."""
    ground = raw.variable_count  # index of an appended constant 0 V column
    index = raw.voltage_indices
    table = {}
    for device in devices:
        for label, (a, b) in device['pairs'].items():
            try:
                columns = tuple(ground if n == '0' else index[n] for n in (a, b))
            except KeyError as error:
                raise ValueError(f'Missing device terminal voltage {error.args[0]!r} ({device["instance"]})') from None
            key = (device['class'], min(columns), max(columns))
            if key not in table:
                table[key] = {'class': device['class'], 'columns': (min(columns), max(columns)),
                              'example': {'instance': device['instance'], 'model': device['model'],
                                          'pair': label, 'nodes': [a, b]}}
    return list(table.values())


def _longest_run(times, values, level):
    """Longest interval with values >= level of the piecewise-linear trace."""
    best, start = 0.0, (times[0] if values[0] >= level else None)
    for i in range(1, len(times)):
        y0, y1 = values[i - 1], values[i]
        if start is not None:
            if y1 < level:
                t = times[i - 1] + (level - y0) * (times[i] - times[i - 1]) / (y1 - y0)
                best, start = max(best, t - start), None
        elif y1 >= level:
            start = times[i - 1] + (level - y0) * (times[i] - times[i - 1]) / (y1 - y0)
    if start is not None:
        best = max(best, times[-1] - start)
    return best


def _sustained(times, values, duration):
    """Largest V >= 0 with values >= V for an uninterrupted `duration`, else 0."""
    high = max(values)
    if high <= 0 or _longest_run(times, values, 0.0) < duration:
        return 0.0
    if _longest_run(times, values, high) >= duration:
        return high
    low = 0.0
    while high - low > _TOLERANCE_V:
        middle = 0.5 * (low + high)
        if middle <= low or middle >= high:
            break
        if _longest_run(times, values, middle) >= duration:
            low = middle
        else:
            high = middle
    return low


def _result(entry, value, peak, extra=None):
    out = dict(entry['example'], value_v=value, sampled_peak_v=peak)
    out.update(extra or {})
    return out


def operating_point_stress(raw, devices):
    """Static stress at a single-point OP, per class (None when the class is absent)."""
    if raw.point_count != 1:
        raise ValueError('An operating-point stress needs exactly one point')
    row = raw.row(0) + (0.0,)
    best = {}
    for entry in _pair_table(raw, devices):
        a, b = entry['columns']
        value = abs(row[a] - row[b])
        current = best.get(entry['class'])
        if current is None or value > current['value_v']:
            best[entry['class']] = _result(entry, value, value)
    return best


def transient_stress(raw, devices, duration=MIN_DURATION_S):
    """Transient stress per class, ignoring excursions shorter than `duration`."""
    entries = _pair_table(raw, devices)
    if not entries:
        return {}
    times, peaks = [], [0.0] * len(entries)
    columns = [entry['columns'] for entry in entries]
    for point in range(raw.point_count):
        row = raw.row(point) + (0.0,)
        times.append(row[0])
        peaks = list(map(max, peaks, [abs(row[a] - row[b]) for a, b in columns]))
    if len(times) < 2 or times[-1] - times[0] < duration:
        raise ValueError('Transient is too short for the device stress duration rule')
    best = {}
    for kind in sorted({entry['class'] for entry in entries}):
        order = sorted((i for i, entry in enumerate(entries) if entry['class'] == kind),
                       key=lambda i: peaks[i], reverse=True)
        found, position = None, 0
        while position < len(order) and (found is None or peaks[order[position]] > found['value_v']):
            batch = order[position:position + 16]
            position += len(batch)
            series = {i: [] for i in batch}
            for point in range(raw.point_count):
                row = raw.row(point) + (0.0,)
                for i in batch:
                    a, b = columns[i]
                    series[i].append(row[a] - row[b])
            for i in batch:
                if found is not None and peaks[i] <= found['value_v']:
                    break
                signed = series[i]
                value = max(_sustained(times, signed, duration),
                            _sustained(times, [-v for v in signed], duration))
                if found is None or value > found['value_v']:
                    peak = max(range(len(signed)), key=lambda j: abs(signed[j]))
                    found = _result(entries[i], value, peaks[i], {'minimum_duration_s': duration,
                                                                  'sampled_peak_time_s': times[peak]})
        best[kind] = found
    raw.assert_unchanged()
    return best


def summarize(phases, counts):
    """Worst value per class over all phases; 0 when the class is absent."""
    values, worst = {}, {}
    for kind, key in CLASS_KEYS.items():
        candidates = [dict(result, phase=phase) for phase, results in phases.items()
                      for k, result in results.items() if k == kind and result is not None]
        if counts.get(kind, 0) and not candidates:
            raise ValueError('Missing device stress data for checked class ' + kind)
        top = max(candidates, key=lambda r: r['value_v']) if candidates else None
        values[key] = top['value_v'] if top else 0.0
        if not math.isfinite(values[key]) or values[key] < 0:
            raise ValueError('Nonfinite device stress for class ' + kind)
        worst[key] = top
    return values, worst
