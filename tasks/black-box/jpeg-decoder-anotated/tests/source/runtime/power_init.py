"""Private P-only initialization support for the exact original Nangate UDP model.

The original vendor file is always compiled unchanged. This module derives a
separate P structural view and private cell/UDP clones. The only behavioral
change in a clone is a legal UDP initial value; tables, gates and notifier
logic retain their original text. F/probe must never consume the P view.
"""
import hashlib
import json
from pathlib import Path
import re

MODEL_SHA = '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
LIBERTY_SHA = '8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1'
PROFILE_SHA = 'ee4a10978cf034b4137d6b4782abf2fac513b626536923286919c5421cf42b4f'
RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
FORMAT = 'chip-official-udp-power-initial-state-estimation-v1'
PREFIX = '__chip_p_'
IDENT = r'(?:\\[^\s]+(?=\s)|[A-Za-z_][A-Za-z0-9_$]*)'
MODULE = re.compile(r'^\s*module\s+(' + IDENT + r')\s*\(.*\);\s*$')
INSTANCE = re.compile(r'^\s*(' + IDENT + r')\s+(' + IDENT + r')\s*\((.*)\);\s*$')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _name(token):
    token = token.strip()
    return token[1:] if token.startswith('\\') else token


def _fill(fill, seed, path):
    if fill in ('0', '1'):
        return fill
    if fill != 'random' or type(seed) is not int:
        raise ValueError('invalid P-only initial-state mode')
    key = json.dumps({'seed': seed, 'leaf_path': path, 'logical_state_bit': 0},
                     sort_keys=True, separators=(',', ':')).encode('ascii')
    return str(hashlib.sha256(key).digest()[0] & 1)


def source_inventory(model):
    if digest(model) != MODEL_SHA:
        raise ValueError('exact original Nangate model required')
    text = model.decode('ascii')
    modules = {m.group(1): m.group(0) for m in re.finditer(
        r'(?ms)^module\s+(\w+)\s*\(.*?^endmodule\n', text)}
    primitives = {_name(m.group(1)): m.group(0) for m in re.finditer(
        r'(?ms)^primitive\s+(' + IDENT + r')\s*\(.*?^endprimitive\n', text)}
    states = {}
    cells = {}
    for typ, body in modules.items():
        pins = {}
        for direction, pin in re.findall(r'^  (input|output|inout) (\w+);$', body, re.M):
            if pin in pins:
                raise ValueError('duplicate vendor pin')
            pins[pin] = {'direction': direction, 'width': 1}
        cells[typ] = {'module_sha256': digest(body.encode('ascii')), 'pins': pins}
        references = set(re.findall(r'\\(seq_\w+)\s*\(', body))
        if not references:
            continue
        if references != {'seq_' + typ}:
            raise ValueError('unqualified official sequential primitive')
        prim = primitives['seq_' + typ]
        if (re.findall(r'^  reg (\w+);$', body, re.M) != ['NOTIFIER']
                or re.findall(r'^  reg (\w+);$', prim, re.M) != ['IQ']
                or re.search(r'\binitial\b', prim)):
            raise ValueError('official sequential storage declaration changed')
        states[typ] = {'primitive': 'seq_' + typ, 'udp_state': 'IQ',
                       'kind': 'statetable' if typ.startswith('CLKGATE') else ('latch' if typ.startswith(('DLH_', 'DLL_', 'TLAT_')) else 'ff'),
                       'logical_state_bits': 1,
                       'pins': cells[typ]['pins'],
                       'primitive_sha256': digest(prim.encode('ascii')),
                       'module_sha256': cells[typ]['module_sha256'],
                       'initial_value': 'x', 'notifier_is_storage': False,
                       'state_location': 'Anonymous sequential UDP reg IQ; cell IQ is a wire, NOTIFIER is not storage.'}
    return modules, primitives, cells, states


def make_catalog(model):
    modules, primitives, cells, states = source_inventory(model)
    return {'format': 'chip-official-nangate-private-catalog-v1',
            'status': 'Pinned private structural inventory; backend and P qualification are separate.',
            'simulation_model_sha256': digest(model),
            'model_sha256': digest(model),
            'liberty_sha256': LIBERTY_SHA,
            'private_functional_profile_sha256': PROFILE_SHA,
            'functional_profile': {'defines': ['TETRAMAX'],
                                   'undefined': ['NTC', 'RECREM'],
                                   'specify': False, 'sdf': False},
            'supported_cell_types': sorted(modules), 'cells': cells,
            'state_cells': states, 'INIT_Q_supported_cell_types': [],
            'liberty_internal_pins': {typ: ['IQ'] for typ in sorted(states) if typ.startswith('CLKGATE')},
            'missing_physical_only_cell_types': ['TAPCELL_X1'],
            'other_instance_parameters_allowed': False,
            'all_cell_parameters_allowed': False,
            'external_pin_rule': 'Only module input/output/inout pins. Liberty direction=internal is not a physical connection.',
            'functional_initialization': 'Implicit unknown UDP state until actual pin reset, clock or write; no injected state.',
            'power_initialization': 'Separate private UDP-initial-value clones only; actual later table events may recreate X and are never overwritten.',
            'whole_task_qualified': False}


def _canonical(source, supported):
    if (PREFIX.encode() in source
            or re.search(rb'\b(?:INIT_Q|initial|always|force|deposit|defparam|primitive|parameter)\b', source)):
        raise ValueError('accepted original no-INIT structural F view required')
    lines = source.decode('ascii').splitlines(keepends=True)
    definitions, current = {}, None
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped or stripped.startswith('//'):
            continue
        head = MODULE.fullmatch(line.rstrip('\r\n'))
        if head:
            name = _name(head.group(1))
            if current is not None or name in definitions or name in supported:
                raise ValueError('unsupported canonical module')
            definitions[name] = {'start': i, 'header_span': head.span(1),
                                 'end': None, 'instances': [], 'names': set()}
            current = name
            continue
        if stripped == 'endmodule':
            if current is None:
                raise ValueError('unexpected endmodule')
            definitions[current]['end'] = i
            current = None
            continue
        if current is None:
            raise ValueError('unsupported source outside canonical module')
        if re.match(r'^(?:input|output|inout|wire|assign)\b', stripped):
            if not stripped.endswith(';'):
                raise ValueError('one-line canonical declaration required')
            continue
        inst = INSTANCE.fullmatch(line.rstrip('\r\n'))
        if not inst or stripped.count(';') != 1:
            raise ValueError('one-line canonical instance required')
        typ, name = _name(inst.group(1)), _name(inst.group(2))
        if name in definitions[current]['names']:
            raise ValueError('duplicate canonical instance')
        definitions[current]['names'].add(name)
        definitions[current]['instances'].append(
            {'line': i, 'span': inst.span(1), 'type': typ, 'name': name})
    if current is not None or 'dut' not in definitions:
        raise ValueError('complete canonical dut required')
    return lines, definitions


def derive(functional_v, official_v, *, fill='0', seed=0, catalog_path=None):
    if fill not in ('0', '1', 'random') or type(seed) is not int:
        raise ValueError('invalid P-only initial-state mode')
    source, model = Path(functional_v).read_bytes(), Path(official_v).read_bytes()
    modules, primitives, cells, states = source_inventory(model)
    expected_catalog = make_catalog(model)
    catalog_path = Path(catalog_path) if catalog_path else Path(__file__).with_name('private-catalog.json')
    catalog_bytes = catalog_path.read_bytes()
    if json.loads(catalog_bytes) != expected_catalog:
        raise ValueError('exact official private catalog required')
    lines, definitions = _canonical(source, set(modules))
    plan, specializations, used_variants = [], {}, set()

    def render(module, path, stack, top=False):
        if module in stack:
            raise ValueError('recursive canonical hierarchy')
        definition = definitions[module]
        start, end = definition['start'], definition['end']
        body = list(lines[start:end + 1])
        for inst in definition['instances']:
            typ, name = inst['type'], inst['name']
            leaf = path + [name]
            if typ in definitions:
                replacement = render(typ, leaf, stack + [module])
            elif typ in states:
                bit = _fill(fill, seed, leaf)
                replacement = PREFIX + bit + '_' + typ
                plan.append({'leaf_path': leaf, 'type': typ, 'logical_Q': bit,
                             'primitive': states[typ]['primitive'],
                             'power_cell_type': replacement})
                used_variants.add((typ, bit))
            elif typ in cells:
                replacement = typ
            else:
                raise ValueError('unknown canonical leaf: ' + typ)
            if replacement != typ:
                a, b = inst['span']
                i = inst['line'] - start
                body[i] = body[i][:a] + replacement + body[i][b:]
        if top:
            return body
        if body == lines[start:end + 1]:
            return module
        signature = digest(''.join(body).encode('ascii'))
        clone_name = PREFIX + 'h_' + signature
        a, b = definition['header_span']
        body[0] = body[0][:a] + clone_name + body[0][b:]
        rendered = ''.join(body)
        if clone_name in specializations and specializations[clone_name] != rendered:
            raise ValueError('P hierarchy specialization collision')
        specializations[clone_name] = rendered
        return clone_name

    top = render('dut', [], [], top=True)
    definition = definitions['dut']
    view = ''.join(lines[:definition['start']] + top + lines[definition['end'] + 1:])
    view += ''.join(specializations[name] for name in sorted(specializations))
    clone_parts, clone_audits = [], []
    for typ, bit in sorted(used_variants):
        cell_name = PREFIX + bit + '_' + typ
        original_primitive_name = states[typ]['primitive']
        primitive_name = PREFIX + bit + '_' + original_primitive_name
        original_primitive = primitives[original_primitive_name]
        original_module = modules[typ]
        primitive = original_primitive.replace('\\' + original_primitive_name + ' ', '\\' + primitive_name + ' ')
        initial = "  initial IQ = 1'b" + bit + ';\n'
        primitive = primitive.replace('  reg IQ;\n', '  reg IQ;\n' + initial, 1)
        cell = re.sub(r'(?<=module )' + re.escape(typ) + r'(?=\s*\()', cell_name, original_module, count=1)
        cell = cell.replace('\\' + original_primitive_name + ' ', '\\' + primitive_name + ' ')
        # Independent inverse checks pin the only permitted behavioral edit.
        restored_primitive = primitive.replace(initial, '', 1).replace('\\' + primitive_name + ' ', '\\' + original_primitive_name + ' ')
        restored_cell = cell.replace('module ' + cell_name + ' ', 'module ' + typ + ' ', 1)
        restored_cell = restored_cell.replace('\\' + primitive_name + ' ', '\\' + original_primitive_name + ' ')
        if restored_primitive != original_primitive or restored_cell != original_module:
            raise ValueError('P clone inverse differs from original vendor model')
        clone_parts.extend([primitive, cell])
        clone_audits.append({'type': typ, 'initial_Q': bit,
                             'original_module_sha256': digest(original_module.encode('ascii')),
                             'original_primitive_sha256': digest(original_primitive.encode('ascii')),
                             'clone_module_sha256': digest(cell.encode('ascii')),
                             'clone_primitive_sha256': digest(primitive.encode('ascii')),
                             'inverse_exact': True})
    view_bytes, power_cells = view.encode('ascii'), ''.join(clone_parts).encode('ascii')
    receipt = {'format': FORMAT, 'rule': RULE, 'fill': fill,
               'seed': seed if fill == 'random' else None, 'scoring_rule_view': fill == '0',
               'functional_view_sha256': digest(source), 'power_view_sha256': digest(view_bytes),
               'official_model_sha256': digest(model), 'power_cells_sha256': digest(power_cells),
               'private_catalog_sha256': digest(catalog_bytes),
               'helper_sha256': digest(Path(__file__).read_bytes()),
               'functional_profile': expected_catalog['functional_profile'],
               'determinized_state_instances': len(plan), 'udp_initial_values': len(plan),
               'determinized_via_INIT_Q': 0, 'notifier_assignments': 0,
               'state_plan': plan, 'clones': clone_audits,
               'hierarchy_specializations': sorted(specializations),
               'random_key': 'seed + expanded full leaf path + logical state bit',
               'external_storage_determinized_bits': 0,
               'scope': 'private P compile only; original vendor file unchanged; not F/probe/gold/VCD editing'}
    return view_bytes, power_cells, receipt


def write(functional_v, official_v, view_path, power_cells_path, receipt_path, *, fill='0', seed=0, catalog_path=None):
    view, power_cells, receipt = derive(functional_v, official_v, fill=fill, seed=seed, catalog_path=catalog_path)
    Path(view_path).write_bytes(view)
    Path(power_cells_path).write_bytes(power_cells)
    Path(receipt_path).write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    return receipt


def verify(functional_v, official_v, view_path, power_cells_path, receipt_path, *, fill='0', seed=0, catalog_path=None):
    view, power_cells, receipt = derive(functional_v, official_v, fill=fill, seed=seed, catalog_path=catalog_path)
    if (Path(view_path).read_bytes() != view or Path(power_cells_path).read_bytes() != power_cells
            or json.loads(Path(receipt_path).read_text()) != receipt):
        raise ValueError('official P view, clone source or receipt changed')
    return receipt
