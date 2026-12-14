#!/usr/bin/env python3
"""Seed the supply-rail-R DC ramp from the same fixture's C-only solution.

Reads the binary `pi_dc.raw` written by the previous (C-only) stage in the same
deck directory and writes `.nodeset` cards for the next (rails-R) stage: every
DUT device-terminal node and every non-supply DUT node gets its C-only value at
the first ramp point; rail sub-nodes take the C-only value of their supply net
(the fixture's ideal supply voltage). Interior rail-network nodes are left to the
solver (they are linear). Nodesets only choose the starting point of the first
operating point; the converged result is the rails-R circuit's own solution.
Usage: pi_seed.py previous_stage.spice next_stage.spice output.inc
"""
import array
from pathlib import Path
import sys

SUPPLY_V = {'avdd': 3.3, 'avss': 0.0, 'dvss': 0.0, 'dvdd': 1.8}  # fixture sources


def logical(path):
    rows = []
    for line in Path(path).read_text().splitlines():
        if line.startswith('+') and rows:
            rows[-1] += ' ' + line[1:]
        else:
            rows.append(line)
    return rows


def node_vectors(generated):
    """Original extracted node -> simulator vector name, and the device-terminal set."""
    base = Path(generated).with_suffix('')
    shielded = logical(str(base) + '.dut.spice')
    original = logical(str(base) + '.dut.unshielded.spice')
    head = next(r for r in shielded if r.lower().startswith('.subckt sgds_candidate')).split()[2:]
    call = next(r for r in shielded if r.lower().startswith('x_candidate')).split()[1:-1]
    formal = {f.lower(): 'v(x1.' + a.lower() + ')' for f, a in zip(head, call)}
    keep = lambda rows: [r.split() for r in rows if r.strip() and r[0] in 'xXrRcC' and not r.lower().startswith('x_candidate')]
    rows_s, rows_o = keep(shielded), keep(original)
    if len(rows_s) != len(rows_o):
        raise SystemExit('pi_seed: namespaced and native DUT rows differ')
    names, terminals = {}, set()
    for s, o in zip(rows_s, rows_o):
        if s[0][0] in 'xX':
            end = next((k for k, token in enumerate(s[1:], 1) if '=' in token), len(s))
            pairs = list(zip(o[1:end - 1], s[1:end - 1]))
            terminals.update(native for native, _ in pairs)
        else:
            pairs = list(zip(o[1:3], s[1:3]))
        for native, symbol in pairs:
            names[native] = formal.get(symbol.lower(), 'v(x1.x_candidate.' + symbol.lower() + ')')
    return names, terminals


def first_point(raw):
    data = Path(raw).read_bytes()
    split = data.index(b'Binary:\n')
    head = data[:split].decode(errors='replace').splitlines()
    count = int(next(l for l in head if l.startswith('No. Variables:')).split(':')[1])
    start = head.index('Variables:')
    names = [row.split()[1].lower() for row in head[start + 1:start + 1 + count]]
    values = array.array('d')
    values.frombytes(data[split + 8:split + 8 + 8 * count])
    if len(values) != count:
        raise SystemExit('pi_seed: truncated C-only raw')
    return dict(zip(names, values))


def main():
    previous, following, output = map(Path, sys.argv[1:4])
    solution = first_point(previous.parent / 'pi_dc.raw')
    c_names, _ = node_vectors(previous)
    native = {node: solution[key] for node, key in c_names.items() if key in solution}
    r_names, terminals = node_vectors(following)
    cards = []
    for node, key in sorted(r_names.items()):
        if key.startswith('v(x1.__sgds_pin_'):
            continue
        net = node.split('.')[0]
        if node in native:
            value = native[node]
        elif net in SUPPLY_V and node in terminals:
            value = native.get(net, SUPPLY_V[net])
        else:
            continue
        cards.append(f'.nodeset {key}={value!r}')
    cards += [f'.nodeset {key}={value!r}' for key, value in sorted(solution.items())
              if key.startswith('v(') and '.' not in key and key not in ('v(v-sweep)',)]
    if not cards:
        raise SystemExit('pi_seed: no seed nodes')
    output.write_text('* C-only seed for the supply-rail-R ramp\n' + '\n'.join(cards) + '\n')
    print(f'pi_seed: {len(cards)} nodesets -> {output}')


if __name__ == '__main__':
    main()
