"""Extract external metal connectivity with KLayout and compare ODB terminals.

Standard-cell interiors are opaque trusted LEF abstractions. Only shapes of the
same trusted cell terminal may be joined without external metal. This is not
transistor-level LVS and does not infer connectivity from ODB wire flags.
"""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import sys


class GeometryError(ValueError):
    pass


def _require(value, message):
    if not value:
        raise GeometryError(message)


def _name(value):
    return isinstance(value, str) and bool(value) and "\x00" not in value


def validate_geometry(data):
    _require(isinstance(data, dict), "geometry must be an object")
    _require(type(data.get("schema_version")) is int and data["schema_version"] == 1, "unsupported geometry schema")
    _require(data.get("complete") is True and data.get("unsupported") == [], "export is incomplete or contains unsupported geometry")
    _require(type(data.get("dbu_per_micron")) is int and data["dbu_per_micron"] > 0, "invalid database units")
    for key in ("layers", "nets", "endpoints", "shapes"):
        _require(isinstance(data.get(key), list), "missing list: " + key)
    layers, nets, endpoints = {}, {}, {}
    for layer in data["layers"]:
        _require(isinstance(layer, dict) and _name(layer.get("name")), "invalid layer")
        name = layer["name"]
        _require(name not in layers and layer.get("kind") in ("ROUTING", "CUT", "WELL"), "duplicate or unsupported layer: " + name)
        _require(layer.get("kind") != "WELL" or name in ("nwell", "pwell"), "unknown well layer: " + name)
        layers[name] = layer
    _require(bool(layers), "empty layer inventory")
    for name, layer in layers.items():
        if layer["kind"] == "CUT":
            adjacent = layer.get("connects")
            _require(isinstance(adjacent, list) and len(adjacent) == 2 and len(set(adjacent)) == 2, "invalid cut adjacency: " + name)
            _require(all(x in layers and layers[x]["kind"] == "ROUTING" for x in adjacent), "unknown cut adjacency: " + name)
    for net in data["nets"]:
        _require(isinstance(net, dict) and _name(net.get("name")), "invalid net")
        name = net["name"]
        _require(name not in nets and net.get("role") in ("SIGNAL", "CLOCK", "POWER", "GROUND", "UNCONNECTED"), "duplicate or unsupported net: " + name)
        _require(isinstance(net.get("endpoints"), list) and len(net["endpoints"]) == len(set(net["endpoints"])), "invalid net endpoint membership: " + name)
        nets[name] = net
    _require(bool(nets), "empty expected net inventory")
    endpoint_by_net = defaultdict(set)
    for endpoint in data["endpoints"]:
        _require(isinstance(endpoint, dict) and _name(endpoint.get("id")), "invalid endpoint")
        name = endpoint["id"]
        _require(name not in endpoints and endpoint.get("net") in nets, "duplicate endpoint or unknown net: " + name)
        _require(endpoint.get("kind") in ("iterm", "bterm"), "unknown endpoint kind: " + name)
        _require(type(endpoint.get("trusted_internal")) is bool, "missing terminal abstraction declaration: " + name)
        _require(not endpoint["trusted_internal"] or endpoint["kind"] == "iterm", "only trusted cell terminals may have internal links")
        _require(endpoint.get("verification", "metal") in ("metal", "device_lvs"), "unknown endpoint verification domain")
        if endpoint.get("verification") == "device_lvs":
            _require(endpoint["trusted_internal"] and nets[endpoint["net"]]["role"] in ("POWER", "GROUND"), "only trusted body supply terminals may be delegated")
        endpoints[name] = endpoint
        endpoint_by_net[endpoint["net"]].add(name)
        if nets[endpoint["net"]]["role"] == "UNCONNECTED":
            _require(endpoint.get("io_type") == "OUTPUT", "unconnected input or inout terminal: " + name)
    _require(bool(endpoints), "empty endpoint inventory")
    for name, net in nets.items():
        actual = endpoint_by_net[name]
        _require(actual == set(net["endpoints"]), "net endpoint membership mismatch: " + name)
    shape_ids = set()
    endpoint_shapes = Counter()
    metal_endpoint_shapes = Counter()
    for shape in data["shapes"]:
        _require(isinstance(shape, dict) and _name(shape.get("id")), "invalid shape")
        ident = shape["id"]
        _require(ident not in shape_ids, "duplicate shape id: " + ident)
        shape_ids.add(ident)
        _require(shape.get("layer") in layers and shape.get("net") in nets, "shape has unknown layer or net: " + ident)
        _require(shape.get("kind") in ("route", "via", "special", "pin"), "unsupported shape kind: " + ident)
        box = shape.get("box")
        _require(isinstance(box, list) and len(box) == 4 and all(type(x) is int for x in box), "unsupported or invalid shape geometry: " + ident)
        _require(box[0] < box[2] and box[1] < box[3], "empty or inverted shape: " + ident)
        endpoint = shape.get("endpoint")
        if shape["kind"] == "pin":
            _require(endpoint in endpoints and endpoints[endpoint]["net"] == shape["net"], "pin/endpoint mismatch: " + ident)
            _require(layers[shape["layer"]]["kind"] != "CUT" or endpoints[endpoint]["trusted_internal"], "untrusted block pin on cut layer: " + ident)
            endpoint_shapes[endpoint] += 1
            if layers[shape["layer"]]["kind"] != "WELL":
                metal_endpoint_shapes[endpoint] += 1
        else:
            _require(endpoint is None, "non-pin shape names endpoint: " + ident)
        if layers[shape["layer"]]["kind"] == "WELL":
            _require(shape["kind"] == "pin" and endpoints[endpoint]["trusted_internal"] and nets[shape["net"]]["role"] in ("POWER", "GROUND"), "only trusted PG body pins may delegate well geometry")
    _require(bool(shape_ids), "empty physical shape inventory")
    _require(set(endpoint_shapes) == set(endpoints), "one or more expected terminals have no physical pin geometry")
    for name, endpoint in endpoints.items():
        delegated = endpoint.get("verification") == "device_lvs"
        _require(delegated == (metal_endpoint_shapes[name] == 0), "endpoint verification does not match its actual LEF layer domain: " + name)
    inventory = data.get("inventory")
    _require(isinstance(inventory, dict), "missing export coverage inventory")
    for key, count in (("nets", len(nets)), ("endpoints", len(endpoints)), ("shapes", len(shape_ids))):
        _require(type(inventory.get(key)) is int and inventory[key] == count, "export inventory mismatch: " + key)
    _require(data.get("trust_model") == "trusted_lef_standard_cell_terminals", "unknown cell abstraction")
    logical = data.get("logical_violations", [])
    _require(isinstance(logical, list), "invalid logical violations")
    for violation in logical:
        _require(isinstance(violation, dict) and violation.get("code") == "UNCONNECTED_PG_TERMINAL" and violation.get("endpoint") in endpoints and violation.get("net") == endpoints[violation["endpoint"]]["net"] and nets[violation["net"]]["role"] in ("POWER", "GROUND"), "invalid PG logical violation")
    return layers, nets, endpoints


class _Components:
    def __init__(self):
        self.parent = {}

    def find(self, ident):
        self.parent.setdefault(ident, ident)
        root = ident
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[ident] != ident:
            previous = ident
            ident = self.parent[ident]
            self.parent[previous] = root
        return root

    def join(self, left, right):
        left, right = self.find(left), self.find(right)
        if left != right:
            self.parent[max(left, right)] = min(left, right)


def _has_positive_overlap(shapes, box):
    for shape in shapes.each_overlapping(box):
        other = shape.box
        if (other.left < box.right and box.left < other.right
                and other.bottom < box.top and box.bottom < other.top):
            return True
    return False


def analyze_geometry(data, geometry_sha256=""):
    layers, nets, endpoints = validate_geometry(data)
    try:
        import pya
    except ImportError:
        import klayout.db as pya

    physical_shapes = [shape for shape in data["shapes"] if layers[shape["layer"]]["kind"] != "WELL"]
    regions = {name: pya.Region() for name, layer in layers.items() if layer["kind"] != "WELL"}
    contact_layout = pya.Layout()
    contact_cell = contact_layout.create_cell("CONTACT_SPATIAL_INDEX")
    contact_shapes = {name: contact_cell.shapes(contact_layout.layer(index, 0))
                      for index, (name, layer) in enumerate(layers.items())
                      if layer["kind"] == "ROUTING"}
    for shape in physical_shapes:
        regions[shape["layer"]].insert(pya.Box(*shape["box"]))
        if shape["layer"] in contact_shapes:
            contact_shapes[shape["layer"]].insert(pya.Box(*shape["box"]))
    extraction = pya.LayoutToNetlist("IC_ATLAS_EXTERNAL_METAL", 1.0 / data["dbu_per_micron"])
    for name, region in regions.items():
        extraction.register(region, name)
        extraction.connect(region)
    for name, layer in layers.items():
        if layer["kind"] == "CUT":
            for neighbor in layer["connects"]:
                extraction.connect(regions[name], regions[neighbor])
    extraction.extract_netlist()

    violations = list(data.get("logical_violations", []))
    shape_clusters = {}
    terminal_clusters = defaultdict(set)
    components = _Components()
    for shape in physical_shapes:
        box = pya.Box(*shape["box"])
        physical = extraction.probe_net(regions[shape["layer"]], box.center())
        _require(physical is not None, "KLayout could not bind exported shape: " + shape["id"])
        cluster = physical.cluster_id
        components.find(cluster)
        shape_clusters[shape["id"]] = cluster
        if shape["kind"] == "pin":
            terminal_clusters[shape["endpoint"]].add(cluster)
        if layers[shape["layer"]]["kind"] == "CUT":
            for neighbor in layers[shape["layer"]]["connects"]:
                if not _has_positive_overlap(contact_shapes[neighbor], box):
                    violations.append({"code": "DANGLING_CUT", "shape": shape["id"], "net": shape["net"], "missing_contact_layer": neighbor})
    physical_cluster_count = len(components.parent)
    for name, clusters in terminal_clusters.items():
        if endpoints[name]["trusted_internal"]:
            ordered = sorted(clusters)
            for cluster in ordered[1:]:
                components.join(ordered[0], cluster)

    owners = defaultdict(set)
    net_clusters = defaultdict(set)
    conductive_clusters = set()
    for shape in physical_shapes:
        cluster = components.find(shape_clusters[shape["id"]])
        owners[cluster].add(shape["net"])
        net_clusters[shape["net"]].add(cluster)
        if shape["kind"] != "pin":
            conductive_clusters.add(cluster)
    for cluster, names in sorted(owners.items()):
        if len(names) > 1:
            violations.append({"code": "CROSS_NET_SHORT", "component": cluster, "nets": sorted(names)})
    for name, net in nets.items():
        clusters = net_clusters[name]
        if len(clusters) > 1:
            violations.append({"code": "OPEN_NET", "net": name, "components": sorted(clusters), "endpoints": net["endpoints"]})
        if not net["endpoints"] and clusters:
            violations.append({"code": "FLOATING_METAL", "net": name, "components": sorted(clusters)})
        if net["role"] in ("POWER", "GROUND"):
            for endpoint in net["endpoints"]:
                if endpoints[endpoint].get("verification") == "device_lvs":
                    continue
                roots = {components.find(c) for c in terminal_clusters[endpoint]}
                if not roots & conductive_clusters:
                    violations.append({"code": "UNCOVERED_PG_TERMINAL", "net": name, "endpoint": endpoint})
    roles = {net["role"] for net in nets.values()}
    if not {"POWER", "GROUND"} <= roles:
        violations.append({"code": "MISSING_PG_NETWORK", "present_roles": sorted(roles)})

    def touches(violation, selected):
        if violation["code"] == "MISSING_PG_NETWORK":
            return bool({"POWER", "GROUND"} & selected)
        names = violation.get("nets", [violation.get("net")])
        return any(nets[name]["role"] in selected for name in names if name in nets)

    signal_ok = not any(touches(v, {"SIGNAL", "CLOCK", "UNCONNECTED"}) for v in violations)
    pg_ok = not any(touches(v, {"POWER", "GROUND"}) for v in violations)
    counts = dict(data["inventory"])
    delegated = [name for name, endpoint in endpoints.items() if endpoint.get("verification") == "device_lvs"]
    body_terminals = sorted({shape["endpoint"] for shape in data["shapes"] if layers[shape["layer"]]["kind"] == "WELL"})
    counts["metal_shapes_analyzed"] = len(physical_shapes)
    counts["well_pin_shapes_delegated"] = len(data["shapes"]) - len(physical_shapes)
    counts["body_terminals_delegated_to_device_lvs"] = len(delegated)
    counts.update({"physical_components": physical_cluster_count, "components_after_trusted_terminal_links": len(owners), "violations": len(violations), "signal_nets": sum(n["role"] in ("SIGNAL", "CLOCK") for n in nets.values()), "pg_nets": sum(n["role"] in ("POWER", "GROUND") for n in nets.values())})
    return {"schema_version": 1, "passed": not violations, "complete": True, "checks": {"signal_connectivity": signal_ok, "pg_metal_connectivity": pg_ok}, "counts": counts, "violations": violations, "geometry_sha256": geometry_sha256, "engine": "KLayout LayoutToNetlist", "trust_model": data["trust_model"], "scope": "External route/via/special-wire metal and trusted LEF routing terminals. Body-well connectivity requires independent device LVS.", "delegated_checks": {"device_lvs_body_connectivity": {"required": bool(body_terminals), "endpoints": body_terminals, "well_only_endpoints": delegated, "proved_by_this_module": False}}, "net_components": {name: sorted(net_clusters[name]) for name in nets}, "endpoint_components": {name: sorted({components.find(c) for c in clusters}) for name, clusters in terminal_clusters.items()}}


def run(geometry, output):
    raw = Path(geometry).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    try:
        result = analyze_geometry(json.loads(raw), digest)
    except Exception as exc:
        result = {"schema_version": 1, "passed": False, "complete": False, "checks": {"signal_connectivity": False, "pg_metal_connectivity": False}, "counts": {}, "violations": [{"code": "INCOMPLETE_GEOMETRY_ANALYSIS", "message": str(exc), "exception": type(exc).__name__}], "geometry_sha256": digest}
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    return 0 if result["passed"] and result["complete"] else 1


def main():
                                                                                
    if "geometry" in globals() and "output" in globals():
        return run(globals()["geometry"], globals()["output"])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--geometry", required=True)
    parser.add_argument("--output", required=True, help="result JSON file")
    args = parser.parse_args()
    return run(args.geometry, args.output)


if __name__ == "__main__":
    sys.exit(main())
