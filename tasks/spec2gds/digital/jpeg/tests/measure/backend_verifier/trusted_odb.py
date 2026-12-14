"""Compare submitted technology and cell antenna metadata with trusted LEFs.

Run with OpenROAD's Python interpreter. Tech rules use OpenDB's canonical LEF
writer because its Python bindings omit several antenna PWL getters. Cell pin
antenna data use the complete LEF pin-model fields exposed by OpenDB.
"""

import hashlib
import json
import math
import os
from pathlib import Path
import re
import sys


TOKEN = re.compile(r'\s+|#[^\n]*|"(?:[^"\\\r\n]|\\.)*"|[();]|[^\s();"#]+')
PIN_FIELDS = ("getPartialMetalArea", "getPartialMetalSideArea", "getPartialCutArea", "getDiffArea")
MODEL_FIELDS = ("getGateArea", "getMaxAreaCAR", "getMaxSideAreaCAR", "getMaxCutCAR")
RC_FIELDS = frozenset(("RESISTANCE", "CAPACITANCE", "EDGECAPACITANCE"))


def digest(path):
    result = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def fingerprint(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                    allow_nan=False).encode()).hexdigest()


def _statements(text):
    """Parse canonical LEF statements, retaining quoted values and PWL tokens."""
    statements, current = [], []
    offset = depth = 0
    for token in TOKEN.finditer(text):
        if token.start() != offset:
            raise ValueError("unrecognized canonical LEF token")
        offset = token.end()
        value = token.group()
        if value.isspace() or value.startswith("#"):
            continue
        if value == "(":
            depth += 1
        elif value == ")":
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced canonical LEF parentheses")
        if value == ";":
            if depth or not current:
                raise ValueError("invalid canonical LEF statement")
            statements.append(current)
            current = []
        else:
            current.append(value)
    if offset != len(text) or depth or current:
        raise ValueError("incomplete canonical LEF statement")
    return statements


def canonical_layers(text, expected_names):
    """Read complete top-level layer blocks from OpenDB's canonical writer."""
    layers = {}
    current = None
    body = []
    for line in text.splitlines(keepends=True):
        if line.startswith("LAYER "):
            match = re.fullmatch(r"LAYER ([^\s]+)\s*", line)
            if not match or current is not None:
                raise ValueError("invalid canonical LEF layer header")
            current = match[1]
            if current in layers:
                raise ValueError("duplicate canonical LEF layer")
            body = []
        elif current is not None and line.startswith("END "):
            if line.strip() != "END " + current:
                raise ValueError("canonical LEF layer terminator mismatch")
                                                                                
                                                                            
            layers[current] = [statement for statement in _statements("".join(body))
                               if statement[0] not in RC_FIELDS]
            current = None
        elif current is not None:
            body.append(line)
        elif re.match(r"\s*ANTENNA", line):
            raise ValueError("antenna rule outside a technology layer")
    if current is not None or set(layers) != set(expected_names):
        raise ValueError("incomplete canonical LEF layer coverage")
    return layers


def _entries(entries):
    result = []
    for entry in entries:
        if not isinstance(entry, (list, tuple)) or len(entry) != 2:
            raise ValueError("unsupported antenna area entry")
        value, layer = entry
        if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
            raise ValueError("invalid antenna area value")
        name = None if layer is None else layer.getName()
        if name is not None and (not isinstance(name, str) or not name):
            raise ValueError("invalid antenna area layer")
        result.append([value, name])
    return sorted(result, key=lambda item: (item[1] or "", item[0]))


def master_record(master):
    pins = {}
    for term in master.getMTerms():
        name = term.getName()
        if name in pins:
            raise ValueError("duplicate master terminal")
        pin = {"signal_type": str(term.getSigType()), "io_type": str(term.getIoType())}
        for field in PIN_FIELDS:
            pin[field] = _entries(getattr(term, field)())
        for oxide, has_name, get_name in (
                ("oxide1", "hasDefaultAntennaModel", "getDefaultAntennaModel"),
                ("oxide2", "hasOxide2AntennaModel", "getOxide2AntennaModel")):
            present = getattr(term, has_name)()
            if type(present) is not bool:
                raise ValueError("invalid antenna model presence")
            if not present:
                pin[oxide] = None
                continue
            model = getattr(term, get_name)()
            if model is None:
                raise ValueError("missing declared antenna model")
            pin[oxide] = {field: _entries(getattr(model, field)()) for field in MODEL_FIELDS}
        pins[name] = pin
    return {"type": str(master.getType()), "pins": pins}


def compare_metadata(expected, actual):
    differences = []
    for group in ("layers", "masters"):
        expected_rows, actual_rows = expected[group], actual[group]
        for name in sorted(set(expected_rows) | set(actual_rows)):
            if name not in expected_rows:
                differences.append({"group": group, "name": name, "reason": "untrusted_entry"})
            elif name not in actual_rows:
                differences.append({"group": group, "name": name, "reason": "missing_entry"})
            elif expected_rows[name] != actual_rows[name]:
                differences.append({"group": group, "name": name, "reason": "metadata_mismatch",
                                    "expected_sha256": fingerprint(expected_rows[name]),
                                    "actual_sha256": fingerprint(actual_rows[name])})
    if expected["dbu_per_micron"] != actual["dbu_per_micron"]:
        differences.append({"group": "technology", "reason": "database_units_mismatch"})
    return differences


def _master_index(db):
    result = {}
    for lib in db.getLibs():
        for master in lib.getMasters():
            name = master.getName()
            if name in result:
                raise ValueError("ambiguous database master: " + name)
            result[name] = master
    return result


def wire_mismatches(record):
    differences = []
    live = {int(kind): {int(term): net for term, net in terms.items()}
            for kind, terms in record["terminals"].items()}
    if set(live) != {9, 10}:
        raise ValueError("incomplete wire terminal tables")
    for wire in record["wires"]:
        if len(wire["opcodes"]) != len(wire["data"]):
            raise ValueError("wire opcode/data length differs")
        for index, (opcode, terminal) in enumerate(zip(wire["opcodes"], wire["data"])):
            kind = opcode & 0x1f
            if kind not in live:
                continue
            if terminal not in live[kind] or live[kind][terminal] != wire["net_id"]:
                differences.append({"group": "routing", "name": wire["net"],
                    "reason": "missing_terminal" if terminal not in live[kind] else "terminal_net_mismatch",
                    "index": index, "terminal_kind": kind, "terminal_id": terminal})
    return differences


def wire_record(block):
                                                                                 
    record = {"terminals": {
        "9": {str(term.getId()): term.getNet().getId() if term.getNet() else None
              for inst in block.getInsts() for term in inst.getITerms()},
        "10": {str(term.getId()): term.getNet().getId() if term.getNet() else None
               for term in block.getBTerms()}}, "wires": []}
    for net in block.getNets():
        wire = net.getWire()
        if wire:
            record["wires"].append({"net": net.getName(), "net_id": net.getId(),
                "opcodes": [wire.getOpcode(i) for i in range(wire.length())],
                "data": [wire.getData(i) for i in range(wire.length())]})
    return record


def validate_odb(odb_path, trusted_lefs, work):
    import odb

    odb_path = Path(odb_path).resolve(strict=True)
    trusted_lefs = [Path(path).resolve(strict=True) for path in trusted_lefs]
    if not trusted_lefs or len(trusted_lefs) != len(set(trusted_lefs)):
        raise ValueError("trusted LEFs must be nonempty and unique")
    source_hash = digest(odb_path)
    lef_records = [{"path": str(path), "sha256": digest(path)} for path in trusted_lefs]
    work = Path(work)
    work.mkdir(parents=True, exist_ok=False)
    reference = odb.dbDatabase.create()
    for path in trusted_lefs:
        if not odb.read_lef(reference, str(path)):
            raise ValueError("trusted LEF reader failed")
    candidate = odb.dbDatabase.create()
    if not odb.read_db(candidate, str(odb_path)):
        raise ValueError("ODB reader failed")
    if not reference.getTech() or not candidate.getTech() or not candidate.getChip() or not candidate.getChip().getBlock():
        raise ValueError("missing database technology or design")
    block = candidate.getChip().getBlock()
    used = {inst.getMaster().getName() for inst in block.getInsts()}
    if not used:
        raise ValueError("design has no instantiated masters")
    schemas = []
    artifacts = []
    for label, db in (("expected", reference), ("actual", candidate)):
        tech_path = work / (label + ".tech.lef")
        if not odb.write_tech_lef(db.getTech(), str(tech_path)):
            raise ValueError("technology LEF serialization failed")
        layers = list(db.getTech().getLayers())
        names = [layer.getName() for layer in layers]
        if not names or len(names) != len(set(names)):
            raise ValueError("empty or duplicate technology layers")
        masters = _master_index(db)
        schema = {"dbu_per_micron": db.getTech().getDbUnitsPerMicron(),
                  "layers": canonical_layers(tech_path.read_text(), names),
                  "masters": {name: master_record(masters[name]) for name in sorted(used) if name in masters}}
        schema_path = work / (label + ".metadata.json")
        with schema_path.open("x") as stream:
            json.dump(schema, stream, sort_keys=True, indent=2, allow_nan=False)
            stream.write("\n")
        schemas.append(schema)
        artifacts.extend({"path": str(path), "sha256": digest(path)} for path in (tech_path, schema_path))
    wiring = wire_record(block)
    wire_path = work / "wire_references.json"
    wire_path.write_text(json.dumps(wiring, sort_keys=True) + "\n")
    artifacts.append({"path": str(wire_path), "sha256": digest(wire_path)})
    wire_errors = wire_mismatches(wiring)
    differences = compare_metadata(*schemas) + wire_errors
    if source_hash != digest(odb_path) or any(digest(row["path"]) != row["sha256"] for row in lef_records):
        raise ValueError("input changed during metadata verification")
    return {"schema_version": 1, "complete": True, "passed": not differences,
            "checks": {"trusted_odb_metadata": not differences}, "top": block.getName(),
            "odb_sha256": source_hash, "trusted_lefs": lef_records,
            "expected_metadata_sha256": fingerprint(schemas[0]),
            "actual_metadata_sha256": fingerprint(schemas[1]),
            "counts": {"layers": len(schemas[0]["layers"]), "used_masters": len(used),
                       "used_master_pins": sum(len(row["pins"]) for row in schemas[1]["masters"].values())},
            "mismatches": differences, "wire_integrity": not wire_errors,
            "errors": [], "artifacts": artifacts,
            "excluded_layer_fields": sorted(RC_FIELDS),
            "scope": "Canonical technology layer statements except explicit RC fields; complete antenna area/model fields of every used master terminal"}


def main():
    output = Path(os.environ["IC_ATLAS_TRUSTED_ODB_REPORT"])
    result = {"schema_version": 1, "complete": False, "passed": False,
              "checks": {"trusted_odb_metadata": False}, "mismatches": [], "errors": []}
    try:
        lefs = json.loads(os.environ["IC_ATLAS_TRUSTED_LEFS"])
        if not isinstance(lefs, list) or any(not isinstance(path, str) or not path for path in lefs):
            raise ValueError("trusted LEFs must be a JSON array of paths")
        result = validate_odb(os.environ["IC_ATLAS_ODB"], lefs,
                              output.parent / (output.stem + "_work"))
    except Exception as exc:
        result["errors"].append(type(exc).__name__ + ": " + str(exc))
    with output.open("x") as stream:
        json.dump(result, stream, sort_keys=True, indent=2, allow_nan=False)
        stream.write("\n")
    print("IC_ATLAS_TRUSTED_ODB_DONE=1")
    return 0 if result["passed"] and result["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
