import os
import odb

db=odb.dbDatabase.create()
odb.read_db(db,os.environ['DB_PATH'])
block=db.getChip().getBlock()
for net in block.getNets():
    if net.getName() == 'zero_' or net.getSigType() in ('POWER','GROUND'):
        print('NET',net.getName(),net.getSigType(),'special',net.isSpecial(),
              'iterms',len(net.getITerms()),'bterms',len(net.getBTerms()))
        if net.getName() not in ('VDD','VSS'):
            for term in net.getITerms():
                print(' ',term.getInst().getName(),term.getInst().getMaster().getName(),term.getMTerm().getName(),term.getMTerm().getIoType())
            for term in net.getBTerms(): print(' PORT',term.getName())
