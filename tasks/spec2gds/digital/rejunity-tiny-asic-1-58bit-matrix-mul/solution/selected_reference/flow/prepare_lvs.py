"""Build the reference from the actual design and its used CDL definitions."""
import pathlib
import re
import xml.etree.ElementTree as ET

root = pathlib.Path('/app')
lib = (root / 'pdk/cdl/sky130hd.cdl').read_text()
design = (root / 'out/6_final.cdl').read_text()
definitions = {m.group(1): m.group(0) for m in re.finditer(
    r'^\.SUBCKT\s+(\S+).*?^\.ENDS[^\n]*', lib, re.M | re.S | re.I)}
needed = set(re.findall(r'\bsky130_fd_sc_hd__\w+', design))
pending = list(needed)
while pending:
    name = pending.pop()
    for dependency in re.findall(r'\bsky130_fd_sc_hd__\w+', definitions[name]):
        if dependency not in needed:
            needed.add(dependency)
            pending.append(dependency)
reference = '\n\n'.join(definitions[name] for name in sorted(needed))
                                                                         
reference = re.sub(r' / (?=sky130_fd_sc_hd__)', ' ', reference)
def normalize_shorts(match):
    block = match.group(0)
    aliases = {}
    for short in re.finditer(r'^r\S+\s+(\S+)\s+(\S+)\s+short\s*$', block, re.M | re.I):
        aliases[short.group(2)] = short.group(1)
    block = re.sub(r'^r\S+\s+\S+\s+\S+\s+short\s*$', '', block, flags=re.M | re.I)
    return re.sub(r'\S+', lambda token: aliases.get(token.group(0), token.group(0)), block)
reference = re.sub(r'^\.SUBCKT.*?^\.ENDS[^\n]*', normalize_shorts, reference, flags=re.M | re.S | re.I)
(root / 'out/lvs_reference.cir').write_text(reference + '\n\n' + design)
print(f'Prepared {len(needed)} used cell definitions')

deck = ET.parse(root / 'pdk/lvs/sky130hd.lylvs')
script = deck.getroot().find('text')
script.text = script.text.replace('report($report_file)', 'report_lvs($report_file)')
                                                                                 
script.text = script.text.replace('SUB = polygons(236, 0)', 'SUB = BOUND - NWELL')
script.text = script.text.replace('connect_global(SUB, "VNB")', '# Substrate connects physically through PTAP.')
script.text = script.text.replace('#netlist.make_top_level_pins', '''
top = netlist.top_circuit
top.each_net do |net|
  unless net.name.empty?
    net.name.split(",").each do |name|
      pin = top.create_pin(name)
      top.connect_pin(pin.id, net)
    end
  end
end
''')
script.text = script.text.replace('\ndeep\n', '\n# Flat extraction preserves the continuous shared substrate.\n')
script.text = script.text.replace('\nalign\n', '\nschematic.flatten\nschematic.simplify\n')
deck.write(root / 'out/check.lylvs', encoding='utf-8', xml_declaration=True)
