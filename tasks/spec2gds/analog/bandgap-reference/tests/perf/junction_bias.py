"""Forward bias of MOSFET source/drain-to-bulk junctions from the temperature sweeps.

No analysis is added. The deck builder makes each temperature-sweep deck write the source, drain
and bulk voltages of every MOSFET of the candidate's canonical extracted netlist with ngspice
``write`` (binary raw) after the sweep it already runs; the runner reduces those samples here.

The pinned BSIM4 models give a MOS junction a diode and nothing else: a forward-biased p+/n-well
junction is the emitter of a vertical p+/well/substrate bipolar in silicon, and the models carry no
collector current. Forward conduction through a MOS junction is therefore outside what these models
describe, and a reference built on it has no meaning beyond the simulator. The value reported for a
sweep is the largest forward bias of any source or drain junction of any MOSFET at any of its
points (0 when none is forward biased): V(s or d) - V(bulk) for a p-channel device, the opposite
for an n-channel one. PDK diodes and bipolars are not MOSFETs and are not checked.
"""
import array
import json
import math
from pathlib import Path
import sys

SCHEMA = 'ams.mos-junction-forward-bias.v1'
CHUNK = 64
WORST_LISTED = 8


def _logical(text):
    rows = []
    for raw in text.splitlines():
        line = raw.split(' $', 1)[0].strip()
        if not line or line.startswith('*'):
            continue
        if line.startswith('+'):
            if not rows:
                raise ValueError('junction bias: continuation line without a card')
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
                raise ValueError('junction bias: malformed or nested .subckt')
            current = (tokens[1].lower(), [t.lower() for t in tokens[2:] if '=' not in t], [])
        elif head == '.ends':
            if current is None:
                raise ValueError('junction bias: unmatched .ends')
            if current[0] in defs:
                raise ValueError('junction bias: duplicate subcircuit ' + current[0])
            defs[current[0]] = (current[1], current[2])
            current = None
        elif current is not None:
            current[2].append(tokens)
    if current is not None:
        raise ValueError('junction bias: unterminated .subckt')
    return defs


def polarity(model):
    """+1 for a p-channel MOSFET, -1 for an n-channel one, None for any other device."""
    name = model.lower()
    if name.startswith('sky130_fd_pr__'):
        name = name[len('sky130_fd_pr__'):]
    if 'pfet' in name:
        return 1
    if 'nfet' in name:
        return -1
    return None


def fets(dut_text, instance_row):
    """MOSFETs under one deck instance: path, model, polarity and d/s/b ngspice node names.

    A node is ``None`` for ground, the deck node for a top-level connection and
    ``<instance path>.<node>`` inside a subcircuit.
    """
    defs = _subckts(_logical(dut_text))
    tokens = instance_row.split()
    if len(tokens) < 3 or tokens[-1].lower() not in defs:
        raise ValueError('junction bias: deck instance does not call a candidate subcircuit')
    found = []

    def expand(path, subckt, actual, depth):
        if depth > 32:
            raise ValueError('junction bias: subcircuit nesting too deep')
        ports, body = defs[subckt]
        if len(actual) != len(ports):
            raise ValueError('junction bias: port count mismatch for ' + path)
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
                raise ValueError('junction bias: malformed instance ' + card[0])
            model, nodes = positional[-1].lower(), positional[:-1]
            child = path + '.' + card[0].lower()
            if model in defs:
                expand(child, model, [node(n) for n in nodes], depth + 1)
                continue
            sign = polarity(model)
            if sign is None:
                continue
            if len(nodes) != 4:
                raise ValueError('junction bias: MOSFET without four terminals: ' + child)
            found.append({'path': child, 'model': model, 'sign': sign, 'd': node(nodes[0]),
                          's': node(nodes[2]), 'b': node(nodes[3])})

    expand(tokens[0].lower(), tokens[-1].lower(), [None if t == '0' else t.lower() for t in tokens[1:-1]], 0)
    return found


def instrument(dut_path, instance_row, points):
    """Control lines for the current sweep plot and the plan used by ``reduce``."""
    found = fets(Path(dut_path).read_text(), instance_row)
    vectors = sorted({n for fet in found for n in (fet['d'], fet['s'], fet['b']) if n})
    control, files = ['set filetype=binary'], []
    for start in range(0, len(vectors), CHUNK):
        chunk = vectors[start:start + CHUNK]
        name = f'junction_{start // CHUNK}.raw'
        control.append('write ' + name + ' ' + ' '.join('v(' + v + ')' for v in chunk))
        files.append({'file': name, 'vectors': chunk})
    if not vectors:
        control = []
    return control, {'schema': SCHEMA, 'points': points, 'fets': found, 'files': files}


def read_raw(path):
    """Read an ngspice real binary raw file written on this machine."""
    data = Path(path).read_bytes()
    marker = b'Binary:\n'
    index = data.find(marker)
    if index < 0:
        raise ValueError(f'junction bias: {path} is not a binary ngspice raw file')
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
                raise ValueError(f'junction bias: {path}: malformed variable record')
            names.append(fields[2].strip().lower())
    if flags != 'real' or not nvars or not npoints or len(names) != nvars:
        raise ValueError(f'junction bias: {path}: unsupported or inconsistent raw header')
    payload = data[index + len(marker):]
    if len(payload) != 8 * nvars * npoints:
        raise ValueError(f'junction bias: {path}: truncated or oversized binary data')
    values = array.array('d')
    values.frombytes(payload)
    if not all(map(math.isfinite, values)):
        raise ValueError(f'junction bias: {path}: nonfinite sample')
    return {name: values[k::nvars] for k, name in enumerate(names)}, npoints


def reduce(plan_path, workdir):
    """Largest forward bias over every planned MOSFET and sweep point, with the worst devices."""
    plan = json.loads(Path(plan_path).read_text())
    if plan.get('schema') != SCHEMA:
        raise ValueError('junction bias: wrong plan schema')
    columns = {}
    for item in plan['files']:
        path = Path(workdir) / item['file']
        if not path.is_file():
            raise ValueError('junction bias: missing native data file ' + item['file'])
        data, npoints = read_raw(path)
        if npoints != plan['points']:
            raise ValueError(f'junction bias: {item["file"]} holds {npoints} points, expected {plan["points"]}')
        for vector in item['vectors']:
            key = 'v(' + vector + ')'
            if key not in data:
                raise ValueError('junction bias: missing saved terminal voltage ' + key)
            columns[vector] = data[key]
    zero = [0.0] * plan['points']
    rows = []
    for fet in plan['fets']:
        d, s, b = (columns[fet[t]] if fet[t] else zero for t in 'dsb')
        sign = fet['sign']
        worst, where, junction = None, None, None
        for point, (vd, vs, vb) in enumerate(zip(d, s, b)):
            for label, level in (('source', sign * (vs - vb)), ('drain', sign * (vd - vb))):
                if worst is None or level > worst:
                    worst, where, junction = level, point, label
        rows.append({'device': fet['path'], 'model': fet['model'], 'junction': junction,
                     'point': where, 'forward_v': worst})
    rows.sort(key=lambda row: -row['forward_v'])
    return {'schema': SCHEMA, 'fets_checked': len(rows), 'points': plan['points'],
            'forward_v': max(rows[0]['forward_v'], 0.0) if rows else 0.0, 'worst': rows[:WORST_LISTED]}


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('usage: junction_bias.py plan.json workdir')
    print(json.dumps(reduce(sys.argv[1], sys.argv[2])))
