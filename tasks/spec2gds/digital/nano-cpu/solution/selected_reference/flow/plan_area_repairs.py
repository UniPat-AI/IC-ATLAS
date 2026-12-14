"""Find spacing-safe Manhattan wire extensions for metal minimum-area islands."""
import json
import os
from pathlib import Path
import pya

out = Path(os.environ.get('NANO_OUT', '/app/out'))
layout = pya.Layout()
layout.read(str(out / '6_final.gds'))
top = layout.cell('Nano_cpu')
geometry = json.loads((out / 'wire_geometry.json').read_text())
scale = 1 / (geometry['dbu'] * layout.dbu)
grid = round(geometry['grid'] * scale)
die = pya.Box(*[round(value * scale) for value in geometry['die_box']])
wire_boxes = {}
for name, layer, *box in geometry['shapes']:
    wire_boxes.setdefault(layer, []).append((name, pya.Box(*[round(v * scale) for v in box])))
report = pya.ReportDatabase()
report.load(str(out / 'drc.rdb'))
regions = {}
repairs = []
unresolved = []
for item in report.each_item():
    category = report.category_by_id(item.category_id()).name()
    if category not in ('m1.6', 'm2.6', 'm3.6', 'm4.4'):
        continue
    level = int(category[1])
    layer = 'met' + str(level)
    if layer not in regions:
        regions[layer] = pya.Region(top.begin_shapes_rec(layout.find_layer(67 + level, 20))).merged()
    metal = regions[layer]
    for value in item.each_value():
        if not value.is_polygon():
            continue
        island = pya.Region(value.polygon().to_itype(layout.dbu))
        bbox = island.bbox()
        owners = [(net, box) for net, box in wire_boxes.get(layer, [])
                  if box.overlaps(bbox) and not (pya.Region(box) & island).is_empty()]
        nets = set(net for net, _ in owners)
        if len(nets) != 1:
            unresolved.append([category, str(bbox), 'ambiguous owner', sorted(nets)])
            continue
        net = next(iter(nets))
        width = round((0.3 if level >= 3 else 0.14) / layout.dbu)
        spacing = round((0.31 if level >= 3 else 0.15) / layout.dbu)
        target = {1: 0.085, 2: 0.070, 3: 0.245, 4: 0.245}[level] / layout.dbu**2
        nearby = metal.interacting(pya.Region(bbox.enlarged(round(3 / layout.dbu)))) - island
        points = set()
        for _, box in owners:
            cx = round((box.left + box.right) / (2 * grid)) * grid
            cy = round((box.bottom + box.top) / (2 * grid)) * grid
            points.add((cx, cy))
            if box.width() >= width:
                points.update(((box.left + width // 2, cy), (box.right - width // 2, cy)))
            if box.height() >= width:
                points.update(((cx, box.bottom + width // 2), (cx, box.top - width // 2)))
        found = None
        for length in range(round(0.1 / layout.dbu), round(2 / layout.dbu), round(0.05 / layout.dbu)):
            for x, y in sorted(points):
                if x % grid or y % grid:
                    continue
                for dx, dy in ((length, 0), (-length, 0), (0, length), (0, -length)):
                    box = pya.Box(min(x, x + dx) - width // 2,
                                  min(y, y + dy) - width // 2,
                                  max(x, x + dx) + width // 2,
                                  max(y, y + dy) + width // 2)
                    if (box.left < die.left or box.bottom < die.bottom or
                            box.right > die.right or box.top > die.top):
                        continue
                    extension = pya.Region(box)
                    merged = (island | extension).merged()
                    if merged.count() != 1 or merged.area() <= target:
                        continue
                    if not (extension.sized(spacing) & nearby).is_empty():
                        continue
                    found = {'net': net, 'layer': layer,
                             'from': [round(x * layout.dbu, 6), round(y * layout.dbu, 6)],
                             'to': [round((x + dx) * layout.dbu, 6), round((y + dy) * layout.dbu, 6)]}
                    regions[layer] = metal | extension
                    break
                if found:
                    break
            if found:
                break
        if found:
            repairs.append(found)
        else:
            unresolved.append([category, str(bbox), net, 'no spacing-safe extension'])
(out / 'area_repairs.json').write_text(json.dumps(repairs, indent=2) + '\n')
(out / 'area_unresolved.json').write_text(json.dumps(unresolved, indent=2) + '\n')
print('Planned', len(repairs), 'extensions;', len(unresolved), 'unresolved')
for entry in unresolved[:20]:
    print(entry)
if not repairs and report.num_items() > 0:
    raise RuntimeError('No automatic area repair available; geometry needs review')
