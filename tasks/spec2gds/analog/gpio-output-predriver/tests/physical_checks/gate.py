"""GDS physical legality and native port qualification for an open topology.

Only layout.gds and the independently specified ports are inputs. Device count,
device dimensions and circuit topology are left to the submitted design.
"""
from __future__ import annotations

from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

from .verify_physical_ports import read_ports
from .physical_input_guard import (InputContractRejected, PhysicalToolError,
    check_gds_input, completed_port_rejection, run_full_drc,
    GUARD_AUDIT_FILENAMES, export_guard_audit)

TOOLS = Path(__file__).resolve().parent
NATIVE_TIMEOUT = 900
GUARD_INPUTS = ("port_before.mag", "port_check.mag", "port_bare.mag", "required_ports.txt",
                "port_queries.tsv", "port_types.tsv", "port_labeled.ext", "port_bare.ext")


class PhysicalRejected(ValueError):
    """The candidate did not complete the physical legality checks."""


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def declared_ports(path=None):
    path = Path(path) if path is not None else TOOLS / "tb" / "ports.txt"
    ports = read_ports(path)
    if len({name.casefold() for name in ports}) != len(ports):
        raise RuntimeError("Port specification is ambiguous in case-insensitive SPICE")
    return path, ports


def gds_geometry(path, *, top_name="layout"):
    """Validate the exported top and report its actual bounding-box area."""
    import klayout.db as kdb
    layout = kdb.Layout()
    try:
        layout.read(str(path))
        tops = layout.top_cells()
        if len(tops) != 1 or top_name is not None and tops[0].name != top_name:
            raise PhysicalRejected("GDS must contain exactly one top-level cell" +
                                   (" named " + top_name if top_name is not None else ""))
        box = tops[0].dbbox()
        area = box.width() * box.height()
        if not math.isfinite(area) or area <= 0:
            raise PhysicalRejected("GDS has an empty or invalid bounding box")
        return area
    except PhysicalRejected:
        raise
    except Exception as error:
        raise PhysicalRejected("GDS could not be read: " + str(error)) from error


def extracted_ports(text, cell="layout_f"):
    logical = re.sub(r"\n[ \t]*\+[ \t]*", " ", text)
    rows = re.findall(r"^[ \t]*\.subckt[ \t]+" + re.escape(cell) + r"[ \t]+([^\n]+)$",
                      logical, re.M | re.I)
    if len(rows) != 1:
        raise PhysicalRejected("Native extraction must export one explicit top subcircuit")
    ports = rows[0].split("$", 1)[0].split()
    if not ports or len({name.casefold() for name in ports}) != len(ports) or any("=" in name for name in ports):
        raise PhysicalRejected("Native extraction has empty, aliased or parameterized top ports")
    return ports


def port_alias_groups(path, ports):
    """Read physical same-net aliases, without traversing resistor/device paths.

    Magic documents equiv/merge as node identity, not finite conductance:
    https://opencircuitdesign.com/magic/manpages/ext_manpage.html
    """
    parent = {}

    def find(name):
        name = name.casefold()
        parent.setdefault(name, name)
        while parent[name] != name:
            parent[name] = parent[parent[name]]
            name = parent[name]
        return name

    for line in Path(path).read_text().splitlines():
        fields = shlex.split(line)
        if fields and fields[0] in ("equiv", "merge"):
            if len(fields) < 3 or fields[0] == "equiv" and len(fields) != 3:
                raise PhysicalRejected("Malformed native node alias record")
            parent[find(fields[2])] = find(fields[1])
    groups = defaultdict(list)
    for name in ports:
        groups[find(name)].append(name)
    return sorted(sorted(names) for names in groups.values() if len(names) > 1)


def native_interface_mapping(native_ext, extracted_spice, ports, *, cell="layout_f", qualification_file=None):
    """Bind required physical labels to the actual native exported interface.

    Native export can omit a same-net alias. A missing name is covered only
    by an unambiguous exported representative proven by raw equiv/merge.
    Existing exported terminals stay distinct; finite R is never traversed.
    """
    native_ext, extracted_spice = Path(native_ext), Path(extracted_spice)
    if qualification_file is not None:
        qualified = json.loads(Path(qualification_file).read_text())
        if (qualified.get("status") != "pass" or
                qualified.get("inputs", {}).get("labeled_ext", {}).get("sha256") != digest(native_ext)):
            raise PhysicalRejected("Export alias evidence does not match the completed native port guard")
    aliases = port_alias_groups(native_ext, ports)
    exported = extracted_ports(extracted_spice.read_text(), cell)
    declared = {name.casefold(): name for name in ports}
    actual = {name.casefold(): name for name in exported}
    if not set(actual) <= set(declared):
        raise PhysicalRejected("Native export added ports outside the physical interface specification")
    classes = {name.casefold(): {name.casefold()} for name in ports}
    for group in aliases:
        members = {name.casefold() for name in group}
        for name in members:
            classes[name] = members
    mapping = {}
    for name in ports:
        key = name.casefold()
        if key in actual:
            mapping[name] = actual[key]
            continue
        represented = classes[key] & set(actual)
        if len(represented) != 1:
            raise PhysicalRejected("Required physical port has no unique native exported representative: " + name)
        mapping[name] = actual[next(iter(represented))]
    collapsed = defaultdict(list)
    for physical, representative in mapping.items():
        collapsed[representative].append(physical)
    return {"schema": "ams.spec-gds.native-interface-map.v1", "declared_ports": list(ports),
            "exported_ports": exported, "physical_alias_groups": aliases,
            "physical_to_exported": mapping,
            "collapsed_export_groups": [names for names in collapsed.values() if len(names) > 1],
            "native_ext": str(native_ext), "native_ext_sha256": digest(native_ext),
            "extracted_spice": str(extracted_spice), "extracted_spice_sha256": digest(extracted_spice),
            "qualification_sha256": digest(qualification_file) if qualification_file is not None else None,
            "circuit_modified": False, "identity_inference": "raw native equiv/merge only; no resistor/device traversal"}


def port_rules(ports, path=None):
    path = Path(path) if path is not None else TOOLS / "tb" / "port_rules.json"
    rules = json.loads(path.read_text()) if path.is_file() else {}
    keys = ("required_distinct_port_groups", "allowed_alias_groups")
    if set(rules) - {*keys, "schema"}:
        raise RuntimeError("Unknown physical interface rule field")
    known = {name.casefold() for name in ports}
    for key in keys:
        groups = rules.setdefault(key, [])
        if not isinstance(groups, list):
            raise RuntimeError(key + " must be a list of port lists")
        for group in groups:
            if not isinstance(group, list) or len(group) < 2 or not all(isinstance(name, str) for name in group):
                raise RuntimeError(key + " requires port lists of at least two names")
            names = {name.casefold() for name in group}
            if len(names) != len(group) or not names <= known:
                raise RuntimeError(key + " has duplicate or unspecified port names")
    distinct = [{name.casefold() for name in group} for group in rules[keys[0]]]
    allowed = [{name.casefold() for name in group} for group in rules[keys[1]]]
    if any(len(a & b) > 1 for a in distinct for b in allowed):
        raise RuntimeError("Contradictory required-distinct and allowed-alias interface rules")
    return rules, {"path": str(path), "sha256": digest(path) if path.is_file() else None}


def check_port_alias_rules(aliases, rules):
    for group in rules["required_distinct_port_groups"]:
        distinct = {name.casefold() for name in group}
        for alias in aliases:
            conflict = [name for name in alias if name.casefold() in distinct]
            if len(conflict) > 1:
                raise PhysicalRejected("Specified independent ports share a native physical net: " + ", ".join(conflict))


def _run(argv, work, name, record, marker=None):
    began = time.monotonic()
    item = {"argv": list(map(str, argv)), "log": name, "timeout_seconds": NATIVE_TIMEOUT}
    record["native_commands"].append(item)
    try:
        result = subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=NATIVE_TIMEOUT)
    except subprocess.TimeoutExpired as error:
        def text(value):
            return value.decode(errors="replace") if isinstance(value, bytes) else value or ""
        (work / name).write_text(text(error.stdout) + text(error.stderr))
        item.update(returncode=None, timed_out=True, seconds=time.monotonic() - began)
        raise PhysicalToolError(name + ": process timed out; qualification is incomplete") from error
    output = result.stdout + result.stderr
    (work / name).write_text(output)
    item.update(returncode=result.returncode, timed_out=False, seconds=time.monotonic() - began)
    if result.returncode != 0:
        if name == "physical_ports.log" and completed_port_rejection(work, result.returncode):
            raise PhysicalRejected(name + ": native port qualification explicitly rejected the candidate")
        raise PhysicalToolError(name + ": checker process failed")
    if marker is not None and not re.search(r"^" + re.escape(marker) + r"\s*$", output, re.M):
        raise PhysicalToolError(name + ": native completion marker is absent")
    return output


def _magic(script, work, name, rcfile, record, marker):
    (work / name).write_text(script)
    return _run(["magic", "-dnull", "-noconsole", "-rcfile", str(rcfile), name],
                work, name + ".log", record, marker)


def _qualify_ports(work, rcfile, ports_path, ports, record):
    if not (work / "layout_f.mag").is_file():
        raise PhysicalRejected("Native flattened layout_f.mag is missing")
    (work / "required_ports.txt").write_text("\n".join(ports) + "\n")
    _run([sys.executable, "-B", str(TOOLS / "normalize_labels.py"),
          str(work / "layout_f.mag"), str(work / "required_ports.txt")],
         work, "physical_normalize_labels.log", record)
    shutil.copyfile(work / "layout_f.mag", work / "port_check.mag")
    _magic((TOOLS / "physical_ports.tcl").read_text(), work, "physical_port_check.tcl",
           rcfile, record, "PHYSICAL_PORT_CHECK_COMPLETED")
    _run([sys.executable, "-B", str(TOOLS / "verify_physical_ports.py"),
          "--before", str(work / "port_before.mag"), "--after", str(work / "port_check.mag"),
          "--ports", str(work / "required_ports.txt"), "--queries", str(work / "port_queries.tsv"),
          "--bare-mag", str(work / "port_bare.mag"), "--types", str(work / "port_types.tsv"),
          "--labeled-ext", str(work / "port_labeled.ext"), "--bare-ext", str(work / "port_bare.ext"),
          "--output", str(work / "physical_ports.json")],
         work, "physical_ports.log", record)
    result = json.loads((work / "physical_ports.json").read_text())
    if result.get("status") != "pass":
        raise PhysicalRejected("Native physical port guard did not report a pass")
    # Preserve and expose physical aliases; any allowed/forbidden alias policy
    # must be supplied by the independent interface specification.
    aliases = port_alias_groups(work / "port_labeled.ext", ports)
    record.update(physical_port_alias_groups=aliases)
    check_port_alias_rules(aliases, record["port_rules"])
    record.update(physical_ports_passed=True, native_alias_proof={
        "native_ext": str(work / "port_labeled.ext"), "native_ext_sha256": digest(work / "port_labeled.ext"),
        "qualification": str(work / "physical_ports.json"), "qualification_sha256": digest(work / "physical_ports.json")})
    return [f"Physical ports: native attachment and connectivity qualified ({len(ports)} names)",
            "Physical same-net port alias groups: " + json.dumps(aliases)]


def _new_record(ports_path, ports, rules_file=None):
    rules, rules_source = port_rules(ports, rules_file)
    return {"schema": "ams.spec-gds.physical-checks.v1", "status": "started",
            "source_sha256": digest(Path(__file__)), "native_commands": [],
            "ports_source": str(ports_path), "ports_source_sha256": digest(ports_path),
            "required_ports": ports, "physical_ports_passed": False,
            "port_rules": rules, "port_rules_source": rules_source,
            "reference_netlist_used": False, "device_inventory_compared": False}


def _save_record(work, name, record):
    names = (*GUARD_INPUTS, "layout.gds", "layout_f.mag", "layout_f.ext", "layout_f.spice", "physical_ports.json", "physical_interface.json", "physical_input_contract.actual.json",
             "physical_full_drc.actual.json", "physical_full_drc.tcl")
    record["artifact_sha256"] = {name: digest(work / name) for name in names if (work / name).is_file()}
    (work / name).write_text(json.dumps(record, indent=2) + "\n")


def qualify_physical_ports(work, rcfile, ports_file=None, *, rules_file=None):
    """Qualify a disposable, already flattened work/layout_f.mag before PEX.

    This changes label/port metadata on that temporary MAG, never paint. It
    does not perform DRC, run a simulator, or read a target circuit netlist.
    """
    work = Path(work).resolve()
    ports_path, ports = declared_ports(ports_file)
    record = _new_record(ports_path, ports, rules_file)
    try:
        report = _qualify_ports(work, rcfile, ports_path, ports, record)
        record["status"] = "pass"
        return True, report
    except PhysicalToolError as error:
        record.update(status="error", reason=str(error), classification="checker_execution")
        raise
    except PhysicalRejected as error:
        record.update(status="reject", reason=str(error))
        return False, ["FAIL: " + str(error)]
    finally:
        _save_record(work, "physical_port_entry.actual.json", record)


def run_physical_checks(work, rcfile, ports_file=None, *, rules_file=None):
    """Check work/layout.gds against the PDK and the external port contract."""
    work = Path(work).resolve()
    ports_path, ports = declared_ports(ports_file)
    record = _new_record(ports_path, ports, rules_file)
    report = []
    try:
        gds = work / "layout.gds"
        if not gds.is_file() or gds.stat().st_size == 0:
            raise PhysicalRejected("Missing or empty layout.gds")
        record["source_gds_sha256"] = digest(gds)
        area = gds_geometry(gds)
        record["drawn_bbox_area_um2"] = area
        report.append(f"GDS: one layout top; drawn bounding-box area {area:.9g} um^2")
        record["input_contract"] = check_gds_input(gds, output=work / "physical_input_contract.actual.json")
        native = run_full_drc(work, rcfile, timeout=NATIVE_TIMEOUT)
        record["full_drc"] = native
        record["native_commands"].append({key: native[key] for key in
                                          ("argv", "returncode", "seconds", "timeout_seconds")})
        record["drc_violations"] = native["drc_violations"]
        report.append("Native DRC style: " + str(native["drc_style"]))
        report.append("DRC violations: " + str(native["drc_violations"]))
        if native["status"] != "pass":
            record["rejection_classification"] = native["classification"]
            raise PhysicalRejected(native["reason"])
        _magic("gds read layout.gds\nload layout\nflatten layout_f\nload layout_f\n"
               "save layout_f\nputs PHYSICAL_FLATTEN_COMPLETED\nquit -noprompt\n",
               work, "physical_flatten.tcl", rcfile, record, "PHYSICAL_FLATTEN_COMPLETED")
        report += _qualify_ports(work, rcfile, ports_path, ports, record)
        _magic("load layout_f\nextract unique\nextract all\next2spice lvs\n"
               "ext2spice\nputs PHYSICAL_EXTRACTION_COMPLETED\nquit -noprompt\n",
               work, "physical_extract.tcl", rcfile, record, "PHYSICAL_EXTRACTION_COMPLETED")
        extracted = work / "layout_f.spice"
        if not extracted.is_file() or extracted.stat().st_size == 0:
            raise PhysicalRejected("PDK extraction did not produce a circuit")
        interface = native_interface_mapping(work / "port_labeled.ext", extracted, ports,
                                             qualification_file=work / "physical_ports.json")
        (work / "physical_interface.json").write_text(json.dumps(interface, indent=2) + "\n")
        record.update(exported_ports=interface["exported_ports"],
                      physical_to_exported=interface["physical_to_exported"],
                      collapsed_export_groups=interface["collapsed_export_groups"],
                      pdk_extraction_passed=True, status="pass")
        report.append("PDK extraction: complete, with the specified external interface")
        report.append("PASS: GDS legality, DRC and native physical ports")
        return True, report
    except InputContractRejected as error:
        record.update(status="reject", reason=str(error), input_contract=error.record,
                      rejection_classification="task_input_contract")
        return False, report + ["FAIL: " + str(error)]
    except PhysicalToolError as error:
        record.update(status="error", reason=str(error), classification="checker_execution")
        raise
    except PhysicalRejected as error:
        record.update(status="reject", reason=str(error))
        return False, report + ["FAIL: " + str(error)]
    finally:
        _save_record(work, "physical_checks.actual.json", record)


def export_physical_audit(work, report, destination="/logs/verifier/physical"):
    """Archive finished evidence; I/O failure does not change the score."""
    try:
        work, destination = Path(work), Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        guard_archive = export_guard_audit(work, destination)
        fixed = ("physical_checks.actual.json", "physical_port_entry.actual.json", "physical_ports.json", "physical_interface.json")
        logs = tuple(path.name for path in work.glob("physical_*.log")
                     if path.name not in GUARD_AUDIT_FILENAMES)
        existing_inputs = [name for name in GUARD_INPUTS if (work / name).is_file()]
        total = sum((work / name).stat().st_size for name in existing_inputs)
        archive_inputs = total <= 512 * 1024 * 1024
        names = (*fixed, *logs, *(GUARD_INPUTS if archive_inputs else ()))
        summary = {"schema": "ams.spec-gds.physical-audit.v1", "copied_artifact_sha256": {},
                   "guard_inputs_complete": len(existing_inputs) == len(GUARD_INPUTS) and archive_inputs,
                   "guard_input_bytes": total, "guard_input_budget_bytes": 512 * 1024 * 1024,
                   "common_guard_archive": guard_archive, "report": list(report)}
        for name in {*names, *GUARD_INPUTS}:
            source, target = work / name, destination / name
            if name in names and source.is_file():
                temporary = target.with_name(target.name + ".tmp")
                shutil.copyfile(source, temporary)
                temporary.replace(target)
                summary["copied_artifact_sha256"][name] = digest(target)
            elif target.exists():
                target.unlink()
        temporary = destination / "physical_report.json.tmp"
        temporary.write_text(json.dumps(summary, indent=2) + "\n")
        temporary.replace(destination / "physical_report.json")
    except Exception as error:
        report.append("Physical audit export failed: " + str(error))
