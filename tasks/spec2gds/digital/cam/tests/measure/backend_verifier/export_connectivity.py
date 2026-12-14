"""OpenROAD -python exporter for independent external-metal connectivity.

The caller supplies immutable ODB and trusted LEF paths. No design Tcl or agent
code is sourced. Nonrectangular and virtual geometry fails closed.
"""

from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile


def _sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _list_env(name):
    value = json.loads(os.environ[name])
    if not isinstance(value, list) or not value or any(not isinstance(x, str) or not x for x in value) or len(value) != len(set(value)):
        raise ValueError(name + " must be a nonempty JSON array of unique strings")
    return value


def _box(shape):
    return [shape.xMin(), shape.yMin(), shape.xMax(), shape.yMax()]


def transform_box(box, orient, offset):
    matrices = {"R0": (1, 0, 0, 1), "R90": (0, -1, 1, 0), "R180": (-1, 0, 0, -1), "R270": (0, 1, -1, 0), "MY": (-1, 0, 0, 1), "MX": (1, 0, 0, -1), "MXR90": (0, 1, 1, 0), "MYR90": (0, -1, -1, 0)}
    if orient not in matrices:
        raise ValueError("unsupported instance orientation: " + str(orient))
    a, b, c, d = matrices[orient]
    points = [(a * x + b * y + offset[0], c * x + d * y + offset[1]) for x in (box[0], box[2]) for y in (box[1], box[3])]
    return [min(p[0] for p in points), min(p[1] for p in points), max(p[0] for p in points), max(p[1] for p in points)]


def export_geometry(odb_path, trusted_lefs, power_nets, ground_nets):
    import odb

    if set(power_nets) & set(ground_nets):
        raise ValueError("power/ground net names overlap")
    source_sha = _sha(odb_path)
    lef_hashes = [{"path": str(p), "sha256": _sha(p)} for p in trusted_lefs]
    trusted = odb.dbDatabase.create()
    for path in trusted_lefs:
        odb.read_lef(trusted, str(path))
    if not trusted.getTech():
        raise ValueError("trusted LEFs contain no technology")
    db = odb.dbDatabase.create()
    raw = Path(odb_path).read_bytes()
    if raw[:2] == b"\x1f\x8b":
        with tempfile.NamedTemporaryFile(suffix=".odb") as unpacked:
            unpacked.write(gzip.decompress(raw))
            unpacked.flush()
            odb.read_db(db, unpacked.name)
    else:
        odb.read_db(db, str(odb_path))
    if not db.getChip() or not db.getChip().getBlock():
        raise ValueError("ODB contains no block")
    block, tech = db.getChip().getBlock(), trusted.getTech()
    dbu = tech.getDbUnitsPerMicron()
    if db.getTech().getDbUnitsPerMicron() != dbu:
        raise ValueError("ODB/trusted LEF units differ")
    layers = {}
    for layer in tech.getLayers():
        kind = str(layer.getType())
        well = kind == "MASTERSLICE" and layer.getName() in ("nwell", "pwell")
        if kind not in ("ROUTING", "CUT") and not well:
            continue
        row = {"name": layer.getName(), "kind": "WELL" if well else kind}
        if kind == "CUT":
            low, high = layer.getLowerLayer(), layer.getUpperLayer()
            if not low or not high or str(low.getType()) != "ROUTING" or str(high.getType()) != "ROUTING":
                raise ValueError("unsupported trusted cut stack: " + layer.getName())
            row["connects"] = [low.getName(), high.getName()]
        other = db.getTech().findLayer(layer.getName())
        if not other or str(other.getType()) != kind or other.getRoutingLevel() != layer.getRoutingLevel():
            raise ValueError("ODB/trusted technology mismatch: " + layer.getName())
        layers[layer.getName()] = row
    masters = {}
    for lib in trusted.getLibs():
        for master in lib.getMasters():
            name = master.getName()
            if name in masters:
                raise ValueError("ambiguous trusted master: " + name)
            masters[name] = master
    result = {"schema_version": 1, "complete": True, "unsupported": [], "logical_violations": [], "top": block.getName(), "odb_sha256": source_sha, "trust_model": "trusted_lef_standard_cell_terminals", "dbu_per_micron": dbu, "source_odb": {"path": str(odb_path), "sha256": source_sha}, "trusted_lefs": lef_hashes, "layers": list(layers.values()), "nets": [], "endpoints": [], "shapes": [], "inventory": {}}
    counts = Counter()
    net_rows = {}

    def issue(code, **details):
        result["unsupported"].append({"code": code, **details})

    def net_row(net):
        name = net.getName()
        if name not in net_rows:
            declared = str(net.getSigType())
            role = "POWER" if name in power_nets else "GROUND" if name in ground_nets else declared
            if role not in ("SIGNAL", "CLOCK", "POWER", "GROUND"):
                issue("UNSUPPORTED_NET_TYPE", net=name, declared=declared)
                role = "SIGNAL"
            if declared in ("POWER", "GROUND") and name not in power_nets + ground_nets:
                issue("UNDECLARED_SUPPLY_NET", net=name, declared=declared)
            net_rows[name] = {"name": name, "role": role, "endpoints": []}
        return net_rows[name]

    def add_shape(net, layer, box, kind, endpoint=None, source=None):
        name = layer.getName() if layer else None
        if name not in layers or box[0] >= box[2] or box[1] >= box[3]:
            issue("UNKNOWN_OR_EMPTY_SHAPE", layer=name, box=box, source=source)
            return
        if layers[name]["kind"] == "WELL" and (kind != "pin" or net_rows[net]["role"] not in ("POWER", "GROUND")):
            issue("UNSUPPORTED_NON_PG_WELL_GEOMETRY", layer=name, net=net, source=source)
        result["shapes"].append({"id": "shape_%d" % len(result["shapes"]), "net": net, "layer": name, "box": box, "kind": kind, "endpoint": endpoint, "source": source})
        counts[kind + "_shapes"] += 1

    def add_via(net, via, xy, source):
        if via is None:
            issue("UNKNOWN_VIA", source=source)
            return
        counts["vias"] += 1
        via_layers = set()
        for box in via.getBoxes():
            if box.isVia() or not box.getTechLayer():
                issue("NESTED_OR_UNKNOWN_VIA_GEOMETRY", source=source)
                continue
            layer = box.getTechLayer()
            via_layers.add(layer.getName())
            bounds = _box(box)
            add_shape(net, layer, [bounds[0] + xy[0], bounds[1] + xy[1], bounds[2] + xy[0], bounds[3] + xy[1]], "via", source=source)
        cuts = [name for name in via_layers if name in layers and layers[name]["kind"] == "CUT"]
        if not cuts or any(not set(layers[name]["connects"]) <= via_layers for name in cuts):
            issue("INCOMPLETE_VIA_STACK", source=source, layers=sorted(via_layers))

    for net in block.getNets():
        row = net_row(net)
        wire = net.getWire()
        if wire:
            counts["wires"] += 1
            if wire.isGlobalWire():
                issue("GLOBAL_WIRE_NOT_DETAILED", net=row["name"])
            decoder = odb.dbWireDecoder()
            decoder.begin(wire)
            previous_point = None
                                                                            
            native_point = (0, 0)
            junction_points = {}
                                                                              
                                                                                
                                                                                  
            rect_indices = [i for i in range(wire.length()) if wire.getOpcode(i) & 0x1F == 14]
            for index in range(wire.length()):
                if wire.getOpcode(index) & 0x1F > 17:
                    issue("UNKNOWN_RAW_WIRE_OPCODE", net=row["name"], index=index)
            rect_cursor = 0
            supported = {getattr(odb.dbWireDecoder, name) for name in ("PATH", "JUNCTION", "SHORT", "POINT", "POINT_EXT", "VIA", "TECH_VIA", "ITERM", "BTERM", "RULE", "RECT")}
            while True:
                opcode = decoder.next()
                if opcode == odb.dbWireDecoder.END_DECODE:
                    break
                counts["wire_opcodes"] += 1
                if opcode in (odb.dbWireDecoder.PATH, odb.dbWireDecoder.SHORT):
                    previous_point = None
                if opcode == odb.dbWireDecoder.JUNCTION:
                    previous_point = junction_points.get(decoder.getJunctionValue())
                if opcode in (odb.dbWireDecoder.POINT, odb.dbWireDecoder.POINT_EXT):
                    point = (decoder.getPoint() if opcode == odb.dbWireDecoder.POINT else decoder.getPoint_ext())[:2]
                    if previous_point is not None and point[0] != previous_point[0] and point[1] != previous_point[1]:
                        issue("NON_MANHATTAN_ROUTE_SEGMENT", net=row["name"], start=previous_point, end=point)
                    previous_point = point
                    junction_points[decoder.getJunctionId()] = point
                if opcode in (odb.dbWireDecoder.VIA, odb.dbWireDecoder.TECH_VIA) and previous_point is not None:
                    junction_points[decoder.getJunctionId()] = previous_point
                if previous_point is not None:
                    native_point = previous_point
                if opcode == odb.dbWireDecoder.RECT:
                    if rect_cursor >= len(rect_indices):
                        raise ValueError("unbound RECT opcode or position")
                    index = rect_indices[rect_cursor]
                    rect_cursor += 1
                    if index + 3 >= wire.length() or any(wire.getOpcode(index + offset) & 0x1F != 11 for offset in (1, 2, 3)):
                        raise ValueError("unsupported native RECT operand encoding")
                    delta = [wire.getData(index + offset) for offset in range(4)]
                    bounds = [delta[0] + native_point[0], delta[1] + native_point[1], delta[2] + native_point[0], delta[3] + native_point[1]]
                    add_shape(row["name"], decoder.getLayer(), bounds, "route", source="wire-rect:%s:%d" % (row["name"], index))
                    counts["route_patch_shapes"] += 1
                    counts["wire_shapes"] += 1
                if opcode not in supported:
                    issue("UNSUPPORTED_WIRE_OPCODE", net=row["name"], opcode=int(opcode))
            if rect_cursor != len(rect_indices):
                raise ValueError("native/raw RECT coverage mismatch")
            iterator = odb.dbWirePathItr()
            iterator.begin(wire)
            path, item = odb.dbWirePath(), odb.dbWirePathShape()
            while iterator.getNextPath(path):
                counts["wire_paths"] += 1
                if path.is_short:
                                                                               
                    counts["declared_short_links_ignored"] += 1
                while iterator.getNextShape(item):
                    counts["wire_shapes"] += 1
                    shape = item.shape
                    source = "wire:%s:%d" % (row["name"], counts["wire_shapes"])
                    if shape.isVia():
                        add_via(row["name"], shape.getTechVia() or shape.getVia(), shape.getViaXY(), source)
                    elif shape.isSegment():
                        add_shape(row["name"], shape.getTechLayer(), _box(shape), "route", source=source)
                    else:
                        issue("UNKNOWN_WIRE_SHAPE", source=source, shape_type=int(shape.getType()))
        for swire in net.getSWires():
            counts["special_wires"] += 1
            for box in swire.getWires():
                counts["special_boxes"] += 1
                source = "special:%s:%d" % (row["name"], counts["special_boxes"])
                if box.isVia():
                    add_via(row["name"], box.getTechVia() or box.getBlockVia(), box.getViaXY(), source)
                elif box.getDirection() == odb.dbSBox.OCTILINEAR:
                    issue("UNSUPPORTED_OCTILINEAR_SPECIAL_WIRE", source=source)
                else:
                    add_shape(row["name"], box.getTechLayer(), _box(box), "special", source=source)

    for inst in block.getInsts():
        counts["instances"] += 1
        actual = inst.getMaster()
        master = masters.get(actual.getName())
        if not master or not master.isCore() or inst.isHierarchical() or not inst.isPlaced():
            issue("UNKNOWN_MACRO_OR_UNPLACED_INSTANCE", instance=inst.getName(), master=actual.getName())
            continue
        if str(actual.getType()) != str(master.getType()):
            issue("MASTER_TYPE_MISMATCH", instance=inst.getName(), master=actual.getName(), actual=str(actual.getType()), trusted=str(master.getType()))
        if (master.getWidth(), master.getHeight(), master.getOrigin()) != (actual.getWidth(), actual.getHeight(), actual.getOrigin()):
            issue("MASTER_FOOTPRINT_MISMATCH", instance=inst.getName(), master=actual.getName())
        terms = {term.getMTerm().getName(): term for term in inst.getITerms()}
        trusted_terms = {term.getName(): term for term in master.getMTerms()}
        if set(terms) != set(trusted_terms):
            issue("MASTER_TERMINAL_MEMBERSHIP_MISMATCH", instance=inst.getName())
        for name, terminal in trusted_terms.items():
            counts["iterms"] += 1
            ident = "iterm:%s/%s" % (inst.getName(), name)
            iterm = terms.get(name)
            if iterm is None:
                continue
            declared = str(terminal.getSigType())
            net = iterm.getNet()
            if net:
                row = net_row(net)
            else:
                if str(terminal.getIoType()) in ("INPUT", "INOUT") and declared not in ("POWER", "GROUND"):
                    issue("UNCONNECTED_REQUIRED_SIGNAL_TERMINAL", endpoint=ident, io_type=str(terminal.getIoType()))
                ncname = "__UNCONNECTED__:%s" % ident
                row = {"name": ncname, "role": declared if declared in ("POWER", "GROUND") else "UNCONNECTED", "endpoints": []}
                if ncname in net_rows:
                    raise ValueError("reserved unconnected name collision")
                net_rows[ncname] = row
                if declared in ("POWER", "GROUND"):
                    result["logical_violations"].append({"code": "UNCONNECTED_PG_TERMINAL", "net": ncname, "endpoint": ident})
            if declared in ("POWER", "GROUND") and net and (row["role"] != declared or row["name"] not in (power_nets if declared == "POWER" else ground_nets)):
                issue("WRONG_SUPPLY_BINDING", endpoint=ident, net=row["name"], declared=declared)
            row["endpoints"].append(ident)
            endpoint_row = {"id": ident, "net": row["name"], "kind": "iterm", "trusted_internal": True, "instance": inst.getName(), "master": master.getName(), "terminal": name, "io_type": str(terminal.getIoType()), "verification": "metal"}
            result["endpoints"].append(endpoint_row)
            expected_boxes = []
            for pin in terminal.getMPins():
                if pin.getPolygonGeometry():
                    issue("UNSUPPORTED_LEF_PIN_POLYGON", endpoint=ident)
                for shape in pin.getGeometry():
                    if shape.isVia():
                        issue("UNSUPPORTED_LEF_PIN_VIA", endpoint=ident)
                        continue
                    bounds = transform_box(_box(shape), str(inst.getOrient()), inst.getTransform().getOffset())
                    layer = shape.getTechLayer()
                    if layer:
                        expected_boxes.append((layer.getName(), *bounds))
                    add_shape(row["name"], layer, bounds, "pin", endpoint=ident, source="trusted-lef:%s/%s" % (master.getName(), name))
            actual_boxes = sorted((layer.getName(), *_box(rect)) for layer, rect in iterm.getGeometries())
            if sorted(expected_boxes) != actual_boxes:
                issue("ODB_PIN_GEOMETRY_DIFFERS_FROM_TRUSTED_LEF", endpoint=ident)
            if expected_boxes and all(layers.get(box[0], {}).get("kind") == "WELL" for box in expected_boxes):
                if declared not in ("POWER", "GROUND"):
                    issue("UNSUPPORTED_WELL_ONLY_SIGNAL_PIN", endpoint=ident)
                endpoint_row["verification"] = "device_lvs"
                counts["body_terminals_delegated_to_device_lvs"] += 1
    for bterm in block.getBTerms():
        counts["bterms"] += 1
        if not bterm.getNet():
            issue("UNCONNECTED_BLOCK_TERMINAL", endpoint=bterm.getName())
            continue
        row = net_row(bterm.getNet())
        ident = "bterm:" + bterm.getName()
        io_type = str(bterm.getIoType())
        if io_type not in ("INPUT", "OUTPUT", "INOUT"):
            issue("UNSUPPORTED_BLOCK_TERMINAL_DIRECTION", endpoint=ident, io_type=io_type)
        row["endpoints"].append(ident)
        result["endpoints"].append({"id": ident, "name": bterm.getName(), "net": row["name"], "io_type": io_type, "kind": "bterm", "trusted_internal": False})
        for pin in bterm.getBPins():
            if str(pin.getPlacementStatus()) not in ("PLACED", "FIRM", "LOCKED", "COVER"):
                issue("UNPLACED_BLOCK_PIN", endpoint=ident)
            for box in pin.getBoxes():
                if box.isVia():
                    issue("UNSUPPORTED_BLOCK_PIN_VIA", endpoint=ident)
                    continue
                add_shape(row["name"], box.getTechLayer(), _box(box), "pin", endpoint=ident, source=ident)
    result["nets"] = list(net_rows.values())
    counts.update({"nets": len(result["nets"]), "endpoints": len(result["endpoints"]), "shapes": len(result["shapes"])})
    result["inventory"] = dict(counts)
    result["complete"] = not result["unsupported"]
    if source_sha != _sha(odb_path) or any(record["sha256"] != _sha(record["path"]) for record in lef_hashes):
        issue("INPUT_CHANGED_DURING_EXPORT")
        result["complete"] = False
    return result


def main():
    target = Path(os.environ["IC_ATLAS_CONNECTIVITY_GEOMETRY"])
    try:
        result = export_geometry(os.environ["IC_ATLAS_ODB"], _list_env("IC_ATLAS_TRUSTED_LEFS"), _list_env("IC_ATLAS_POWER_NETS"), _list_env("IC_ATLAS_GROUND_NETS"))
    except Exception as exc:
        result = {"schema_version": 1, "complete": False, "unsupported": [{"code": "EXPORT_EXCEPTION", "exception": type(exc).__name__, "message": str(exc)}]}
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("IC_ATLAS_CONNECTIVITY_EXPORT_COMPLETE=%d" % bool(result["complete"]))
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
