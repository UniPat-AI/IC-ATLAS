import json
import os
from pathlib import Path
import odb

out=Path(os.environ.get('NANO_OUT','/app/out'))
db=odb.dbDatabase.create()
odb.read_db(db,str(out/'6_final.odb'))
block=db.getChip().getBlock()
conductors={'li1','met1','met2','met3','met4','met5','nwell','pwell'}
terminals=[]
aliases=[]
well_terms=0
for inst in block.getInsts():
    for pin in inst.getITerms():
        net=pin.getNet()
        if net is None:
            continue
        boxes=[]
        for layer,rect in pin.getGeometries():
            if layer.getName() in conductors:
                boxes.append([layer.getName(),rect.xMin(),rect.yMin(),rect.xMax(),rect.yMax()])
        if any(box[0] in ('nwell','pwell') for box in boxes):
            well_terms+=1
        if boxes:
            terminals.append([inst.getName()+'/'+pin.getMTerm().getName(),net.getName(),boxes])
        else:
            raise RuntimeError('Connected terminal has no recognized geometry: '+inst.getName()+'/'+pin.getMTerm().getName())
    if inst.getMaster().getName()=='sky130_fd_sc_hd__conb_1':
        for output,supply in [('HI','VPWR'),('LO','VGND')]:
            output_net=inst.findITerm(output).getNet()
            supply_net=inst.findITerm(supply).getNet()
            if output_net is not None and supply_net is not None:
                aliases.append([output_net.getName(),supply_net.getName()])
for port in block.getBTerms():
    boxes=[]
    for pin in port.getBPins():
        for rect in pin.getBoxes():
            layer=rect.getTechLayer().getName()
            if layer in conductors:
                boxes.append([layer,rect.xMin(),rect.yMin(),rect.xMax(),rect.yMax()])
    if not boxes:
        raise RuntimeError('Missing top-level metal pin: '+port.getName())
    terminals.append(['PORT/'+port.getName(),port.getNet().getName(),boxes])
(out/'metal_manifest.json').write_text(json.dumps({
    'dbu':block.getDbUnitsPerMicron(),'terminals':terminals,
    'aliases':aliases,'well_terminals':well_terms}))
print('Exported',len(terminals),'terminals, including',well_terms,'body/well terminals')
