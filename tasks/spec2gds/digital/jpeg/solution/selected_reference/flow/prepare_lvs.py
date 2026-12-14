"""Translate the library's declared shorts into net aliases for SPICE LVS."""
import os
from pathlib import Path
import pya

result=Path(os.environ.get('RESULT_DIR','/app/out'))
def statements(text):
    current=''
    for raw in text.splitlines():
        line=raw.strip()
        if not line or line.startswith('*'): continue
        if line.startswith('+'):
            current+=' '+line[1:].strip()
        else:
            if current: yield current
            current=line
    if current: yield current

definitions={}
name=None
for line in statements(Path('/app/pdk/cdl/sky130hd.cdl').read_text()):
    fields=line.split()
    if fields[0].lower()=='.subckt':
        name=fields[1].lower()
        definitions[name]=[]
    if name is not None: definitions[name].append(line)
    if fields[0].lower()=='.ends': name=None
used_masters=set()
def require(name):
    if name in used_masters: return
    used_masters.add(name)
    for line in definitions[name]:
        fields=line.split()
        if fields[0].lower().startswith('x'):
            children=[f.lower() for f in fields[1:] if f.lower() in definitions]
            assert len(children)==1, 'Unknown library subcircuit call: '+line
            require(children[0])
for line in statements((result/'6_final.cdl').read_text()):
    fields=line.split()
    if fields[0].lower().startswith('x'): require(fields[-1].lower())
masters=[line for name,lines in definitions.items() if name in used_masters for line in lines]
shorts=0
for i,line in enumerate(masters):
    fields=line.split()
    if len(fields)==4 and fields[0].lower().startswith('r') and fields[-1].lower()=='short':
        masters[i]=' '.join(fields[:3]+['0'])
        shorts+=1
assert shorts>=2, 'Missing trusted-library short model'
(result/'lvs_masters.cdl').write_text('\n'.join(masters)+'\n')
(result/'lvs_input.cdl').write_text(f'.include "{result}/lvs_masters.cdl"\n.include "{result}/6_final.cdl"\n')
netlist=pya.Netlist()
netlist.read(str(result/'lvs_input.cdl'),pya.NetlistSpiceReader())
conb=netlist.circuit_by_name('SKY130_FD_SC_HD__CONB_1')
for dev in list(conb.each_device()):
    assert dev.device_class().name=='RES' and dev.parameter('R')==0
    conb.join_nets(dev.net_for_terminal(0),dev.net_for_terminal(1))
    conb.remove_device(dev)
netlist.flatten_circuit(conb)
top=netlist.circuit_by_name('JPEG_ENCODER')
used=set()
def visit(circuit):
    if circuit.name in used: return
    used.add(circuit.name)
    for sub in circuit.each_subcircuit(): visit(sub.circuit_ref())
visit(top)
for circuit in list(netlist.each_circuit()):
    if circuit.name not in used: netlist.remove(circuit)
netlist.simplify()
writer=pya.NetlistSpiceWriter()
writer.use_net_names=True
writer.with_comments=True
netlist.write(str(result/'lvs_reference.cdl'),writer)
print('Prepared device-level reference with',len(used),'reachable circuits and',shorts,'declared short connections')
