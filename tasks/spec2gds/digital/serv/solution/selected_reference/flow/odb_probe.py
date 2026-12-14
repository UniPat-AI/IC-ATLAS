import odb
print('Encoder', [x for x in dir(odb.dbWireEncoder) if not x.startswith('_')])
print('Decoder', [x for x in dir(odb.dbWireDecoder) if not x.startswith('_')])
print('Wire', [x for x in dir(odb.dbWire) if not x.startswith('_')])
print('Shape', [x for x in dir(odb.dbShape) if not x.startswith('_')])
db=odb.dbDatabase.create()
odb.read_db(db,'/app/out/6_final.odb')
block=db.getChip().getBlock()
wire=next(net.getWire() for net in block.getNets() if net.getWire())
dec=odb.dbWireDecoder()
dec.begin(wire)
for i in range(20):
    op=dec.next()
    print('OP',op,'JID',dec.getJunctionId(),flush=True)
    if op==dec.END_DECODE: break
    if op in (dec.POINT,dec.POINT_EXT):
        print('xy',dec.getPoint(),flush=True)
    if op in (dec.TECH_VIA,dec.VIA):
        shape=odb.dbShape()
        print('shape result',wire.getShape(dec.getJunctionId(),shape))
        print('shape',shape.getType(),shape.getTechLayer(),shape.xMin(),shape.yMin(),shape.xMax(),shape.yMax())
