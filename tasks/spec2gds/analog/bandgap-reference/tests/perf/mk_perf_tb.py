#!/usr/bin/env python3
"""Connect the public fixture to this candidate's own top through port ammeters."""
from copy import deepcopy
import json
from pathlib import Path
import re
import sys

from gds_interface_v2 import audit_control, bind_gds_netlist
from fixture_alias import adapt_fixture
import junction_bias

SWEEP_DECKS = ('dc_bandgap_simple.spice', 'dc_bandgap_ss.spice', 'dc_bandgap_ff.spice', 'dc_bandgap_sf.spice', 'dc_bandgap_fs.spice')
SWEEP_POINTS = 166
STARTUP_DECK = re.compile(r'startup_(?:slow|fast)_(?:tt|ss|ff|sf|fs)_(?:m40|27|125)\.spice')


def bind(fixture, candidate, output, interface):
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
    def observation(name, index, options):
        phase = name + '_' + calls[index]
        phases.append({'name': phase, 'binding_index': index,
                       'file': 'port_audit_' + phase + '.data', 'read_options': options})
        return 'set numdgt=17\nunset wr_vecnames\n' + audit_control(bindings[index], phase)
    if fixture.name == 'dc_bandgap_simple.spice':
        block = observation('temperature_sweep', 0, {'kind': 'dc_sweep', 'expected_points': 166, 'expected_scale': [-40, 125]})
    elif fixture.name in ('dc_bandgap_ss.spice', 'dc_bandgap_ff.spice', 'dc_bandgap_sf.spice', 'dc_bandgap_fs.spice',
                          'line_supply_162.spice', 'line_supply_17.spice', 'line_supply_18.spice',
                          'line_supply_19.spice', 'line_supply_198.spice') or STARTUP_DECK.fullmatch(fixture.name):
        # Process-corner sweeps and the five supply OPs are VBG observations only: no port
        # table/power phase, which also keeps the bounded completion record at one full
        # port binding per power stage (the 4 MiB outer harness archive holds it).
        block = ''
    else:
        raise ValueError('Undeclared BG scientific fixture: ' + fixture.name)
    if fixture.name in SWEEP_DECKS:
        # The MOS terminal voltages this sweep already computed, for the junction forward-bias check.
        instance = next(row for row in rows if row.split() and row.split()[0].lower() == calls[0])
        control, plan = junction_bias.instrument(dut, instance, SWEEP_POINTS)
        block = '\n'.join(control) + '\n' + block
        output.with_suffix('.junction.json').write_text(json.dumps(plan))
    text = text.replace('.endc', block + '\n.endc')
    # Includes are candidate-local and do not introduce a reference circuit.
    parts = text.splitlines(); parts.insert(1, '.include "' + dut.name + '"')
    output.write_text('\n'.join(parts) + '\n.end\n')
    result = {'bindings': bindings, 'audit_phases': phases,
              'reference_netlist_used': False, 'missing_pins_promoted': False,
              'measurement_devices': 'one zero-volt series ammeter per exported native quotient group',
              'fixture_alias': fixture_alias,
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
