"""Apply proven candidate port identity to the disclosed external fixture only."""
import re


NODE_VECTOR = re.compile(r'(?i)\bv\(([^(),]+)\)')


def adapt_fixture(text, calls, binding):
    parent = {}
    spelling = {}
    def find(name):
        key=name.casefold();parent.setdefault(key,key);spelling.setdefault(key,name)
        if parent[key]!=key:parent[key]=find(parent[key])
        return parent[key]
    def join(names):
        keys=[find(n) for n in names]
        for key in keys[1:]:parent[key]=keys[0]
    physical_to_exported=binding['physical_to_exported']
    groups={}
    for physical,exported in physical_to_exported.items():groups.setdefault(exported,[]).append(physical)
    for physical_group in groups.values():
        for call in calls.values():join([call[p] for p in physical_group])
    all_rows=text.splitlines();priority={'0':-1}
    for index,row in enumerate(all_rows):
        tokens=row.split()
        if tokens and tokens[0][0].casefold()=='v' and not row.lstrip().startswith('*') and len(tokens)>=4:
            priority.setdefault(tokens[1].casefold(),index)
    components={}
    for key in list(parent):components.setdefault(find(key),[]).append(key)
    canonical={}
    for members in components.values():
        selected=min(members,key=lambda n:(priority.get(n,10**9),list(spelling).index(n)))
        for key in members:canonical[key]=spelling[selected]
    def node(name):return canonical.get(name.casefold(),name)
    rows=[];drivers={};removed={};inside=False
    for row in all_rows:
        tokens=row.split()
        if not tokens:rows.append(row);continue
        head=tokens[0].casefold()
        if head=='.control':inside=True
        if not inside and head[0] not in '.*+':
            if head in calls:
                # Each exported representative names one joined physical port group;
                # look it up through that group, not by exported (case-folded) spelling.
                row=tokens[0]+' '+' '.join(node(calls[head][groups[p][0]]) for p in binding['wrapper_port_order'])+' spec_dut'
            else:
                kind=head[0]
                if kind in 'vricb':end=3
                elif kind in 'eg':end=5
                elif kind=='x':end=next((i for i,t in enumerate(tokens) if '=' in t or t.casefold()=='params:'),len(tokens))-1
                else:raise ValueError('Unsupported external fixture card for native alias mapping: '+tokens[0])
                tokens[1:end]=[node(n) for n in tokens[1:end]]
                row=' '.join(tokens)
                if kind=='v':
                    key=tuple(n.casefold() for n in tokens[1:3]);waveform=' '.join(tokens[3:]).casefold()
                    if key in drivers:
                        kept,expected=drivers[key]
                        if waveform!=expected:raise ValueError('Proven native alias joins incompatible disclosed ideal drivers')
                        removed[tokens[0]]=kept;continue
                    if key[0]==key[1]:
                        if waveform not in ('0','dc 0'):raise ValueError('Native alias shorts an incompatible disclosed driver')
                        removed[tokens[0]]=None;continue
                    drivers[key]=(tokens[0],waveform)
        # Control voltage vectors follow the same external nodes; named metrics
        # stay intact. The public BG fixture echoes its stable metric labels.
        if head!='echo':
            row=NODE_VECTOR.sub(lambda m:'v('+node(m[1])+')',row)
            row=re.sub(r'(?i)\b(vecmin|vecmax)\(([^(),]+)\)',lambda m:m[1]+'('+node(m[2])+')',row)
        rows.append(row)
    output=[]
    for row in rows:
        if row.lstrip().casefold().startswith(('.save ','save ')):
            for source in removed:row=re.sub(r'(?i)(?<!\S)i\('+re.escape(source)+r'\)(?!\S)','',row)
        else:
            for source in removed:row=re.sub(r'(?i)\bi\('+re.escape(source)+r'\)','0',row)
        output.append(row)
    return '\n'.join(output)+'\n',{'schema':'spec-gds-external-fixture-alias-adaptation-v1',
        'external_node_map':canonical,'removed_duplicate_compatible_ideal_drivers':removed,
        'per_pin_alias_currents_inferred':False,'removed_driver_current_expression':'zero because that duplicate external driver is absent; not a physical per-pin current estimate',
        'candidate_graph_modified':False,'native_interface_proof_used':binding.get('native_interface_proof') is not None}
