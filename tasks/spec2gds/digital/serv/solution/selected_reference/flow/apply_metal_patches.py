"""Append spacing-checked metal patches to their existing ODB signal nets."""
import json
import odb
import os
from pathlib import Path

out=Path(os.environ.get('EDB_OUT_DIR', '/app/out')).resolve()

db=odb.dbDatabase.create()
odb.read_db(db,str(out/'6_final.odb'))
block=db.getChip().getBlock()
layer=db.getTech().findLayer('met3')
with (out/'metal_patches.json').open() as f: plans=json.load(f)
owners=[set() for _ in plans]
net_by_id={}
for net in block.getNets():
    wire=net.getWire()
    if not wire: continue
    net_by_id[net.getId()]=net
    dec=odb.dbWireDecoder()
    dec.begin(wire)
    x=y=0
    while True:
        op=dec.next()
        if op==dec.END_DECODE: break
        if op in (dec.POINT,dec.POINT_EXT): x,y=dec.getPoint()
        elif op in (dec.VIA,dec.TECH_VIA):
            via=dec.getVia() if op==dec.VIA else dec.getTechVia()
            if not any(box.getTechLayer()==layer for box in via.getBoxes()): continue
            for i,plan in enumerate(plans):
                x1,y1,x2,y2=plan['original']
                if x1<=x<=x2 and y1<=y<=y2: owners[i].add(net.getId())
for plan,owner in zip(plans,owners):
    if len(owner)!=1: raise RuntimeError(f'Ambiguous patch owner: {plan} {owner}')
    net=net_by_id[next(iter(owner))]
    x1,y1,x2,y2=plan['patch']
    encoder=odb.dbWireEncoder()
    encoder.append(net.getWire())
    encoder.newPath(layer,'ROUTED')
    half=layer.getWidth()//2
    if x2-x1>=y2-y1:
        y=(y1+y2)//2
        encoder.addPoint(x1+half,y)
        encoder.addPoint(x2-half,y)
    else:
        x=(x1+x2)//2
        encoder.addPoint(x,y1+half)
        encoder.addPoint(x,y2-half)
    encoder.end()
    print('Patched',net.getName(),plan['patch'])
odb.write_db(db,str(out/'6_final.odb'))
