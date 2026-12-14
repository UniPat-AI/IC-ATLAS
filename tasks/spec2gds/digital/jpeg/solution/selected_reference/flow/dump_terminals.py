"""Export placed LEF terminals and their intended nets from the final ODB."""
import json
import odb
import os

result = os.environ.get('RESULT_DIR', '/app/out')

db=odb.dbDatabase.create()
odb.read_db(db,result+'/6_final.odb')
block=db.getChip().getBlock()
records=[]
no_geometry=[]
aliases=[]
for inst in block.getInsts():
    if inst.getMaster().getName()=='sky130_fd_sc_hd__conb_1':
                                                                           
        for output,supply in [('HI','VPWR'),('LO','VGND')]:
            a=inst.findITerm(output).getNet()
            b=inst.findITerm(supply).getNet()
            if a is not None and b is not None: aliases.append([a.getName(),b.getName()])
    for term in inst.getITerms():
        net=term.getNet()
        if net is None:
            continue
        boxes=[]
        for layer,rect in term.getGeometries():
            boxes.append([layer.getName(),rect.xMin(),rect.yMin(),rect.xMax(),rect.yMax()])
        name=inst.getName()+'/'+term.getMTerm().getName()
        if boxes:
            records.append([net.getName(),name,boxes])
        else:
            no_geometry.append(name)
for term in block.getBTerms():
    boxes=[]
    for pin in term.getBPins():
        for box in pin.getBoxes():
            boxes.append([box.getTechLayer().getName(),box.xMin(),box.yMin(),box.xMax(),box.yMax()])
    if not boxes:
        raise RuntimeError('Top port has no geometry: '+term.getName())
    records.append([term.getNet().getName(),term.getName(),boxes])
with open(result+'/terminals.json','w') as f:
    json.dump({'dbu':block.getDbUnitsPerMicron(),'terminals':records,'no_geometry':no_geometry,'aliases':aliases},f)
print('Exported',len(records),'terminals;',len(no_geometry),'have no LEF geometry')
