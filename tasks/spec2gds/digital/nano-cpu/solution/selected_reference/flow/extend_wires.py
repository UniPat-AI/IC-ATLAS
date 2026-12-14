"""Apply reviewed, grid-aligned route extensions and rebuild the ODB."""
from decimal import Decimal
import json
import os
from pathlib import Path
import odb

out=Path(os.environ.get('NANO_OUT','/app/out'))
repairs=json.loads(Path(os.environ['NANO_REPAIRS']).read_text())
db=odb.dbDatabase.create()
odb.read_db(db,str(out/'6_final.odb'))
block=db.getChip().getBlock()
dbu=block.getDbUnitsPerMicron()
grid=db.getTech().getManufacturingGrid()
die=block.getDieArea()

def point(values):
    result=[]
    for value in values:
        coordinate=Decimal(str(value))*dbu
        if coordinate!=int(coordinate) or int(coordinate)%grid:
            raise ValueError('Off-grid repair coordinate')
        result.append(int(coordinate))
    if len(result)!=2 or not (die.xMin()<=result[0]<=die.xMax() and die.yMin()<=result[1]<=die.yMax()):
        raise ValueError('Repair point outside die')
    return result

for repair in repairs:
    net=block.findNet(repair['net'])
    layer=db.getTech().findLayer(repair['layer'])
    if net is None or net.getWire() is None or layer is None:
        raise ValueError('Missing repair net, wire or layer')
    start,end=point(repair['from']),point(repair['to'])
    if start==end or (start[0]!=end[0] and start[1]!=end[1]):
        raise ValueError('Repair must be a nonzero Manhattan segment')
    half_width=layer.getWidth()//2
    if (min(start[0],end[0])-half_width<die.xMin() or
            min(start[1],end[1])-half_width<die.yMin() or
            max(start[0],end[0])+half_width>die.xMax() or
            max(start[1],end[1])+half_width>die.yMax()):
        raise ValueError('Repair metal extends outside die')
    encoder=odb.dbWireEncoder()
    encoder.append(net.getWire())
    encoder.newPath(layer,'ROUTED')
    encoder.addPoint(*start)
    encoder.addPoint(*end)
    encoder.end()
    print('Extended',repair['net'],repair['layer'],start,end)
odb.write_db(db,str(out/'6_final.odb'))
