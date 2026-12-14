"""Use only proven native node identities to aggregate indistinguishable ports.

Finite resistor/device paths are never merged. Equal external ideal drivers are
coalesced only after native equivalence establishes that the DUT ports coincide.
"""
from decimal import Decimal
import re


def signature(value):
    original=value.lower().strip()
    text=''.join(original.split())
    try:return ('constant',str(Decimal(text).normalize()))
    except Exception:pass
    points=re.fullmatch(r'pwl\((.*)\)',original)
    if points:
        numbers=re.findall(r'[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?[a-z]*',points[1])
        if len(numbers)>=2 and len(numbers)%2==0:
            values=numbers[1::2]
            if len(set(values))==1:
                try:return ('constant',str(Decimal(values[0]).normalize()))
                except Exception:pass
    return ('literal_waveform',text)


def coalesce_fixture(fixture,nodes):
    nodes=list(dict.fromkeys(n.lower() for n in nodes))
    if len(nodes)==1:return fixture,nodes[0],[]
    rows=fixture.splitlines();drivers={}
    for i,row in enumerate(rows):
        t=row.split()
        if len(t)>=4 and t[0][0].lower()=='v' and t[1].lower() in nodes:
            if t[2]!='0' or t[1].lower() in drivers:
                raise ValueError('Alias fixture needs one ground-referenced ideal voltage driver per driven node')
            drivers[t[1].lower()]=(i,t[0],signature(' '.join(t[3:])))
    signatures=[r[2] for r in drivers.values()]
    if '0' in nodes:signatures.append(('constant','0'))
    if signatures and any(s!=signatures[0] for s in signatures):
        raise ValueError('Proven same-net candidate ports have incompatible external fixture voltages')
    if any(re.search(r'(?im)^\s*alter\s+'+re.escape(r[1])+r'\b',fixture) for r in drivers.values()):
        raise ValueError('Independently altered code inputs must remain distinct physical nets')
    if '0' in nodes:canonical='0';keep=None
    elif drivers:
        # Retain the explicitly observed supply driver where one exists. Its
        # current now measures the unique aggregate, not a guessed split.
        canonical=max(drivers,key=lambda n:len(re.findall(r'(?i)i\('+re.escape(drivers[n][1])+r'\)',fixture)))
        keep=drivers[canonical][1]
    else:canonical=nodes[0];keep=None
    removed=[r[1] for r in drivers.values() if r[1]!=keep]
    drop={r[0] for r in drivers.values() if r[1] in removed}
    if keep is None and any(re.search(r'(?i)i\('+re.escape(name)+r'\)',fixture) for name in removed):
        raise ValueError('Ground-source current attribution requires an explicit aggregate measurement contract')
    fixture='\n'.join(row for i,row in enumerate(rows) if i not in drop)+'\n'
    for name in removed:
        if keep:fixture=re.sub(r'(?i)(?<=i\()'+re.escape(name)+r'(?=\))',keep,fixture)
    # Never rewrite the simulator's global node0. It is only the canonical target.
    alphabet=r'A-Za-z0-9_.$#:/\[\]'
    for node in nodes:
        if node==canonical or node=='0':continue
        fixture=re.sub(r'(?<!['+alphabet+r'])'+re.escape(node)+r'(?!['+alphabet+r'])',lambda _m:canonical,fixture,flags=re.I)
    return fixture,canonical,removed


def groups(bindings,pins,native,fixture):
    declared={p.lower():p for p in bindings}
    if native is None:
        return fixture,[{'covered_ports':[p],'exported_ports':[p],'fixture_node':bindings[declared[p.lower()]]} for p in pins]
    if {p.lower() for p in native['declared_ports']}!=set(declared):
        raise ValueError('Native alias proof covers a different declared interface')
    if {p.lower() for p in native['exported_ports']}!={p.lower() for p in pins}:
        raise ValueError('Translated candidate header differs from actual native exported header')
    parent={p:p for p in declared}
    def find(p):
        p=p.lower()
        while parent[p]!=p:p=parent[p]
        return p
    for group in native['physical_alias_groups']:
        for p in group[1:]:parent[find(p)]=find(group[0])
    exported={k.lower():v.lower() for k,v in native['physical_to_exported'].items()}
    if set(exported)!=set(declared) or any(v not in {p.lower() for p in pins} for v in exported.values()):
        raise ValueError('Native port quotient is incomplete')
    order=[]
    for pin in pins:
        owners=[p for p,target in exported.items() if target==pin.lower()]
        if not owners:raise ValueError('Native exported port has no declared physical owner')
        group=find(owners[0])
        if group not in order:order.append(group)
    result=[]
    for group in order:
        covered=[p for p in declared if find(p)==group]
        actual=[p for p in pins if any(exported[c]==p.lower() for c in covered)]
        fixture,node,removed=coalesce_fixture(fixture,[bindings[declared[p]] for p in covered])
        result.append({'covered_ports':[declared[p] for p in covered],'exported_ports':actual,
                       'fixture_node':node,'coalesced_voltage_drivers':removed,
                       'individual_alias_currents_identifiable':len(covered)==1})
    return fixture,result
