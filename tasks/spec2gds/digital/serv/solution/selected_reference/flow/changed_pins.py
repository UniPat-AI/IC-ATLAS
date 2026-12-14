"""Invalidate wires only for changed physical pins or changed connectivity."""
import argparse
import json
import odb

parser = argparse.ArgumentParser()
parser.add_argument('before')
parser.add_argument('after')
parser.add_argument('--output', required=True)
args = parser.parse_args()


def box_signature(box):
    layer = box.getTechLayer()
    if layer:
        kind = layer.getName()
    elif box.isTechVia():
        kind = 'techvia:' + box.getTechVia().getName()
    else:
        kind = 'via:' + box.getVia().getName()
    return (kind, box.xMin(), box.yMin(), box.xMax(), box.yMax())


def pin_records(path):
    db = odb.dbDatabase.create()
    odb.read_db(db, path)
    block = db.getChip().getBlock()
    records = {}
    for instance in block.getInsts():
        for pin in instance.getITerms():
            net = pin.getNet()
            if not net or str(net.getSigType()) in ('POWER', 'GROUND'):
                continue
            terminal = pin.getMTerm()
            geometry = tuple(sorted(box_signature(box)
                                    for mpin in terminal.getMPins()
                                    for box in mpin.getGeometry()))
            records[(instance.getName(), terminal.getName())] = (
                net.getName(), tuple(instance.getOrigin()), str(instance.getOrient()), geometry)
    for terminal in block.getBTerms():
        net = terminal.getNet()
        if not net or str(net.getSigType()) in ('POWER', 'GROUND'):
            continue
        geometry = tuple(sorted(box_signature(box)
                                for pin in terminal.getBPins() for box in pin.getBoxes()))
        records[('$top', terminal.getName())] = (net.getName(), geometry)
    return db, block, records


before_db, before_block, before = pin_records(args.before)
after_db, after_block, after = pin_records(args.after)
changed = []
nets = set()
for key in sorted(before.keys() | after.keys()):
    old, new = before.get(key), after.get(key)
    if old == new:
        continue
    changed.append('/'.join(key))
    if old:
        nets.add(old[0])
    if new:
        nets.add(new[0])
print(json.dumps({'changed_pins': changed, 'nets': sorted(nets)}, indent=2))
for name in nets:
    net = after_block.findNet(name)
    if net and net.getWire():
        odb.dbWire.destroy(net.getWire())
odb.write_db(after_db, args.output)
