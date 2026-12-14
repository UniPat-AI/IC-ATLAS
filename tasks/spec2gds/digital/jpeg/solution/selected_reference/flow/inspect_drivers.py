import os
import odb
db=odb.dbDatabase.create()
odb.read_db(db,os.environ['DB_PATH'])
block=db.getChip().getBlock()
for name in ['_22611_','_20973_','_23507_','_23294_','_22600_']:
    inst=block.findInst(name)
    print(name,inst.getMaster().getName(),inst.getLocation())
