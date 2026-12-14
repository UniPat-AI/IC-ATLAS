"""Plan same-layer, spacing-checked repairs for routed minimum-area islands."""
import json
import math
import pya
import os
from pathlib import Path

out=Path(os.environ.get('EDB_OUT_DIR', '/app/out')).resolve()

layout=pya.Layout()
layout.read(str(out/'6_final.gds'))
top=layout.top_cell()
unit=layout.dbu
metal=pya.Region(top.begin_shapes_rec(layout.layer(70,20))).merged()
minimum=0.24/(unit*unit)
target=0.265/(unit*unit)
spacing=round(0.305/unit)
grid=round(0.005/unit)
bad=[p for p in metal.each() if p.area()<minimum]
plans=[]
for poly in bad:
    box=poly.bbox()
    other=metal-pya.Region(poly)
    candidates=[]
    dw=max(0,math.ceil((target/box.height()-box.width())/grid)*grid)
    dh=max(0,math.ceil((target/box.width()-box.height())/grid)*grid)
    for dl in (0,dw,(dw//(2*grid))*grid):
        candidates.append(pya.Box(box.left-dl,box.bottom,box.right+dw-dl,box.top))
    for db in (0,dh,(dh//(2*grid))*grid):
        candidates.append(pya.Box(box.left,box.bottom-db,box.right,box.top+dh-db))
    chosen=None
    for candidate in candidates:
        if (other & pya.Region(candidate).sized(spacing)).is_empty():
            chosen=candidate
            break
    if chosen is None:
        raise RuntimeError('No spacing-clean patch for '+box.to_s())
    plans.append({'original':[box.left,box.bottom,box.right,box.top],
                  'patch':[chosen.left,chosen.bottom,chosen.right,chosen.top]})
    metal=(metal+pya.Region(chosen)).merged()
with (out/'metal_patches.json').open('w') as f:
    json.dump(plans,f,indent=2)
print('Planned',len(plans),'minimum-area repairs')
