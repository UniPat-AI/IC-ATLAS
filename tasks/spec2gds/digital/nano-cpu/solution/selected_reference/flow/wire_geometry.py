"""Export actual routed wire geometry for independent repair planning."""
import json
import os
from pathlib import Path
import odb

out = Path(os.environ.get('NANO_OUT', '/app/out'))
db = odb.dbDatabase.create()
odb.read_db(db, str(out / '6_final.odb'))
block = db.getChip().getBlock()
shapes = []
for net in block.getNets():
    wire = net.getWire()
    if wire is None:
        continue
    decoder = odb.dbWireDecoder()
    decoder.begin(wire)
    first = True
    while True:
        opcode = decoder.next()
        if opcode == odb.dbWireDecoder.END_DECODE:
            break
        if opcode in (odb.dbWireDecoder.PATH, odb.dbWireDecoder.SHORT, odb.dbWireDecoder.VWIRE):
            first = True
        if opcode == odb.dbWireDecoder.JUNCTION:
            first = False
        if opcode in (odb.dbWireDecoder.POINT, odb.dbWireDecoder.POINT_EXT) and first:
            first = False
            continue
        if opcode not in (odb.dbWireDecoder.POINT, odb.dbWireDecoder.POINT_EXT,
                          odb.dbWireDecoder.TECH_VIA, odb.dbWireDecoder.VIA, odb.dbWireDecoder.RECT):
            continue
        shape = odb.dbShape()
        wire.getShape(decoder.getJunctionId(), shape)
        if shape.isVia():
            via = shape.getTechVia() or shape.getVia()
            x, y = shape.getViaXY()
            for box in via.getBoxes():
                layer = box.getTechLayer()
                if layer.getRoutingLevel() == 0:
                    continue
                shapes.append([net.getName(), layer.getName(),
                               x + box.xMin(), y + box.yMin(),
                               x + box.xMax(), y + box.yMax()])
            continue
        if shape.getTechLayer() is None:
            continue
        box = shape.getBox()
        shapes.append([net.getName(), shape.getTechLayer().getName(),
                       box.xMin(), box.yMin(), box.xMax(), box.yMax()])
die = block.getDieArea()
result = {'dbu': block.getDbUnitsPerMicron(),
          'grid': db.getTech().getManufacturingGrid(),
          'die_box': [die.xMin(), die.yMin(), die.xMax(), die.yMax()],
          'shapes': shapes}
(out / 'wire_geometry.json').write_text(json.dumps(result))
print('Exported', len(shapes), 'wire rectangles')
