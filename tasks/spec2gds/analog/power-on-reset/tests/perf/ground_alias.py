"""Bind the disclosed POR fixture to a proven native port quotient.

Only the fixed external reset_core fixture is flattened. Candidate geometry and
native topology are immutable. A same-net port group has one actual ammeter;
identical ideal fixture drivers are coalesced to avoid an artificial MNA loop.
"""
import hashlib
import json
from pathlib import Path
import re

from gds_interface_v2 import bind_gds_netlist


def bind_por(netlist, destination, ports):
    proof = json.loads(Path(str(netlist) + '.interface.json').read_text())
    return bind_gds_netlist(netlist, destination, ports, instance_path='xipor_iana',
                            interface_mapping=proof)


def _terminals(t):
    kind = t[0][0].lower()
    if kind == 'x':
        return range(1, next((i for i, p in enumerate(t) if '=' in p or p.lower() == 'params:'), len(t)) - 1)
    if kind in 'rclvi':
        return range(1, 3)
    raise ValueError('Unsupported fixed POR fixture card: ' + t[0])


def _port_node(port):
    return re.sub(r'\[(\d+)\]', r'_\1_', port) if port.startswith('otrip_decoded[') else port


def bind_fixture(text, binding):
    """Generate positional analog call, then flatten only the public fixture.

    Returning ideal_driver_conflicts is a normal circuit function rejection;
    two incompatible public ideal drivers must never be fed to a singular MNA.
    """
    rows = re.sub(r'\n[ \t]*\+[ \t]*', ' ', text).splitlines()
    starts = [i for i,r in enumerate(rows) if re.match(r'\s*\.subckt\s+reset_core\b',r,re.I)]
    if len(starts) != 1:
        raise ValueError('One disclosed reset_core fixture is required')
    start=starts[0]
    stops=[i for i in range(start+1,len(rows)) if re.match(r'\s*\.ends(?:\s|$)',rows[i],re.I)]
    if not stops:
        raise ValueError('Unclosed reset_core fixture')
    stop=stops[0];formals=rows[start].split()[2:]
    calls=[i for i,r in enumerate(rows[:start]) if r.split() and r.split()[0].lower()=='xipor']
    if len(calls)!=1:
        raise ValueError('One public reset_core instance is required')
    call=calls[0];actual=rows[call].split()[1:-1]
    if len(formals)!=len(actual):
        raise ValueError('Fixed digital fixture interface mismatch')
    frame=dict(zip(formals,actual))

    def node(n):
        if n.casefold() in ('0','gnd'):
            return '0'
        return frame.get(n,'__por_fixture_'+n)

    canonical={node(_port_node(p)):node(_port_node(rep))
               for p,rep in binding['physical_to_exported'].items()}
    canonical={p:rep for p,rep in canonical.items() if p!=rep}
    analog_calls=0;body=[]
    for row in rows[start+1:stop]:
        t=row.split()
        if not t or t[0].startswith('*'):
            body.append(row);continue
        if t[0].lower()=='.global':
            raise ValueError('Public POR fixture must have explicit ground, without .GLOBAL')
        if t[0].startswith('.'):
            body.append(row);continue
        if t[0].lower()=='xiana':
            t=['xIana']+[_port_node(p) for p in binding['wrapper_port_order']]+[binding['wrapper']]
            analog_calls+=1
        for i in _terminals(t):
            t[i]=node(t[i])
        t[0]=t[0][0]+'ipor_'+t[0][1:]
        body.append(' '.join(t))
    if analog_calls!=1:
        raise ValueError('One analog macro instance is required in the disclosed fixture')
    actual_calls=[row.split()[0] for row in body if row.split() and row.split()[-1]==binding['wrapper']]
    if actual_calls!=['xipor_Iana']:
        raise ValueError('Actual analog fixture instance is ambiguous')
    if binding.get('instance_path', 'xipor_iana').casefold()!=actual_calls[0].casefold():
        raise ValueError('Port audit path does not bind the actual fixture analog instance')
    combined=rows[:call]+body+rows[call+1:start]+rows[stop+1:]
    result=[];drivers={};conflicts=[];in_control=False
    for row in combined:
        if re.match(r'\s*\.control(?:\s|$)',row,re.I):in_control=True
        if in_control:
            result.append(row)
            if re.match(r'\s*\.endc(?:\s|$)',row,re.I):in_control=False
            continue
        t=row.split()
        if not t or t[0].startswith('*') or t[0].startswith('.'):
            result.append(row);continue
        for i in _terminals(t):
            if t[i].casefold()=='gnd':t[i]='0'
            t[i]=canonical.get(t[i],t[i])
        if t[0][0].lower()=='v':
            tail=tuple(v.casefold() for v in t[3:])
            if len(tail)==2 and tail[0]=='dc':
                tail=('dc',float(tail[1]))
            key=(t[1],t[2])
            if t[1]==t[2]:
                if tail not in [('dc',0.0),('0',)]:conflicts.append(t[0])
                continue
            if key in drivers:
                if drivers[key]!=tail:conflicts.append(t[0])
                continue
            drivers[key]=tail
        result.append(' '.join(t))
    binding['fixture_binding']={'schema':'ams.spec-gds.por-fixture-quotient.v1',
        'public_source_sha256':hashlib.sha256(text.encode()).hexdigest(),
        'flattened_fixture_only':'reset_core','candidate_topology_modified':False,
        'analog_port_order':binding['wrapper_port_order'],
        'physical_port_fixture_nodes':{p:node(_port_node(p)) for p in binding['public_port_order']},
        'fixture_node_canonicalization':canonical,'ideal_driver_conflicts':conflicts,
        'same_net_group_currents_are_aggregate':True}
    generated='\n'.join(result)+'\n'
    generated=re.sub(r'(?i)\bv\(([^(),]+)\)',lambda m:'v('+canonical.get(m[1],m[1])+')',generated)
    return generated, conflicts
