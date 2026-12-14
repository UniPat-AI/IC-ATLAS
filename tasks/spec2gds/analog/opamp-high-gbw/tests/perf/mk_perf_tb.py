#!/usr/bin/env python3
"""Connect the public fixture to this candidate's own top through port ammeters."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from gds_interface_v2 import audit_control, bind_gds_netlist
from fixture_alias import adapt_fixture
import device_stress

# Decks whose existing analyses also feed the rated device-voltage gate.
DEVICE_STRESS_DECKS = ('av0.spice', 'cmrr.spice', 'ena_toggle.spice')


def bind(fixture, candidate, output, interface):
    # A global FET corner copy <deck>_<corner>.spice observes like its TT deck.
    base = re.sub(r'_(?:ss|ff|sf|fs)\.spice$', '.spice', fixture.name)
    original = re.sub(r'\n\s*\+\s*', ' ', fixture.read_text())
    if re.search(r'^\s*\.subckt\b', original, re.M | re.I):
        raise ValueError('A public external fixture cannot contain the target circuit')
    calls, rows, call_nodes = [], [], {}
    old_order = interface['wrapper_ports']
    ports = interface['physical_ports']
    for row in original.splitlines():
        tokens = row.split()
        if tokens and tokens[0][0].lower() == 'x' and tokens[-1].lower() == 'spec_dut':
            if len(tokens[1:-1]) != len(old_order):
                raise ValueError('External fixture pin count is inconsistent')
            nodes = dict(zip(old_order, tokens[1:-1]))
            for pin, connected in interface.get('fixed_pins', {}).items():
                if connected not in nodes:
                    raise ValueError('Fixed pin connection is not a public external net')
                nodes[pin] = nodes[connected]
            calls.append(tokens[0].lower())
            call_nodes[tokens[0].lower()] = nodes
        rows.append(row)
    if not calls or len(calls) != len(set(calls)):
        raise ValueError('Missing or duplicated candidate instances')
    dut = output.with_suffix('.dut.spice')
    proof_file = Path(str(candidate) + '.interface.json')
    proof = json.loads(proof_file.read_text()) if proof_file.is_file() else None
    globals_ = re.findall(r'(?im)^\s*\.global\s+(.+)$', original)
    primary = bind_gds_netlist(candidate, dut, ports, instance_path=calls[0], wrapper='spec_dut',
        interface_mapping=proof, forbidden_nodes=[name for row in globals_ for name in row.split()])
    if (base == 'ena_toggle.spice'
            and primary['physical_to_exported']['ena'] == primary['physical_to_exported']['dvdd']):
        # A proven ena = dvdd short is a legal layout with no separate enable input: the
        # toggle cannot be driven, so ena stays at dvdd and the enable gates fail normally.
        rows = [row for row in rows if not row.lower().startswith('vena ')]
    adapted, fixture_alias = adapt_fixture('\n'.join(rows), call_nodes, primary)
    rows = adapted.splitlines()
    bindings = [primary]
    for instance in calls[1:]:
        binding = deepcopy(primary)
        binding['instance_path'] = instance
        for channel in binding['channels']:
            channel['voltage'] = channel['voltage'].replace(calls[0] + '.', instance + '.', 1)
            channel['current'] = channel['current'].replace(calls[0] + '.', instance + '.', 1)
        bindings.append(binding)
    text = '\n'.join(row for row in rows if not re.fullmatch(r'\s*\.end\s*', row, re.I))
    vectors = ' '.join(vector for binding in bindings for channel in binding['channels']
                       for vector in (channel['voltage'], channel['current']))
    text = text.replace('.control', '.save ' + vectors + '\n.control\nsave ' + vectors, 1)
    phases = []
    stress_saves, stress_phases = [], []
    def observation(name, index, options):
        phase = name + '_' + calls[index]
        phases.append({'name': phase, 'binding_index': index,
                       'file': 'port_audit_' + phase + '.data', 'read_options': options})
        block = 'set numdgt=17\nunset wr_vecnames\n' + audit_control(bindings[index], phase)
        if fixture.name in DEVICE_STRESS_DECKS:
            # Rated device terminals of this instance, written from the same
            # current analysis result; no analysis or DUT element is added.
            row = [r for r in rows if r.split() and r.split()[0].lower() == calls[index]
                   and r.split()[-1].lower() == 'spec_dut']
            if len(row) != 1:
                raise ValueError('Device-stress instrumentation needs one call per candidate instance')
            kind = 'tran' if options.get('endpoint') is not None and options.get('kind') is None else 'op'
            saves, control, record = device_stress.instrument(dut, row[0], phase, kind)
            stress_saves.extend(saves)
            stress_phases.append(record)
            block += '\n' + '\n'.join(control) if control else ''
        return block
    if fixture.name == 'dc_bandgap_simple.spice':
        block = observation('temperature_sweep', 0, {'kind': 'dc_sweep', 'expected_points': 166, 'expected_scale': [-40, 125]})
    elif fixture.name.startswith('line_supply_'):
        block = observation('line_supply_op', 0, {'kind': 'dc'})
    elif base == 'av0.spice':
        startup = observation('offset_transient', 0, {'endpoint': 10.0})
        text = re.sub(r'(?im)^(\s*ac dec .*?)$', lambda m: startup + '\n' + m[1], text, count=1)
        block = 'op\n' + observation('post_measurement_dc', 0, {'kind': 'dc'})
    elif fixture.name == 'pi.spice':
        block = observation('rails_dc', 0, {'kind': 'dc_sweep', 'expected_points': 61, 'expected_scale': [-0.003, 0.003]})
    elif base == 'cmrr.spice':
        block = 'op\n' + '\n'.join(observation('post_measurement_dc', i, {'kind': 'dc'}) for i in range(len(bindings)))
    elif base == 'ena_toggle.spice':
        # All-port table of the whole toggle; its integration window is the disabled interval.
        block = observation('transient', 0, {'endpoint': 82e-6, 'window': [72e-6, 82e-6]})
    else:
        coarse = fixture.name.endswith('_coarse.spice')
        end = 1202.7e-6 if coarse else 135e-6 if fixture.name == 'clockpath.spice' else 25 / 32768 if fixture.name == 'converter_measurements.spice' else 250e-6
        window = [1202.15e-6, end] if coarse else [40e-6, 120e-6] if fixture.name == 'clockpath.spice' else [19.75 / 32768, 24.75 / 32768] if fixture.name == 'converter_measurements.spice' else [50e-6, 250e-6]
        block = observation('transient', 0, {'endpoint': end, 'window': window})
    text = text.replace('.endc', block + '\n.endc')
    stress_plan = None
    if fixture.name in DEVICE_STRESS_DECKS:
        if stress_saves:
            text = text.replace('.control', '\n'.join(stress_saves) + '\n.control', 1)
        stress_plan = output.with_suffix('.devstress.json')
        device_stress.write_plan(stress_plan, fixture.name, stress_phases)
    # Includes are candidate-local and do not introduce a reference circuit.
    parts = text.splitlines(); parts.insert(1, '.include "' + dut.name + '"')
    output.write_text('\n'.join(parts) + '\n.end\n')
    result = {'bindings': bindings, 'audit_phases': phases,
              'reference_netlist_used': False, 'missing_pins_promoted': False,
              'measurement_devices': 'one zero-volt series ammeter per exported native quotient group',
              'fixture_alias': fixture_alias,
              'device_stress_plan': str(stress_plan) if stress_plan else None,
              'fixed_external_connections': interface.get('fixed_pins', {})}
    output.with_suffix('.binding.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


def main():
    if len(sys.argv) != 4:
        raise SystemExit('usage: mk_perf_tb.py external_fixture.spice extracted_candidate.spice output.spice')
    fixture, candidate, output = map(Path, sys.argv[1:])
    interface = json.loads((Path(__file__).resolve().parent / 'interface.json').read_text())
    bind(fixture, candidate, output, interface)


if __name__ == '__main__':
    main()
