import odb
db=odb.dbDatabase.create()
odb.read_db(db,'/app/out/5_global.odb')
block=db.getChip().getBlock()
inst=block.getInsts()[0]
print(inst.getName(), inst.getTransform())
print([n for n in dir(inst.getTransform()) if not n.startswith('_')])
term=inst.getITerms()[0]
print([n for n in dir(term) if 'eom' in n or 'Box' in n])
for layer,rect in term.getGeometries():
    print(layer.getName())
    print(rect.xMin(),rect.yMin(),rect.xMax(),rect.yMax())
print(inst.getLocation(),inst.getOrient())
