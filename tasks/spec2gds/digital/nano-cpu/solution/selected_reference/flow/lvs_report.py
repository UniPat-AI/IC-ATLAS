import pya
import os
import json

out_dir = os.environ.get('NANO_OUT','/app/out')
database = pya.LayoutVsSchematic()
database.read(out_dir+'/device.lvsdb')
summary = []
for pair in database.xref().each_circuit_pair():
    layout, schematic = pair.first(), pair.second()
    summary.append({'layout':layout.name if layout else None,
                    'schematic':schematic.name if schematic else None,
                    'status':str(pair.status())})
print(json.dumps(summary,indent=2))
if not summary or any(item['status'] != 'Match' for item in summary):
    raise RuntimeError('Device LVS mismatch or empty comparison')
