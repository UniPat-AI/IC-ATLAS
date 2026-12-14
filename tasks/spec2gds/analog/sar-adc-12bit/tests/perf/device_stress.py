"""Terminal-voltage stress of the extracted devices against absolute class limits.

The pinned sky130A corner models carry no safe-operating-area parameters, so the
check is computed explicitly from node voltages saved during ordinary nominal
stages of the boundary search (the whole search of the input extremes, where a
charge-DAC top plate swings furthest). It adds no simulation and changes no fixture
element: a .save card and one wrdata command observe the same transient. Limits are
absolute device ratings x 1.1: thin-oxide 1.8 V devices 1.98 V, nfet_03v3_nvt
3.63 V, 5 V devices 5.5 V.

For every extracted device of a limited class, the stress of a terminal pair is
the absolute difference of its two node voltages at each saved time point,
linearly interpolated between points. Excursions shorter than the declared hold
are ignored: the reported value of a pair is the largest level the pair stays at
or above throughout some closed interval of that length. Bulk junctions, and
device classes the contract does not limit, are not checked.
"""
import math
from operator import sub
from pathlib import Path

THIN = 'thin'
NVT_03V3 = '3v3'
THICK = 'thick'
KEYS = {THIN: 'adc_multi_boundary.device_overstress_thin_v',
        THICK: 'adc_multi_boundary.device_overstress_thick_v',
        NVT_03V3: 'adc_multi_boundary.device_overstress_3v3_v'}


def device_class(model):
    """Return the limit class of one lower-case extracted device model, or None."""
    name = model.lower()
    if '_01v8' in name or 'special_' in name or 'cap_var_lvt' in name or 'cap_var_hvt' in name:
        return THIN
    if 'nfet_03v3_nvt' in name:
        return NVT_03V3
    if 'g5v0d10v5' in name or '05v0_nvt' in name:
        return THICK
    return None


def terminal_pairs(netlist):
    """Return {class: {(node_a, node_b): first device description}} from one flat subcircuit.

    A limited FET contributes its gate-source, gate-drain and drain-source pairs; a
    limited varactor (c0 c1 b) contributes c0-c1. A device card of a limited class
    with any other terminal layout is an extraction error, never an unchecked device.
    """
    lines = []
    for raw in netlist.splitlines():
        if raw.startswith('+') and lines:
            lines[-1] += ' ' + raw[1:]
        else:
            lines.append(raw)
    subckts = [line.split() for line in lines if line.lower().startswith('.subckt')]
    if len(subckts) != 1:
        raise ValueError('Device stress requires one flat extracted subcircuit')
    pairs = {THIN: {}, NVT_03V3: {}, THICK: {}}
    counts = {THIN: 0, NVT_03V3: 0, THICK: 0}
    for line in lines:
        tokens = line.split()
        if not tokens or tokens[0][0] not in 'xX':
            continue
        at = next((i for i, token in enumerate(tokens) if token.lower().startswith('sky130_')), None)
        if at is None:
            raise ValueError('Extracted device card without a native model: ' + tokens[0])
        kind = device_class(tokens[at])
        if kind is None:
            continue
        terminals = tokens[1:at]
        if 'cap_var' in tokens[at].lower():
            if len(terminals) != 3:
                raise ValueError('Unexpected varactor terminals: ' + tokens[0])
            found = [(terminals[0], terminals[1])]
        else:
            if len(terminals) != 4:
                raise ValueError('Unexpected FET terminals: ' + tokens[0])
            drain, gate, source = terminals[:3]
            found = [(gate, source), (gate, drain), (drain, source)]
        counts[kind] += 1
        for a, b in found:
            if a != b:
                key = (a, b) if a < b else (b, a)
                pairs[kind].setdefault(key, tokens[0] + ' ' + tokens[at])
    return pairs, counts, subckts[0][2:]


def node_vectors(pairs, formals, actuals):
    """Map every stressed subcircuit node to its deck voltage vector, in a fixed order."""
    if len(formals) != len(actuals):
        raise ValueError('Instance terminals do not match the extracted subcircuit')
    ports = dict(zip(formals, actuals))
    nodes = sorted({node for table in pairs.values() for pair in table for node in pair})
    return nodes, [f'v({ports[n]})' if n in ports else f'v(xdut.{n})' for n in nodes]


def instrument(deck_text, vectors, filename):
    """Observe the listed vectors of the existing transient; nothing else changes."""
    if deck_text.count('.control') != 1 or deck_text.count('.endc') != 1:
        raise ValueError('Device stress requires one control block')
    if not vectors:
        return deck_text
    lines = '.save ' + ' '.join(vectors) + '\n.control'
    observer = ('set numdgt=9\nset wr_singlescale\nwrdata ' + filename + ' ' + ' '.join(vectors) + '\n.endc')
    return deck_text.replace('.control', lines, 1).replace('.endc', observer, 1)


def read_columns(path, width, endpoint):
    """Read a complete wr_singlescale file; anything short of that is a data error."""
    rows = []
    for line in Path(path).read_text().splitlines():
        if not line.strip():
            continue
        row = [float(value) for value in line.split()]
        if len(row) != width + 1 or not all(map(math.isfinite, row)):
            raise ValueError('Malformed or nonfinite device-stress data')
        rows.append(row)
    if len(rows) < 10 or rows[0][0] != 0 or abs(rows[-1][0] - endpoint) > endpoint * 1e-6:
        raise ValueError('Incomplete device-stress data')
    columns = list(zip(*rows))
    if any(a > b for a, b in zip(columns[0], columns[0][1:])):
        raise ValueError('Nonmonotonic device-stress time points')
    return columns


def _holds(times, values, level, hold):
    start = times[0] if values[0] >= level else None
    for k in range(len(times) - 1):
        low, high = values[k], values[k + 1]
        if start is None:
            if low < level <= high:
                start = times[k] + (level - low) / (high - low) * (times[k + 1] - times[k])
        elif high < level:
            stop = times[k] + (low - level) / (low - high) * (times[k + 1] - times[k])
            if stop - start >= hold:
                return True
            start = None
    return start is not None and times[-1] - start >= hold


def held_level(times, values, hold, floor=None, resolution=1e-6):
    """Largest level (to resolution) that values stays at or above for hold seconds."""
    top = max(values)
    if _holds(times, values, top, hold):
        return top
    low = min(values) if floor is None else floor
    if not _holds(times, values, low, hold):
        return low
    while top - low > resolution:
        middle = 0.5 * (low + top)
        if _holds(times, values, middle, hold):
            low = middle
        else:
            top = middle
    return low


def reduce_stage(columns, nodes, pairs, hold):
    """Return {class: {'value', 'peak', 'pair', 'device'}} of one saved stage."""
    times = columns[0]
    index = {node: columns[i + 1] for i, node in enumerate(nodes)}
    result = {}
    for kind, table in pairs.items():
        ranked = []
        for pair in table:
            ranked.append((max(map(abs, map(sub, index[pair[0]], index[pair[1]]))), pair))
        ranked.sort(key=lambda item: (-item[0], item[1]))
        best = {'value': 0.0, 'peak': 0.0, 'pair': None, 'device': None}
        for peak, pair in ranked:
            if peak <= best['value']:
                break
            values = list(map(abs, map(sub, index[pair[0]], index[pair[1]])))
            level = held_level(times, values, hold, floor=best['value'])
            if level > best['value']:
                best = {'value': level, 'peak': peak, 'pair': list(pair), 'device': table[pair]}
        result[kind] = best
    return result


def merge(total, stage, label):
    for kind, item in stage.items():
        if kind not in total or item['value'] > total[kind]['value']:
            total[kind] = dict(item, stage=label)
    return total


def summarize(records, spec):
    """Worst held stress per class over the declared cases; 0 for an absent class."""
    expected = sorted(spec['cases'])
    actual = sorted(f"p{r['input_index']}_{r['direction']}" for r in records)
    if actual != expected:
        raise ValueError('Missing or duplicate device-stress case')
    total = {}
    for record in records:
        for kind, item in record.get('device_stress', {}).items():
            if kind not in total or item['value'] > total[kind]['value']:
                total[kind] = item
    return {key: total[kind]['value'] if kind in total else 0.0 for kind, key in KEYS.items()}, total
