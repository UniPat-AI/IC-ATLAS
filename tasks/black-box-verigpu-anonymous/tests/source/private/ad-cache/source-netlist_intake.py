"""Trusted fixed-library structural intake; never synthesize/remap submissions."""
import argparse
import collections
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
INIT_CELLS = ('DFF_X1', 'DFFR_X1', 'DFFS_X1', 'DLH_X1', 'DLH_X2', 'DLL_X1', 'DLL_X2')
READ_ONLY_PASSES = ('read_verilog', 'hierarchy', 'check', 'write_json', 'setattr', 'flatten')


class CandidateRejected(ValueError):
    pass


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


syntax = load(HERE / 'structural_verilog.py', 'fixedlib_structural_syntax')


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''): h.update(block)
    return h.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def dump(path, value):
    path = Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')
    temporary.replace(path)


def artifact(path):
    return {'path': str(Path(path).resolve()), 'sha256': sha(path)}


def identifier(name):
    if re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', name): return name
    if not name or any(c.isspace() for c in name): raise CandidateRejected('identifier contains whitespace')
    return '\\' + name + ' '


def trusted(config):
    refs = [config[name] for name in ('yosys', 'liberty', 'functional_model', 'model_contract', 'timing_core')]
    refs.extend(config.get('pinned_files', []))
    for ref in refs:
        if sha(ref['path']) != ref['sha256']: raise RuntimeError('trusted artifact pin mismatch: ' + ref['path'])
    core = load(config['timing_core']['path'], 'fixedlib_pinned_timing_core')
    return core


def roundtrip_check(original, actual, initial, functional):
    top, expected = next(iter(original['modules'].items()))
    module = actual['modules'][top]; back = {}; prefix=wire_prefix(expected)
    for name, net in module.get('netnames', {}).items():
        if name.startswith(prefix) and name[len(prefix):].isdigit():
            if len(net['bits']) != 1: raise RuntimeError('emitted scalar alias widened')
            bit = net['bits'][0]
            if isinstance(bit, int):
                old = int(name[len(prefix):])
                if bit in back and back[bit] != old: raise RuntimeError('emitted aliases merged distinct source bits')
                back[bit] = old
    if set(module['ports']) != set(expected['ports']): raise RuntimeError('roundtrip port set changed')
    for name, port in module['ports'].items():
        before = expected['ports'][name]
        if port['direction'] != before['direction'] or len(port['bits']) != len(before['bits']) or any(int(port.get(k,0)) != int(before.get(k,0)) for k in ('offset','upto')):
            raise RuntimeError('roundtrip port shape changed')
        for new, old in zip(port['bits'], before['bits']):
            if isinstance(new, int):
                if new in back and back[new] != old: raise RuntimeError('roundtrip port aliases changed')
                back[new] = old
    def old_bit(bit): return back[bit] if isinstance(bit, int) else bit
    for name, port in module['ports'].items():
        if [old_bit(b) for b in port['bits']] != expected['ports'][name]['bits']:
            raise RuntimeError('roundtrip top connection changed')
    if set(module.get('cells', {})) != set(expected['cells']): raise RuntimeError('roundtrip cell identity/count changed')
    for name, cell in module.get('cells', {}).items():
        before = expected['cells'][name]
        if cell['type'] != before['type']: raise RuntimeError('roundtrip cell type changed')
        connections = {p: [old_bit(b) for b in bits] for p, bits in cell['connections'].items() if bits}
        if any(not bits and cell.get('port_directions',{}).get(pin)!='output' for pin,bits in cell['connections'].items()):raise RuntimeError('roundtrip empty input pin')
        if connections != before['connections']: raise RuntimeError('roundtrip cell/pin/clock connection changed')
        params = cell.get('parameters', {})
        if functional and name in initial and initial[name]['parameter_supported']:
            if set(params) != {'INIT_Q'} or effective_init(params['INIT_Q']) != initial[name]['INIT_Q']:
                raise RuntimeError('roundtrip effective INIT_Q changed')
        elif params: raise RuntimeError('unexpected physical/library parameter after rendering')
    return {'all_cells_types_pins_clocks_ports_constants_equal': True,
            'effective_INIT_Q_equal': functional, 'synthesis_or_remapping_executed': False,
            'cell_count': len(expected['cells'])}


def external_metadata(metadata):
    """Preserve Liberty semantics; expose only actual module ports to intake."""
    result = {}
    for name, cell in metadata.items():
        pins = {}
        for pin, desc in cell['pins'].items():
            direction = desc.get('direction')
            if direction == 'internal':
                continue
            if direction not in ('input', 'output', 'inout'):
                raise RuntimeError('unsupported trusted Liberty pin direction')
            pins[pin] = dict(desc)
        result[name] = {**cell, 'pins': pins}
    return result


def validate_official_catalog(metadata, contract):
    if contract.get('format') != 'chip-official-nangate-private-catalog-v1':
        raise RuntimeError('official unmodified library inventory required')
    supported = set(contract['supported_cell_types'])
    if not supported <= set(metadata):
        raise RuntimeError('model declares unknown library cells')
    for typ in supported:
        ports = {pin: {'direction': desc['direction'], 'width': 1}
                 for pin, desc in metadata[typ]['pins'].items()}
        if ports != contract['cells'][typ]['pins']:
            raise RuntimeError('official model and Liberty external pin inventory differ: ' + typ)


def blackbox_stubs(metadata, init_cells):
    lines = []
    for name, cell in sorted(metadata.items()):
        ports = {pin: desc for pin, desc in cell['pins'].items()
                 if desc.get('direction') != 'internal'}
        parameter = " #(parameter INIT_Q = 1'bx)" if name in init_cells else ''
        lines.append('(* blackbox *) module ' + identifier(name) + parameter + '(' + ','.join(identifier(p) for p in ports) + ');')
        for pin, values in ports.items():
            direction = values.get('direction')
            if direction not in ('input', 'output', 'inout'): raise RuntimeError('unsupported trusted Liberty pin direction')
            lines.append(direction + ' ' + identifier(pin) + ';')
        lines.append('endmodule')
    return '\n'.join(lines) + '\n'

def hierarchy_leaves(document, top, metadata):
    modules, visiting, cached = document['modules'], set(), {}
    def count(name):
        if name in cached: return cached[name].copy()
        if name in visiting: raise CandidateRejected('recursive module hierarchy')
        visiting.add(name); total = collections.Counter()
        module = modules[name]
        for key in ('blackbox','whitebox'):
            if module.get('attributes', {}).get(key) not in (None,0,'0','00000000000000000000000000000000'):
                raise CandidateRejected('black/whitebox user module ' + name)
        for cell in module.get('cells', {}).values():
            typ = cell['type']
            if typ == '$scopeinfo': continue
            if typ in metadata:
                total[typ] += 1
            elif typ in modules:
                total.update(count(typ))
            else: raise CandidateRejected('unknown/nonstructural leaf ' + typ)
        visiting.remove(name); cached[name] = total.copy(); return total
    return count(top)


def effective_init(value):
    if not isinstance(value, str) or not value or set(value.lower()) - set('01x'):
        raise CandidateRejected('INIT_Q must resolve to 0, 1 or x')
    value = value.lower()
    if set(value) <= {'0'}: return '0'
    if value[-1] == '1' and set(value[:-1]) <= {'0'}: return '1'
    if set(value) <= {'x'}: return 'x'
    raise CandidateRejected('INIT_Q is not a single logical bit')


def normalize_flat(document, config, metadata, core):
    top = config.get('top', 'dut'); module = document['modules'][top]
    if module.get('memories') or module.get('processes'):
        raise CandidateRejected('memory/process in submitted structural graph')
    expected = config['ports']; actual = module['ports']
    if set(actual) != set(expected): raise CandidateRejected('top port names differ from fixed interface')
    for name, port in actual.items():
        if port['direction'] != expected[name]['direction'] or len(port['bits']) != expected[name]['width']:
            raise CandidateRejected('top port direction/width mismatch: ' + name)
        for field in ('offset', 'upto'):
            if field in expected[name] and int(port.get(field, 0)) != int(expected[name][field]):
                raise CandidateRejected('top port indexing mismatch: ' + name)
    normalized = {'attributes': {}, 'ports': actual, 'cells': {}, 'netnames': {}}
    cell_prefix = 'c_'
    while any((cell_prefix+str(i)) in actual for i in range(len(module.get('cells',{})))): cell_prefix += '_' 
    for name, net in module.get('netnames', {}).items():
        attrs = net.get('attributes', {})
        if 'init' in attrs: raise CandidateRejected('submitted initial-state attributes are not accepted')
        normalized['netnames'][name] = {key: value for key, value in net.items() if key != 'attributes'}
        normalized['netnames'][name]['attributes'] = {}
    initial, origin = {}, {}
    for index, (old_name, cell) in enumerate(sorted(module.get('cells', {}).items())):
        typ = cell['type']
        if typ == '$scopeinfo': continue
        if typ not in metadata: raise CandidateRejected('unmapped/unknown leaf: ' + typ)
        meta = metadata[typ]; parameters = dict(cell.get('parameters', {}))
        allowed = {'INIT_Q'} if typ in config.get('init_cells', INIT_CELLS) else set()
        if set(parameters) - allowed: raise CandidateRejected('unsupported library instance parameter: ' + typ)
        pins = {pin:bits for pin,bits in cell['connections'].items() if bits or meta['pins'].get(pin,{}).get('direction') not in ('output',)}
        if set(pins) - set(meta['pins']): raise CandidateRejected('unknown fixed-library pin: ' + typ)
        for pin, desc in meta['pins'].items():
            if desc['direction'] in ('input', 'inout') and pin not in pins:
                raise CandidateRejected('missing mandatory input pin: ' + typ + '/' + pin)
        for pin, bits in pins.items():
            if len(bits) != 1 or cell.get('port_directions', {}).get(pin) != meta['pins'][pin]['direction']:
                raise CandidateRejected('fixed-library pin direction/width mismatch: ' + typ + '/' + pin)
        name = cell_prefix + str(index)
        normalized['cells'][name] = {'hide_name': 0, 'type': typ, 'parameters': {}, 'attributes': {},
                                     'port_directions': {pin:cell['port_directions'][pin] for pin in pins}, 'connections': pins}
        origin[name] = old_name
        if 'ff' in meta or 'latch' in meta or typ in config.get('state_cell_types', ()):
            value = effective_init(parameters.get('INIT_Q', 'x'))
            initial[name] = {'type': typ, 'INIT_Q': value, 'parameter_supported': typ in config.get('init_cells', INIT_CELLS), 'declaration': 'explicit' if 'INIT_Q' in parameters else 'default_x'}
            # The exact submitted simulation-init bit becomes an ordinary
            # mapped Q/QN init alias, not an oracle-only default/sidecar.
            if value in '01':
                state = meta.get('ff', meta.get('latch')); variable = state['variables'][0]
                for pin, bits in pins.items():
                    if meta['pins'][pin]['direction'] != 'output': continue
                    function = meta['pins'][pin].get('function')
                    if not function: continue
                    try:
                        low = core.bool_function(function, lambda x: False if x == variable else True if x == state['variables'][1] else (_ for _ in ()).throw(ValueError()))
                        high = core.bool_function(function, lambda x: True if x == variable else False if x == state['variables'][1] else (_ for _ in ()).throw(ValueError()))
                    except (ValueError, IndexError): continue
                    if low == high: continue
                    out = value if high else str(1-int(value))
                    alias = '__submitted_init_' + name + '_' + pin
                    while alias in normalized['netnames']: alias += '_'
                    normalized['netnames'][alias] = {'hide_name': 0, 'bits': bits, 'attributes': {'init': out}}
    return {'creator': 'trusted fixed-library structural intake; no synthesis/remapping', 'modules': {top: normalized}}, initial, origin


def audit_drivers(document, metadata, state_cell_types=()):
    """Liberty-aware driver and combinational-cycle check, including tri-state."""
    module = next(iter(document['modules'].values()))
    drivers = collections.defaultdict(list); required = set(); comb = set()
    for name, port in module['ports'].items():
        for bit in port['bits']:
            if isinstance(bit, int):
                if port['direction'] == 'input': drivers[bit].append(('input', name, None))
                elif port['direction'] == 'inout': drivers[bit].append(('external_resolved', name, None))
                else: required.add(bit)
    for name, cell in module['cells'].items():
        meta = metadata[cell['type']]
        if ('ff' not in meta and 'latch' not in meta
                and cell['type'] not in state_cell_types): comb.add(name)
        for pin, bits in cell['connections'].items():
            direction = meta['pins'][pin]['direction']
            for bit in bits:
                if direction in ('input', 'inout') and isinstance(bit, int): required.add(bit)
                if direction in ('output', 'inout'):
                    if not isinstance(bit, int): raise CandidateRejected('cell output drives a literal constant')
                    kind = 'tristate' if meta['pins'][pin].get('three_state') else 'pushpull'
                    drivers[bit].append((kind, name, pin))
    for bit in required:
        if not drivers.get(bit): raise CandidateRejected('undriven consumed net bit ' + str(bit))
    resolved = []
    for bit, rows in drivers.items():
        outputs = [row for row in rows if row[0] not in ('input', 'external_resolved')]
        if sum(row[0]=='input' for row in rows)>1: raise CandidateRejected('multiple input-only top ports drive one aliased net')
        if outputs and any(row[0] == 'input' for row in rows): raise CandidateRejected('fixed-cell output drives an input-only top port')
        if len(outputs) > 1:
            if not all(row[0] == 'tristate' for row in outputs): raise CandidateRejected('multiple push-pull/mixed drivers on bit ' + str(bit))
            resolved.append({'bit': bit, 'drivers': [{'cell': row[1], 'pin': row[2]} for row in outputs], 'meaning': 'native resolved net; no claim that enable controls are mutually exclusive'})
    edges = {name: set() for name in comb}; indegree = dict.fromkeys(comb, 0)
    for name in comb:
        cell = module['cells'][name]; meta = metadata[cell['type']]
        for pin, bits in cell['connections'].items():
            if meta['pins'][pin]['direction'] != 'input': continue
            for bit in bits:
                for kind, producer, output in drivers.get(bit, []):
                    if producer in comb and name not in edges[producer]:
                        edges[producer].add(name); indegree[name] += 1
    queue = collections.deque(name for name, count in indegree.items() if count == 0); count = 0
    while queue:
        name = queue.popleft(); count += 1
        for consumer in edges[name]:
            indegree[consumer] -= 1
            if indegree[consumer] == 0: queue.append(consumer)
    if count != len(comb): raise CandidateRejected('combinational dependency cycle in explicit fixed-cell graph')
    return {'all_consumed_nonconstant_bits_driven': True, 'multiple_pushpull_drivers_rejected': True,
            'resolved_tristate_nets': resolved, 'combinational_graph_acyclic': True,
            'combinational_cell_count': len(comb)}

def wire_prefix(module):
    used={b for p in module['ports'].values() for b in p['bits'] if isinstance(b,int)}
    used.update(b for c in module['cells'].values() for bits in c['connections'].values() for b in bits if isinstance(b,int))
    reserved=set(module['ports'])|set(module['cells']);prefix='n_'
    while any(prefix+str(bit) in reserved for bit in used):prefix+='_' 
    return prefix


def render(document, initial, functional):
    top, module = next(iter(document['modules'].items())); ports = module['ports']; prefix=wire_prefix(module)
    used = {b for p in ports.values() for b in p['bits'] if isinstance(b, int)}
    used.update(b for c in module['cells'].values() for bits in c['connections'].values() for b in bits if isinstance(b, int))
    inouts = {}
    def portbit(name, port, index):
        if len(port['bits']) == 1: return identifier(name)
        actual = port.get('offset', 0) + (len(port['bits'])-1-index if port.get('upto') else index)
        return identifier(name) + '[' + str(actual) + ']'
    for name, port in ports.items():
        if port['direction'] == 'inout':
            for index, bit in enumerate(port['bits']):
                if not isinstance(bit, int) or bit in inouts: raise CandidateRejected('aliased/constant inout needs explicit supported transport')
                inouts[bit] = portbit(name, port, index)
    def bit(value):
        if isinstance(value, int): return inouts.get(value, prefix + str(value))
        if value in ('0', '1', 'x', 'z'): return "1'b" + value
        raise CandidateRejected('unknown graph bit')
    lines = ['module ' + identifier(top) + '(' + ','.join(identifier(p) for p in ports) + ');']
    for name, port in ports.items():
        width, offset = len(port['bits']), port.get('offset', 0)
        interval = '' if width == 1 and not offset and not port.get('upto') else '[' + str(offset if port.get('upto') else offset+width-1) + ':' + str(offset+width-1 if port.get('upto') else offset) + '] '
        lines.append(port['direction'] + ' ' + interval + identifier(name) + ';')
    lines.extend('wire ' + prefix + str(value) + ';' for value in sorted(used) if value not in inouts)
    for name, port in ports.items():
        for index, value in enumerate(port['bits']):
            if port['direction'] == 'input': lines.append('assign ' + bit(value) + ' = ' + portbit(name, port, index) + ';')
            elif port['direction'] == 'output': lines.append('assign ' + portbit(name, port, index) + ' = ' + bit(value) + ';')
    def bundle(bits):
        if not bits:return ''
        if len(bits)==1:return bit(bits[0])
        return '{'+','.join(bit(b) for b in reversed(bits))+'}'
    for name, cell in module['cells'].items():
        param = " #(.INIT_Q(1'b" + initial[name]['INIT_Q'] + '))' if functional and name in initial and initial[name]['parameter_supported'] else ''
        lines.append(identifier(cell['type']) + param + ' ' + identifier(name) + '(' + ','.join('.' + identifier(pin) + '(' + bundle(bits) + ')' for pin, bits in sorted(cell['connections'].items())) + ');')
    lines.append('endmodule')
    return '\n'.join(lines) + '\n'


def prepare_reader_sources(sources, work):
    """Bind identical positive-grammar tokens, never tool-control comments.

    Original snapshot bytes/members stay untouched. A native reader sees only
    the already-validated explicit structural token stream, with unambiguous
    whitespace between tokens (including escaped names). No logic is lowered,
    optimized, or removed. In particular, a synthesis translate_off comment
    cannot hide submitted standard cells from the native structural graph.
    """
    directory=work/'reader';directory.mkdir();records=[]
    for index,(path,data) in enumerate(sources):
        tokens=syntax.lex(data.decode('utf-8'),str(path))
        text=' '.join(tokens)+'\n'
        if syntax.lex(text,'reader-token-projection')!=tokens:
            raise RuntimeError('structural reader token projection changed a token')
        dest=directory/(str(index)+'.v');dest.write_bytes(text.encode('utf-8'))
        records.append({'index':index,'source_sha256':hashlib.sha256(data).hexdigest(),
                        'reader_source':artifact(dest),'token_count':len(tokens),
                        'positive_grammar_token_sequence_equal':True})
    dump(work/'reader-projection.json',{'format':'chip-positive-structural-token-reader-v1','records':records,
         'policy':'Comments and whitespace cannot modify the submitted explicit structure. Exact positive-grammar token stream is read by the native tool; no synthesis/optimization/remapping.'})
    return records


def candidate_elaboration_rejection(exc, core, work, config, modules):
    """Only a healthy tool exit1 proving a forged submitted child port."""
    if not isinstance(exc, core.MeasurementError):
        return None
    log = Path(work) / 'yosys.log'
    if config['limits'].get('runtime_mode', 'bounded') != 'bounded':
        try:
            runtime = json.loads(Path(str(log) + '.runtime.json').read_text())
        except (OSError, ValueError):
            return None
        expected_argv = [config['yosys']['path'], '-Q', '-T', '-s', 'intake.ys']
        if not (runtime.get('format') == 'headroom-runtime-v5'
                and type(runtime.get('exit_code')) is int and runtime['exit_code'] == 1
                and runtime.get('status') == 'failed'
                and runtime.get('error_type') == 'RuntimeUnavailable'
                and runtime.get('error') == str(exc)
                and runtime.get('argv') == expected_argv
                and runtime.get('terminated_by_guard') is False
                and runtime.get('owned_process_group_reaped') is True
                and runtime.get('owned_remaining') == []
                and runtime.get('cleanup_errors') == []):
            return None
    elif str(exc) != 'tool failed (1), see ' + log.name:
        return None
    diagnostic = log.read_text(errors='replace')
    errors = re.findall(r'(?m)^(?:[^\n]+?:\d+: )?ERROR: (.+)$', diagnostic)
    if len(errors) != 1:
        return None
    match = re.fullmatch(
        r"Module `([^'\n]+)' referenced in module `([^'\n]+)' in cell `([^'\n]+)' does not have a port named '([^'\n]+)'\.",
        errors[0])
    if match is None:
        return None
    child, parent, instance, pin = match.groups()
    if child not in modules or parent not in modules or pin in modules[child]['ports']:
        return None
    submitted = [row for row in modules[parent]['instances']
                 if row['name'] == instance and row['type'] == child and pin in row['named_ports']]
    return errors[0] if len(submitted) == 1 else None


def intake(config_path, files, work, result_path, source_root=None):
    config_path, work, result_path = Path(config_path), Path(work), Path(result_path)
    selected=json.loads(config_path.read_text())
    if selected.get('hierarchy_policy')=='preserve_dag':
        return load(HERE/'dag_intake.py','fixedlib_dag_intake').intake(config_path,files,work,result_path,source_root)
    result = {'format': 'chip-fixedlib-netlist-intake-v1', 'status': 'infrastructure_error', 'mapping_executed': False}
    try:
        config = json.loads(config_path.read_text()); core = trusted(config)
        metadata = external_metadata(core.liberty_metadata(Path(config['liberty']['path']).read_text()))
        if work.exists(): raise RuntimeError('new intake work directory required')
        files = [Path(p).resolve() for p in files]
        root = Path(source_root).resolve() if source_root else Path(os.path.commonpath([str(p.parent) for p in files]))
        sources = [(p, p.read_bytes()) for p in files]
        for p, data in sources:
            if not p.is_relative_to(root): raise RuntimeError('source lies outside declared snapshot root')
        model_contract = json.loads(Path(config['model_contract']['path']).read_text())
        if model_contract['simulation_model_sha256'] != config['functional_model']['sha256'] or model_contract['liberty_sha256'] != config['liberty']['sha256']:
            raise RuntimeError('fixed model/Liberty contract mismatch')
        supported = set(model_contract['supported_cell_types'])
        if not supported <= set(metadata): raise RuntimeError('model declares unknown library cells')
        validate_official_catalog(metadata, model_contract)
        config['init_cells'] = model_contract['INIT_Q_supported_cell_types']
        config['state_cell_types'] = list(model_contract['state_cells'])
        try: modules = syntax.validate_sources([(p, data.decode('utf-8')) for p, data in sources], metadata, config.get('top', 'dut'))
        except (syntax.NetlistSyntaxError, UnicodeError) as exc: raise CandidateRejected(str(exc))
        # Reject hierarchy cycles before entering the trusted elaborator.
        seen = set()
        def visit(name, stack):
            if name in stack: raise CandidateRejected('recursive submitted hierarchy')
            if name in seen: return
            for cell in modules[name]['instances']:
                if cell['type'] in modules: visit(cell['type'], stack | {name})
                else:
                    if cell['type'] not in supported: raise CandidateRejected('fixed library cell lacks a supported native model: ' + cell['type'])
                    if cell['parameters']:
                        if cell['type'] not in config.get('init_cells', INIT_CELLS) or any(p != 'INIT_Q' for p, v in cell['parameters']) or len(cell['parameters']) != 1:
                            raise CandidateRejected('fixed library instance accepts only named INIT_Q on supported state cells')
            seen.add(name)
        try:
            for name in modules: visit(name, set())
        except RecursionError as exc: raise CandidateRejected('module hierarchy nesting exceeds parser limit') from exc
        work.mkdir(parents=True, mode=0o700)
        source_dir = work/'submitted'; source_dir.mkdir()
        source_records = []
        for index, (path, data) in enumerate(sources):
            dest = source_dir/(str(index)+'.v'); dest.write_bytes(data)
            source_records.append({'member': path.relative_to(root).as_posix(), 'transport_member': str(index)+'.v', 'sha256': sha(dest)})
        bundle = hashlib.sha256(canonical(source_records)).hexdigest()
        census=load(HERE/'source_census.py','fixedlib_source_census')
        census_info=census.prepare(sources,modules,work,__import__('types').SimpleNamespace(**globals()),config.get('top','dut'))
        reader_records=census_info['reader_records']
        stubs = work/'fixed-library-stubs.v'; stubs.write_text(blackbox_stubs({name: metadata[name] for name in supported}, config.get('init_cells', INIT_CELLS)))
        script = ['read_verilog -sv -lib '+json.dumps(str(stubs.resolve()))]
        script.extend('read_verilog -sv -noautowire '+json.dumps(str((work/'reader'/(str(i)+'.v')).resolve())) for i in range(len(sources)))
        script += ['hierarchy -check -top '+identifier(config.get('top', 'dut')), 'check', 'write_json hierarchy.json',
                   'setattr -mod -unset keep_hierarchy', 'setattr -unset keep_hierarchy', 'flatten -noscopeinfo',
                   'check', 'write_json flattened.json']
        ys=work/'intake.ys'; ys.write_text('\n'.join(script)+'\n')
        try: core.launch([config['yosys']['path'], '-Q', '-T', '-s', 'intake.ys'], work, work/'yosys.log', config['limits'])
        except Exception as exc:
            rejected = candidate_elaboration_rejection(exc, core, work, config, modules)
            if rejected is not None:
                raise CandidateRejected(rejected) from exc
            raise
        hierarchy=json.loads((work/'hierarchy.json').read_text()); flat=json.loads((work/'flattened.json').read_text())
        scalar_queries=census.query(config,work,core,census_info,__import__('types').SimpleNamespace(**globals()))
        source_proof,expected=census.verify(hierarchy,scalar_queries,modules,census_info,metadata,config,work,__import__('types').SimpleNamespace(**globals()))
        dump(work/'source-census-proof.json',source_proof)
        if expected!=hierarchy_leaves(hierarchy,config.get('top','dut'),metadata):raise RuntimeError('native hierarchy differs from independent source leaf census')
        actual=collections.Counter(c['type'] for c in flat['modules'][config.get('top','dut')]['cells'].values() if c['type']!='$scopeinfo')
        if actual != expected: raise RuntimeError('structural flatten changed hierarchical leaf multiplicity')
        graph, initial, origin = normalize_flat(flat,config,metadata,core)
        driver_proof = audit_drivers(graph, metadata, config.get('state_cell_types', ()))
        dump(work/'hardware.json',graph); dump(work/'initial-state.json',initial); dump(work/'cell-origin.json',origin)
        (work/'functional.v').write_text(render(graph,initial,True)); (work/'physical.v').write_text(render(graph,initial,False))
        roundtrip = {}
        executed = [[config['yosys']['path'],'-Q','-T','-s','intake.ys'],[config['yosys']['path'],'-Q','-T','-s','source-constant-queries.ys']]
        for mode in ('functional', 'physical'):
            round_script = work/(mode+'-roundtrip.ys')
            round_script.write_text('read_verilog -sv -lib '+json.dumps(str(stubs.resolve()))+'\nread_verilog -sv -noautowire '+json.dumps(str((work/(mode+'.v')).resolve()))+'\nhierarchy -check -top '+identifier(config.get('top','dut'))+'\ncheck\nwrite_json '+mode+'-roundtrip.json\n')
            argv=[config['yosys']['path'],'-Q','-T','-s',round_script.name]
            core.launch(argv,work,work/(mode+'-roundtrip.log'),config['limits']); executed.append(argv)
            roundtrip[mode]=roundtrip_check(graph,json.loads((work/(mode+'-roundtrip.json')).read_text()),initial,mode=='functional')
        dump(work/'projection-proof.json',roundtrip)
        dump(work/'driver-proof.json',driver_proof)
        result.update(status='accepted', submitted_netlist_sha256=bundle, source_files=source_records,
                      hardware_graph_sha256=sha(work/'hardware.json'), functional_netlist_sha256=sha(work/'functional.v'),
                      physical_netlist_sha256=sha(work/'physical.v'), initial_state_sha256=sha(work/'initial-state.json'),
                      library_sha256=config['liberty']['sha256'], functional_model_sha256=config['functional_model']['sha256'],
                      fixed_cell_model_sha256=config['functional_model']['sha256'],functional_model_source_sha256=config['functional_model']['sha256'],
                      functional_model_sha256_meaning='Legacy intake alias for source cells.v, not a compiled model; ROOT functional_binding supplies actual compiled model hash.',
                      config_sha256=sha(config_path), intake_engine_sha256=sha(__file__), grammar_sha256=sha(HERE/'structural_verilog.py'),
                      ports=graph['modules'][config.get('top','dut')]['ports'], cell_counts=dict(sorted(actual.items())),
                      cell_count=sum(actual.values()), hierarchy_multiplicity_checked=True,
                      structural_passes=list(READ_ONLY_PASSES), executed_argv=executed,
                      functional_physical_connection_projection=roundtrip,
                      model_contract_sha256=config['model_contract']['sha256'],
                      driver_check=driver_proof,
                      artifacts={name:artifact(work/name) for name in ('intake.ys','yosys.log','fixed-library-stubs.v','hierarchy.json','flattened.json','hardware.json','initial-state.json','cell-origin.json','functional.v','physical.v','functional-roundtrip.ys','functional-roundtrip.log','functional-roundtrip.json','physical-roundtrip.ys','physical-roundtrip.log','physical-roundtrip.json','projection-proof.json','driver-proof.json')})
        result['source_census_engine_sha256']=sha(HERE/'source_census.py')
        result['source_instance_census']=source_proof
        for item in ('source-constant-queries.v','source-constant-queries.ys','source-constant-queries.json','source-constant-queries.log','source-census-input.json','source-census-proof.json'):result['artifacts'][item]=artifact(work/item)
        result['reader_projection']={'format':'chip-positive-structural-token-reader-v2','records':reader_records}
        result['artifacts']['reader-projection.json']=artifact(work/'reader-projection.json')
        for i in range(len(sources)):
            result['artifacts']['reader/'+str(i)+'.v']=artifact(work/'reader'/(str(i)+'.v'))
            result['artifacts']['reader-original-tokens/'+str(i)+'.v']=artifact(work/'reader-original-tokens'/(str(i)+'.v'))
            result['artifacts']['submitted/'+str(i)+'.v']=artifact(work/'submitted'/(str(i)+'.v'))
        for index,row in enumerate(source_records):
            if sha(files[index])!=row['sha256']:raise RuntimeError('submitted snapshot changed during intake')
        result['intake_id']=hashlib.sha256(canonical(result)).hexdigest(); code=0
    except CandidateRejected as exc:
        result.update(status='candidate_rejected',error=str(exc)); code=2
    except Exception as exc:
        result.update(status='infrastructure_error',error_type=type(exc).__name__,error=str(exc)); code=3
    dump(result_path,result)
    return code


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--config',required=True);parser.add_argument('--file',action='append',required=True);parser.add_argument('--work',required=True);parser.add_argument('--result',required=True);parser.add_argument('--source-root')
    args=parser.parse_args();sys.exit(intake(args.config,args.file,args.work,args.result,args.source_root))
