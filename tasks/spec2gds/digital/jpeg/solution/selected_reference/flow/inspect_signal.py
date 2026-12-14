"""Print placed terminals and conductor shapes of selected signal nets."""
import os
import odb

db = odb.dbDatabase.create()
odb.read_db(db, os.environ['DB_PATH'])
block = db.getChip().getBlock()
for name in os.environ['NET_NAMES'].split(','):
    net = block.findNet(name)
    assert net is not None, name
    print('NET', name)
    for term in net.getITerms():
        inst = term.getInst()
        print(inst.getName(), inst.getMaster().getName(), inst.getLocation(),
              inst.getOrient(), term.getMTerm().getName())
        for layer, box in term.getGeometries():
            print(' ', layer.getName(), box.xMin(), box.yMin(), box.xMax(), box.yMax())
