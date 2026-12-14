#!/usr/bin/env python3
"""Bind an extracted candidate's own top subcircuit to explicit spec ports.

No source circuit, port promotion, internal name lookup, ties, or device edits.
The supplied deck is a fixture only and contains one __SPEC_DUT__ marker call.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from physical_checks.spice_namespace import namespace_native_spice

from alias_binding import groups
from gpio_response import TRACE_FILE
import device_stress

# Decks whose existing transient also feeds the rated device-voltage gate.
DEVICE_STRESS_DECKS = ('predrive_dynamics.spice', 'output_modes.spice')


def bind_gpio_response(fixture, declared_fixture, bindings, physical_groups, channels):
    """Export declared terminal voltages through their existing safe probes.

    Nutmeg wrdata expressions do not accept the bracketed GPIO bus names.
    Each selected probe is separated from that same physical terminal only by
    its existing ideal zero-volt series meter. No circuit or sample is changed.
    """
    pattern = r'^[ \t]*wrdata[ \t]+' + re.escape(TRACE_FILE) + r'(?:[ \t]+[^\r\n]*)?$'
    original = re.findall(pattern, declared_fixture, re.I | re.M)
    actual = re.findall(pattern, fixture, re.I | re.M)
    if not original and not actual:
        return fixture, []
    if len(original) != 1 or len(actual) != 1:
        raise ValueError('Expected one unambiguous GPIO response export')
    ports = ('OUT', 'PU_H_N[3]', 'PD_H[4]')
    declared = {port.lower(): node.lower() for port, node in bindings.items()}
    if any(port.lower() not in declared for port in ports):
        raise ValueError('GPIO response export requires its three declared physical ports')
    expected = ['wrdata', TRACE_FILE] + ['v(' + declared[port.lower()] + ')' for port in ports]
    if original[0].lower().split() != expected:
        raise ValueError('GPIO response export columns differ from time, OUT, PU_H_N[3], PD_H[4]')
    if len(physical_groups) != len(channels):
        raise ValueError('GPIO response port groups and meter channels differ')
    selected = []
    for column, port in enumerate(ports, 1):
        owners = [index for index, group in enumerate(physical_groups)
                  if port.lower() in {name.lower() for name in group['covered_ports']}]
        if len(owners) != 1:
            raise ValueError('Missing or ambiguous native GPIO response port: ' + port)
        index = owners[0]
        vector = channels[index]['voltage']
        if vector != 'v(__spec_probe_' + str(index) + ')':
            raise ValueError('GPIO response voltage is not the existing safe port probe')
        selected.append({'column': column, 'physical_port': port,
                         'physical_port_group': physical_groups[index]['covered_ports'],
                         'fixture_node': physical_groups[index]['fixture_node'],
                         'voltage': vector, 'zero_volt_meter': 'V__spec_sense_' + str(index)})
    command = 'wrdata ' + TRACE_FILE + ' ' + ' '.join(item['voltage'] for item in selected)
    fixture = re.sub(pattern, lambda _match: command, fixture, count=1, flags=re.I | re.M)
    return fixture, [{'file': TRACE_FILE, 'columns': ['time', *ports],
                      'channels': selected, 'original_command': original[0].strip(),
                      'executed_command': command,
                      'voltage_identity': 'existing ideal zero-volt physical-port meter',
                      'sampling': 'unchanged native transient grid; numdgt=17; wr_singlescale'}]


def audit_model_globals(fixture, pdk):
    """Read pinned include files only; never permit a global supply bypass."""
    todo=[]
    def dependencies(text, directory):
        found=[]
        for line in logical(text):
            if not re.match(r'^\s*\.(?:include|inc|lib|global)\b',line,re.I):continue
            tokens=shlex.split(line, comments=False)
            if not tokens:continue
            command=tokens[0].lower()
            names=tokens[1:next((i for i,t in enumerate(tokens) if t.startswith('$')),len(tokens))]
            if command=='.global' and any(t.lower()!='0' for t in names):
                raise ValueError('Nonzero global node would bypass isolated candidate port meters: '+line)
            if command in ('.include','.inc') and len(tokens)>=2 or command=='.lib' and len(tokens)>=3:
                raw=Path(os.path.expandvars(tokens[1]))
                path=(raw if raw.is_absolute() else directory/raw).resolve()
                if not path.is_relative_to(pdk.resolve()):
                    raise ValueError('Fixture model dependency is outside the pinned PDK: '+str(path))
                found.append(path)
        return found
    todo+=dependencies(fixture,pdk)
    manifest={};size=0
    while todo:
        path=todo.pop()
        if str(path) in manifest:continue
        data=path.read_bytes();size+=len(data)
        if len(manifest)>=4096 or size>256*1024**2:
            raise ValueError('Bounded model include audit exceeded its fixed read budget')
        manifest[str(path)]=hashlib.sha256(data).hexdigest()
        todo+=dependencies(data.decode(),path.parent)
    return {'scope':'Pinned model includes, all library sections, no simulator execution',
            'files_sha256':manifest,'file_count':len(manifest),'bytes_read':size,
            'nonzero_global_statements':[],'simulator_reference_node_0_allowed':True}


def logical(text):
    return re.sub(r'\n\s*\+\s*', ' ', text).splitlines()


def candidate_top(text, wanted):
    definitions, called, current = {}, set(), None
    for line in logical(text):
        row = line.split()
        if not row or row[0].startswith('*'):
            continue
        head = row[0].lower()
        if head == '.subckt':
            if current is not None or len(row) < 3 or row[1].lower() in definitions:
                raise ValueError('Malformed, nested, or duplicate candidate subcircuit')
            current = row[1].lower()
            definitions[current] = (row[1], row[2:])
        elif head == '.ends':
            if current is None or (len(row) > 1 and row[1].lower() != current):
                raise ValueError('Unmatched candidate .ends')
            current = None
        elif head.startswith('x') and current is not None:
            end = next((i for i, x in enumerate(row[1:], 1)
                        if '=' in x or x.lower() == 'params:'), len(row))
            called.add(row[end - 1].lower())
        elif head in ('.include', '.inc', '.lib', '.control', '.end', '.global'):
            raise ValueError('Candidate extraction contains an external/directive dependency')
        elif current is None:
            raise ValueError('Candidate contains statements outside its subcircuits')
    roots = set(definitions) - called
    if current is not None or len(roots) != 1:
        raise ValueError('Expected exactly one complete candidate top subcircuit')
    name, pins = definitions[roots.pop()]
    lower = [p.lower() for p in pins]
    expected = [p.lower() for p in wanted]
    if len(set(expected)) != len(expected) or len(set(lower)) != len(lower):
        raise ValueError('Duplicate specification or extracted top port')
    if set(lower) != set(expected):
        raise ValueError('Candidate external port mismatch; missing=' + str(sorted(set(expected)-set(lower)))
                         + '; extra=' + str(sorted(set(lower)-set(expected))))
    return name, pins


def prepare(tb, candidate, bindings, out, native=None):
    text = Path(candidate).read_text()
    name, pins = candidate_top(text, native['exported_ports'] if native is not None else list(bindings))
    fixture = Path(tb).read_text()
    if re.search(r'^\s*\.subckt\b', fixture, re.I | re.M):
        raise ValueError('Fixture must not embed a target circuit')
    rows = logical(fixture)
    hits = [r for r in rows if r.split() and r.split()[-1].lower() == '__spec_dut__']
    if len(hits) != 1:
        raise ValueError('Fixture must contain one explicit __SPEC_DUT__ call')
    row = hits[0].split()
    if len(row) != 2 or not row[0].lower().startswith('x'):
        raise ValueError('Marker call must contain only its instance name and marker')
    mapping = {p.lower(): n for p, n in bindings.items()}
    if any(not re.fullmatch(r'[^\s;{}\"\'()]+', n) for n in mapping.values()):
        raise ValueError('Unsafe fixture node name')
    # Explicit external zero-volt ammeters preserve each terminal's voltage.
    # Original extraction remains immutable. A typed, bijective node namespace
    # prevents implicit simulator global names from bypassing external meters.
    declared_fixture = fixture
    fixture, physical_groups = groups(bindings, pins, native, fixture)
    probes = {p.lower(): '__spec_probe_' + str(i) for i, group in enumerate(physical_groups) for p in group['exported_ports']}
    channels = [{'port': group['exported_ports'][0], 'covered_ports': group['covered_ports'],
                 'individual_alias_currents_identifiable': len(group['covered_ports']) == 1,
                 'voltage': 'v(__spec_probe_' + str(i) + ')', 'current_scale': 1,
                 'current': 'i(V__spec_sense_' + str(i) + ')'} for i, group in enumerate(physical_groups)]
    fixture, response_exports = bind_gpio_response(fixture, declared_fixture, bindings, physical_groups, channels)
    rows = logical(fixture)
    instance = row[0] + ' ' + ' '.join(probes[p.lower()] for p in pins) + ' ' + name
    sensors = ['V__spec_sense_' + str(i) + ' ' + group['fixture_node'] + ' __spec_probe_' + str(i) + ' 0'
               for i, group in enumerate(physical_groups)]
    fixture = '\n'.join(instance + '\n' + '\n'.join(sensors) if r == hits[0] else r for r in rows) + '\n'
    vectors = ' '.join(v for c in channels for v in (c['voltage'], c['current']))
    fixture = fixture.replace('.control', '.save ' + vectors + '\n.control', 1)
    codes = re.findall(r'^\s*foreach\s+code\s+(.+)$', fixture, re.I | re.M)
    audit_files = []
    observer = ['set numdgt=17', 'set wr_singlescale']
    if codes:
        if len(codes) != 1:
            raise ValueError('Ambiguous DC code scan')
        for i, code in enumerate(codes[0].split(), 1):
            if not code.isdigit():
                raise ValueError('Non-numeric fixed scan code')
            filename = 'port_audit_op' + str(i) + '.data'
            observer += ['setplot op' + str(i), 'wrdata ' + filename + ' ' + vectors]
            audit_files.append({'file': filename, 'code': int(code), 'endpoint': None})
    else:
        tran = re.findall(r'^\s*tran\s+\S+\s+(\S+)\s*$', fixture, re.I | re.M)
        if len(tran) != 1:
            raise ValueError('Expected one explicit transient or DC scan')
        token = tran[0].lower()
        match = re.fullmatch(r'([0-9.e+-]+)([num]?)', token)
        if not match:
            raise ValueError('Unsupported transient endpoint')
        endpoint = float(match[1]) * {'': 1, 'n': 1e-9, 'u': 1e-6, 'm': 1e-3}[match[2]]
        filename = 'port_audit_tran.data'
        observer += ['wrdata ' + filename + ' ' + vectors]
        audit_files.append({'file': filename, 'endpoint': endpoint})
    observer = '\n'.join(observer) + '\n'
    if re.search(r'^\s*quit\s*$', fixture, re.I | re.M):
        fixture = re.sub(r'^\s*quit\s*$', lambda _m: observer + 'quit', fixture, count=1, flags=re.I | re.M)
    else:
        fixture = fixture.replace('.endc', observer + '.endc')
    pdk = Path(os.environ.get('PDKPATH', '/root/.volare/sky130A'))
    # Only the pinned model library path is adapted; no missing includes are dropped.
    fixture = re.sub(r'(?im)^(\.lib)\s+\S*/libs\.tech/(combined|ngspice)/sky130\.lib\.spice(\s+(?:tt|ss|ff|sf|fs)\s*)$',
                     lambda m: m[1] + ' ' + str(pdk / ('libs.tech/' + m[2] + '/sky130.lib.spice')) + m[3], fixture)
    fixture = re.sub(r'(?im)^\.include\s+\$PDK_ROOT/\$PDK/(.*)$',
                     lambda m: '.include ' + str(pdk / m[1]), fixture)
    model_globals = audit_model_globals(fixture,pdk)
    destination = Path(out)
    included = destination.with_suffix('.dut.spice')
    original_input = destination.with_suffix('.native_input.spice')
    original_input.write_text(text)
    namespace = namespace_native_spice(original_input, included, expected_ports=pins,
                                       namespace='specdut', forbidden_nodes=['0','gnd'])
    lines = fixture.splitlines()
    lines.insert(1, '.include ' + str(included.resolve()))
    # A fixture can omit its final .end; it cannot contain multiple terminals.
    lines = [line for line in lines if line.strip().lower() != '.end'] + ['.end']
    stress_plan = None
    if Path(tb).name in DEVICE_STRESS_DECKS:
        # Save every rated device terminal and write it after the existing
        # transient; no analysis, stimulus or DUT element is added.
        saves, control, phase = device_stress.instrument(included, instance, 'tran', 'tran')
        start = [i for i, line in enumerate(lines) if line.strip().lower() == '.control']
        stop = [i for i, line in enumerate(lines) if line.strip().lower() == 'quit']
        if len(start) != 1 or len(stop) != 1 or stop[0] < start[0]:
            raise ValueError('Device-stress instrumentation needs one control block ending in quit')
        lines[stop[0]:stop[0]] = control
        lines[start[0]:start[0]] = saves
        stress_plan = destination.with_suffix('.devstress.json')
        device_stress.write_plan(stress_plan, Path(tb).name, [phase])
    destination.write_text('\n'.join(lines) + '\n')
    record = {'schema': 'ams.spec-candidate-binding.v1', 'candidate_top': name,
              'candidate_sha256': hashlib.sha256(Path(candidate).read_bytes()).hexdigest(),
              'included_candidate_sha256': hashlib.sha256(included.read_bytes()).hexdigest(),
              'candidate_input_bytes_preserved': original_input.read_bytes() == Path(candidate).read_bytes(),
              'candidate_original_input': str(original_input),
              'simulation_copy_node_names_changed': True,
              'candidate_graph_preserved': namespace['native_graph_preserved'],
              'namespace': namespace,
              'extracted_port_order': pins, 'spec_bindings': bindings,
              'internal_nodes_used': [], 'added_dut_elements': [],
              'external_observer_elements': sensors, 'channels': channels, 'audit_files': audit_files,
              'response_trace_exports': response_exports,
              'device_stress_plan': str(stress_plan) if stress_plan else None,
              'audit_scope': 'submitted_DUT_native_physical_port_groups',
              'native_interface_mapping': native, 'physical_port_groups': physical_groups,
              'model_global_audit': model_globals,
              'fixture_sha256': hashlib.sha256(Path(tb).read_bytes()).hexdigest(),
              'executed_deck_sha256': hashlib.sha256(destination.read_bytes()).hexdigest()}
    destination.with_suffix('.binding.json').write_text(json.dumps(record, indent=2) + '\n')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('tb')
    parser.add_argument('candidate')
    parser.add_argument('out')
    parser.add_argument('--interface', required=True)
    parser.add_argument('--native-interface')
    args = parser.parse_args()
    interface = json.loads(Path(args.interface).read_text())
    native = json.loads(Path(args.native_interface).read_text()) if args.native_interface else None
    if native is not None and native.get('translated_candidate_sha256') != hashlib.sha256(Path(args.candidate).read_bytes()).hexdigest():
        raise ValueError('Native mapping translation binding does not match the actual candidate bytes')
    prepare(args.tb, args.candidate, interface['decks'][Path(args.tb).name], args.out, native)


if __name__ == '__main__':
    main()
