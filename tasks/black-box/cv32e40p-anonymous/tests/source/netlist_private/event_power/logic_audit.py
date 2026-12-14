"""Stream a complete power window and check every combinational leaf function.

Every complete VCD timestamp block is a settled zero-delay observation. After
the first complete state, only gates whose input OR output codes changed need
reevaluation. FF/latch event histories are not inferred from post-delta VCD.
"""
from pathlib import Path
import collections
import hashlib
import itertools
import json


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def audit(graph_path, liberty_path, vcd_path, scope, output, timing):
    metadata = timing.liberty_metadata(Path(liberty_path).read_text())
    graph = json.loads(Path(graph_path).read_text())
    if set(graph['modules']) != {'dut'}:
        raise ValueError('this native flat-task logic audit requires the accepted single dut graph')
    cells = graph['modules']['dut']['cells']
    types = {name: cell['type'] for name, cell in cells.items()}
    functions = {}
    stateful = collections.Counter()
    for typ in set(types.values()):
        meta = metadata[typ]
        if (any(k in meta for k in ('ff', 'latch', 'statetable'))
                or any(p.get('direction') == 'internal' or 'state_function' in p
                       for p in meta['pins'].values())):
            continue
        outputs = {}
        for pin, info in meta['pins'].items():
            if info['direction'] != 'output':
                continue
            expression = info.get('function')
            if expression is None:
                raise ValueError('combinational physical output has no Liberty function: ' + typ + '/' + pin)
            inputs = tuple(n for n, p in meta['pins'].items() if p['direction'] == 'input')
            lut = []
            for bits in itertools.product((False, True), repeat=len(inputs)):
                values = dict(zip(inputs, bits))
                lut.append(int(timing.bool_function(expression, values.__getitem__)))
            outputs[pin] = (inputs, tuple(lut))
        functions[typ] = outputs
    root = scope.split('/')
    declarations = collections.defaultdict(dict)
    scopes = []
    external = {t: {p: d for p, d in metadata[t]['pins'].items()
                    if d.get('direction') in ('input', 'output', 'inout')} for t in types.values()}
    expected_pins = sum(len(external[t]) for t in types.values())
    with Path(vcd_path).open() as stream:
        for line in stream:
            words = line.split()
            if line.startswith('$scope '):
                scopes.append(words[2])
            elif line.startswith('$upscope'):
                scopes.pop()
            elif line.startswith('$var ') and len(scopes) == len(root) + 1 and scopes[:len(root)] == root:
                name, pin = scopes[-1], words[4].lstrip('\\')
                if name in types and pin in external[types[name]]:
                    if words[2] != '1' or pin in declarations[name]:
                        raise ValueError('non-scalar or duplicate physical pin declaration')
                    declarations[name][pin] = words[3]
            elif line.startswith('$enddefinitions'):
                break
        if set(declarations) != set(types):
            raise ValueError('VCD and accepted physical leaf instances differ')
        if any(set(declarations[n]) != set(external[t]) for n, t in types.items()):
            raise ValueError('VCD omits an actual physical pin')
        if sum(map(len, declarations.values())) != expected_pins:
            raise ValueError('physical pin inventory differs')
        checks = []
        watch = collections.defaultdict(set)
        comb_cells = 0
        for name, typ in types.items():
            if typ not in functions:
                stateful[typ] += 1
                continue
            if functions[typ]:
                comb_cells += 1
            for pin, (inputs, lut) in functions[typ].items():
                indices = tuple(declarations[name][p] for p in inputs)
                target = declarations[name][pin]
                index = len(checks)
                checks.append((name, typ, pin, indices, target, lut))
                for code in (*indices, target):
                    watch[code].add(index)
        values, dirty, initialized = {}, set(), False
        comparisons = snapshots = violations = unknowns = 0
        by_type = collections.Counter()
        examples = []
        tick = None

        def flush():
            nonlocal initialized, comparisons, snapshots, violations, unknowns
            if not dirty and initialized:
                return
            active = dirty if initialized else range(len(checks))
            for index in active:
                name, typ, pin, inputs, target, lut = checks[index]
                bits = [values.get(c) for c in inputs]
                got = values.get(target)
                if got not in ('0', '1') or any(b not in ('0', '1') for b in bits):
                    unknowns += 1
                    if len(examples) < 16:
                        examples.append({'time_tick': tick, 'cell': name, 'pin': pin,
                                         'reason': 'unknown or absent physical pin'})
                    continue
                packed = 0
                for bit in bits:
                    packed = (packed << 1) | (bit == '1')
                comparisons += 1
                by_type[typ] += 1
                if lut[packed] != (got == '1'):
                    violations += 1
                    if len(examples) < 16:
                        examples.append({'time_tick': tick, 'cell': name, 'type': typ,
                                         'pin': pin, 'inputs': bits, 'actual': got,
                                         'expected': str(lut[packed])})
            initialized = True
            snapshots += 1
            dirty.clear()

        for raw in stream:
            line = raw.strip()
            if not line or line.startswith('$'):
                continue
            if line[0] == '#':
                if values:
                    flush()
                next_tick = int(line[1:])
                if tick is not None and next_tick < tick:
                    raise ValueError('VCD time decreased')
                tick = next_tick
            elif line[0] in '01xXzZ':
                code, value = line[1:], line[0].lower()
                if code in watch and values.get(code) != value:
                    values[code] = value
                    dirty.update(watch[code])
            elif line[0] in 'bB':
                value, code = line[1:].split()
                if code in watch:
                    if len(value) != 1:
                        raise ValueError('physical scalar code received a vector value')
                    if values.get(code) != value.lower():
                        values[code] = value.lower()
                        dirty.update(watch[code])
        flush()
    result = {'format': 'chip-native-all-combinational-window-logic-audit-v1',
              'qualified': initialized and comparisons > 0 and violations == unknowns == 0,
              'code_sha256': sha(__file__), 'physical_graph_sha256': sha(graph_path),
              'liberty_sha256': sha(liberty_path), 'window_vcd_sha256': sha(vcd_path),
              'scope': scope, 'physical_leaf_cells': len(cells), 'physical_pins': expected_pins,
              'checked_combinational_cell_instances': comb_cells,
              'first_complete_state_output_checks': len(checks),
              'settled_changed_states_checked': snapshots, 'evaluated_outputs': comparisons,
              'violations': violations, 'unknown_or_missing_output_evaluations': unknowns,
              'checked_by_type': dict(by_type), 'examples': examples,
              'sequential_cell_instances_not_reconstructed': dict(stateful),
              'event_scope': 'All combinational outputs at the first complete window state, and every affected input/output after each complete timestamp block through EOF. Unchanged functions retain their already verified values.',
              'sequential_scope': 'FF/latch event order is provided by the exact raw native model and independently bound complete functional execution; this checker does not infer intra-delta state transitions or unconditional Q/QN complement from post-delta VCD.'}
    Path(output).write_text(json.dumps(result, indent=2) + '\n')
    return result
