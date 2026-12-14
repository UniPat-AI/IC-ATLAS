import os
import odb
db=odb.dbDatabase.create()
odb.read_db(db,os.environ['DB_PATH'])
block=db.getChip().getBlock()
for name in ['_01032_','_13878_']:
    net=block.findNet(name)
    print('NET',name)
    for it in net.getITerms():
        inst=it.getInst()
        print(inst.getName(),inst.getMaster().getName(),inst.getLocation(),inst.getOrient(),it.getMTerm().getName())
        for layer,box in it.getGeometries():
            print(layer.getName(),box.xMin(),box.yMin(),box.xMax(),box.yMax())
    print('WIRE METHODS',[x for x in dir(net.getWire()) if not x.startswith('_')])
print('SHAPE METHODS',[x for x in dir(odb.dbWireShapeItr) if not x.startswith('_')])
