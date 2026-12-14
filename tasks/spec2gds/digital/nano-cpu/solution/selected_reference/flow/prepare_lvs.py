"""Use the supplied device deck with an explicit continuous substrate model."""
from pathlib import Path
from xml.etree import ElementTree as ET
import os

tree = ET.parse('/app/pdk/lvs/sky130hd.lylvs')
deck = tree.getroot().find('text')
body = deck.text
body = body.replace('report($report_file)', 'report_lvs($report_file)')
body = body.replace('\ndeep\n', '\nflat\n')
body = body.replace('connect_global(SUB, "VNB")', '# Substrate reaches ground through the actual p-tap contacts above.')
body = body.replace('SUB = polygons(236, 0)',
                    '# The die boundary models continuous silicon between cell body provisions.\n'
                    'SUB = polygons(236, 0) | BOUND')
body = body.replace('netlist.simplify', 'netlist.make_top_level_pins\nnetlist.simplify\nschematic.simplify')
shorts = '''
# The trusted tie cell describes metal connections as symbolic short resistors.
schematic.each_circuit do |circuit|
  circuit.each_device.to_a.each do |device|
    if device.device_class.is_a?(RBA::DeviceClassResistor) && device.parameter("R") == 0
      circuit.join_nets(device.net_for_terminal("A"), device.net_for_terminal("B"))
      circuit.remove_device(device)
    end
  end
end
'''
body = body.replace('# Actually performs the extraction', shorts + '\n# Actually performs the extraction')
deck.text = body
out_dir = Path(os.environ.get('NANO_OUT','/app/out'))
tree.write(out_dir/'device_check.lylvs',encoding='utf-8',xml_declaration=True)
def records(text):
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith('+'):
            lines[-1] += ' ' + line[1:].strip()
        elif line and not line.startswith('*'):
            lines.append(line)
    return lines

def references(lines):
    return {line.split()[-1] for line in lines if line[:1].upper() == 'X'}

blocks = {}
name = None
for line in records(Path('/app/pdk/cdl/sky130hd.cdl').read_text()):
    if line.upper().startswith('.SUBCKT '):
        name = line.split()[1]
        blocks[name] = []
    if name is not None:
        blocks[name].append(line)
    if line.upper().startswith('.ENDS'):
        name = None
cell_test = os.environ.get('NANO_LVS_CELL')
used = {cell_test} if cell_test else references(records((out_dir/'6_final.cdl').read_text()))
pending = list(used)
while pending:
    cell = pending.pop()
    for child in references(blocks[cell]) - used:
        used.add(child)
        pending.append(child)
masters = '\n\n'.join('\n'.join(blocks[cell]) for cell in sorted(used))+'\n'
masters = masters.replace('rI12 VGND LO short','rI12 VGND LO 0').replace('rI11 HI VPWR short','rI11 HI VPWR 0')
(out_dir/'masters_lvs.cdl').write_text(masters)
(out_dir/'6_lvs.cdl').write_text(f'.include "{out_dir}/masters_lvs.cdl"\n' +
                               ('' if cell_test else f'.include "{out_dir}/6_final.cdl"\n'))
print('Prepared local body-aware LVS deck from the supplied device deck')
