"""Adapt the trusted CDL's ideal-short syntax for KLayout's SPICE reader."""
from pathlib import Path
import xml.etree.ElementTree as ET
import os

out=Path(os.environ.get('EDB_OUT_DIR', '/app/out')).resolve()
lines=Path('/app/pdk/cdl/sky130hd.cdl').read_text().splitlines()
cells={}
name=None
for line in lines:
    fields=line.split()
    if fields and fields[0].upper()=='.SUBCKT':
        name=fields[1]
        cells[name]=[]
    if name is not None:
        cells[name].append(line)
    if fields and fields[0].upper()=='.ENDS':
        name=None
def logical_lines(text):
    result=[]
    for line in text.splitlines():
        if line.startswith('+'): result[-1]+=' '+line[1:]
        else: result.append(line)
    return result
used={line.split()[-1] for line in logical_lines((out/'6_final.cdl').read_text()) if line[:1].lower()=='x'}
pending=list(used)
while pending:
    cell=pending.pop()
    for line in cells[cell]:
        if line[:1].lower()=='x':
            master=line.split()[-1]
            if master not in used:
                used.add(master)
                pending.append(master)
lines=[line for name in sorted(used) for line in cells[name]]
for i,line in enumerate(lines):
    fields=line.split()
    if fields and fields[0][0].lower()=='r' and fields[-1]=='short':
        lines[i]=' '.join(fields[:-1]+['0'])
    elif fields and fields[0][0].lower()=='x' and fields[-2]=='/':
        lines[i]=' '.join(fields[:-2]+fields[-1:])
(out/'cells_lvs.cir').write_text('\n'.join(lines)+'\n')
(out/'lvs_reference.cir').write_text(f'.include "{out}/cells_lvs.cir"\n.include "{out}/6_final.cdl"\n')
deck=ET.parse('/app/pdk/lvs/sky130hd.lylvs').getroot().find('text').text
deck=deck.replace('report_lvs("lvs_report.lvsdb")',f'report_lvs("{out}/lvs_report.lvsdb")')
deck=deck.replace('#schematic.simplify', '''
# Ideal short elements are aliases, not physical resistors.
netlist.make_top_level_pins
netlist.flatten
schematic.flatten
schematic.each_circuit do |c|
  shorts = c.each_device.select { |d| d.device_class.name == "RES" && d.parameter("R") == 0 }
  shorts.each do |d|
    c.join_nets(d.net_for_terminal("A"), d.net_for_terminal("B"))
    c.remove_device(d)
  end
end
schematic.simplify
netlist.simplify
''')
(out/'device_lvs.lvs').write_text(deck)
