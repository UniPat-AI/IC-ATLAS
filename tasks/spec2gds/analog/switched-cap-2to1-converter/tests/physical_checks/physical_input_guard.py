"""Narrow GDS input contract and native full-DRC qualification for SKY130.

This is not a physical-layer allowlist or a foundry signoff claim. 81/53 is
an extraction-only substrate approximation which this benchmark does not
support. All other layer/material and device-recognition choices remain
subject to the pinned PDK, native port checks and the task's circuit contract.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import shutil
import struct
import subprocess
import time


POLICY_ID = "sky130-no-substrate-cut-full-drc-v1"
SUBCUT = (81, 53)
GEOMETRY_RECORDS = {0x08: "BOUNDARY", 0x09: "PATH", 0x2D: "BOX"}
ELEMENT_RECORDS = {*GEOMETRY_RECORDS, 0x0A, 0x0B, 0x0C, 0x15}


class InputContractRejected(ValueError):
    """Explicit unsupported candidate input; not a manufacturing verdict."""

    def __init__(self, reason, record):
        super().__init__(reason)
        self.record = record


class PhysicalToolError(RuntimeError):
    """Incomplete or invalid checker execution; never a DRC/input failure."""


def sha256(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _write(path, value):
    if path is not None:
        Path(path).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def inspect_gds_input(path):
    """Scan original GDS records before a geometry reader can merge/drop them.

    This deliberately does not reimplement GDS geometry validation. Unknown
    record kinds, unrelated properties, legal nonmetal layers, PATH/BOX forms,
    hierarchy and text are not rejected by this auxiliary-layer predicate.
    Existing native/KLayout checks retain responsibility for valid geometry.
    Counts are stored records, not expanded instances or area measurements.
    """
    path = Path(path)
    counts, marked_cells = Counter(), Counter()
    examples = []
    cell, element, offset = None, None, 0
    with path.open("rb") as stream:
        while header := stream.read(4):
            if len(header) != 4:
                raise ValueError("Truncated GDS record header")
            length, kind, encoding = struct.unpack(">HBB", header)
            if length < 4 or length % 2:
                raise ValueError("Invalid GDS record length")
            payload = stream.read(length - 4)
            if len(payload) != length - 4:
                raise ValueError("Truncated GDS record payload")
            if kind == 0x06:
                cell = payload.rstrip(b"\0").decode("ascii", errors="replace")
            elif kind in ELEMENT_RECORDS:
                element = {"kind": kind, "offset": offset, "cell": cell}
            elif kind in (0x0D, 0x0E, 0x16, 0x2E) and element is not None:
                if len(payload) != 2:
                    raise ValueError("Invalid GDS layer/type record length")
                element["layer" if kind == 0x0D else "datatype"] = struct.unpack(">H", payload)[0]
            elif kind == 0x11 and element is not None:
                if "layer" in element and "datatype" in element:
                    key = (element["layer"], element["datatype"], element["kind"])
                    counts[key] += 1
                    if key[:2] == SUBCUT and element["kind"] in GEOMETRY_RECORDS:
                        marked_cells[element["cell"]] += 1
                        if len(examples) < 16:
                            examples.append({"cell": element["cell"],
                                             "record_offset": element["offset"],
                                             "record_kind": GEOMETRY_RECORDS[element["kind"]]})
                element = None
            elif kind == 0x07:
                cell = None
            offset += length
    total = sum(marked_cells.values())
    return {"schema": "ams.physical-input-contract.v1", "policy_id": POLICY_ID,
            "status": "reject" if total else "pass", "input": str(path),
            "input_sha256": sha256(path), "input_bytes": path.stat().st_size,
            "source_sha256": sha256(__file__),
            "rejection_code": "unsupported_substrate_cut_geometry" if total else None,
            "classification": "task_input_contract", "manufacturability_determined": False,
            "forbidden_geometry_layer": list(SUBCUT), "forbidden_geometry_records": total,
            "forbidden_by_cell": dict(sorted(marked_cells.items())), "examples": examples,
            "layer_record_counts": [{"layer": layer, "datatype": datatype,
                                     "record_kind": kind, "count": count}
                                    for (layer, datatype, kind), count in sorted(counts.items())],
            "layer_allowlist": False, "text_on_81_53_is_geometry": False,
            "scope": "All stored GDS geometry records, before Magic import; no geometry alteration",
            "reason": ("GDS 81/53 SUBCUT geometry is unsupported: it changes extracted substrate "
                       "connectivity without a physical isolation mask. This benchmark does not "
                       "qualify the distant, resistively connected substrate approximation. Use "
                       "physical isolation supported by the pinned PDK and pass full DRC."
                       if total else None)}


def check_gds_input(path, *, output=None):
    """Return a narrow input-contract receipt, or raise InputContractRejected.

    File/format/checker exceptions propagate as errors to the enclosing GDS
    validation path; they are not reclassified as forbidden marker geometry.
    """
    record = inspect_gds_input(path)
    _write(output, record)
    if record["status"] != "pass":
        raise InputContractRejected(record["reason"], record)
    return record


def check_gds_structure(path, *, top="layout"):
    """Existing self-contained positive-area top-cell contract, for netlist entry."""
    import math
    import klayout.db as kdb
    layout = kdb.Layout()
    try:
        layout.read(str(path))
        tops = layout.top_cells()
        if len(tops) != 1 or tops[0].name != top:
            raise ValueError("GDS must contain exactly one top-level cell named " + top)
        box = tops[0].dbbox()
        area = box.width() * box.height()
        if not math.isfinite(area) or area <= 0:
            raise ValueError("GDS has an empty or invalid bounding box")
    except (RuntimeError, ValueError) as error:
        reason = "Invalid submitted GDS: " + str(error)
        raise InputContractRejected(reason, {"status": "reject", "classification": "task_input_contract",
            "rejection_code": "invalid_gds_structure", "reason": reason,
            "manufacturability_determined": False}) from error
    return area


def completed_port_rejection(work, returncode):
    """Recognize the existing port checker's explicit complete rejection receipt.

    An arbitrary nonzero process exit or a stale/incomplete JSON is not a
    candidate rejection. All eight inputs must match the current native files.
    """
    if returncode != 65:
        return False
    work = Path(work)
    path = work / "physical_ports.json"
    if not path.is_file():
        return False
    try:
        result = json.loads(path.read_text())
        names = {"before": "port_before.mag", "after": "port_check.mag",
                 "bare_mag": "port_bare.mag", "ports": "required_ports.txt",
                 "queries": "port_queries.tsv", "labeled_ext": "port_labeled.ext",
                 "bare_ext": "port_bare.ext", "types": "port_types.tsv"}
        return (result.get("status") == "fail" and isinstance(result.get("error"), str)
                and set(result.get("inputs", {})) == set(names)
                and all(result["inputs"][name].get("sha256") == sha256(work / filename)
                        for name, filename in names.items()))
    except (OSError, ValueError, KeyError, TypeError):
        return False


# Check native cell properties before flattening can discard them. A property
# merely containing the text "LEFview" has no effect; only the exact native
# property key is classified. The native extractor tests its presence, not its
# truth value. No other property or paint layer is implicitly prohibited.
NATIVE_VIEW_CHECK_TCL = r'''
proc ams_abstract_views {top} {
    set pending [list $top]
    set visited [dict create]
    set rejected {}
    while {[llength $pending] > 0} {
        set cell [lindex $pending end]
        set pending [lrange $pending 0 end-1]
        if {[dict exists $visited $cell]} {continue}
        dict set visited $cell 1
        load $cell
        select top cell
        foreach child [cellname list children $cell] {lappend pending $child}
        foreach prop [property] {
            if {[lindex $prop 0] eq {LEFview}} {lappend rejected $cell}
        }
    }
    load $top
    select top cell
    puts "PHYSICAL_NATIVE_VIEW_CELLS:[dict size $visited]"
    foreach cell $rejected {puts [list PHYSICAL_ABSTRACT_VIEW $cell]}
    puts "PHYSICAL_ABSTRACT_VIEW_COUNT:[llength $rejected]"
    return [llength $rejected]
}
'''


def full_drc_tcl(*, top="layout", gds="layout.gds", mask_fidelity=False, witness_box=None, diagnostics=False):
    # These are verifier constants, never interpolate user labels into Tcl.
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", top) or gds != "layout.gds":
        raise ValueError("DRC script expects a fixed safe top and local layout.gds")
    script = NATIVE_VIEW_CHECK_TCL + r'''
crashbackups stop
drc off
gds read layout.gds
load TOP_TOKEN
select top cell
set abstract_count [ams_abstract_views TOP_TOKEN]
if {$abstract_count == 0} {
    drc style drc(full)
    set active_style [drc list style]
    puts "PHYSICAL_DRC_STYLE:$active_style"
    if {$active_style ne {drc(full)}} {error {Required drc(full) style did not activate}}
    drc on
    drc check
    drc catchup
    puts "PHYSICAL_DRC_COUNT:[lindex [drc list count total] 0]"
}
puts PHYSICAL_FULL_DRC_COMPLETED
quit -noprompt
'''.replace("TOP_TOKEN", top)
    if diagnostics:
        script = DRC_DIAGNOSTICS_TCL + script
        script = script.replace('    puts "PHYSICAL_DRC_COUNT:[lindex [drc list count total] 0]"',
            '    set ams_authoritative_count [lindex [drc list count total] 0]\n'
            '    puts "PHYSICAL_DRC_COUNT:$ams_authoritative_count"\n'
            '    if {$ams_authoritative_count > 0} {catch {ams_bounded_drc_diagnostics $ams_authoritative_count}}')
    if mask_fidelity:
        if top != "layout":
            raise ValueError("Mask-fidelity mode is bound to the layout interface")
        script = script.replace('gds read layout.gds', mask_import_tcl() + 'gds read layout.gds', 1)
        script = script.replace('    drc on\n    drc check',
            '    box values ' + ' '.join(witness_box) + '\n    drc on\n    drc check', 1)
        script = script.replace('puts PHYSICAL_FULL_DRC_COMPLETED',
            'if {$abstract_count == 0} {\n' + mask_witness_tcl(witness_box) + '\n}\n'
            'puts PHYSICAL_FULL_DRC_COMPLETED', 1)
    return script


def parse_full_drc_output(output):
    def single(pattern, label):
        found = re.findall(pattern, output, re.M)
        if len(found) != 1:
            raise PhysicalToolError("Missing or ambiguous native " + label)
        return found[0]

    single(r"^(PHYSICAL_FULL_DRC_COMPLETED)\s*$", "completion marker")
    views = int(single(r"^PHYSICAL_ABSTRACT_VIEW_COUNT:([0-9]+)\s*$", "abstract-view count"))
    checked = int(single(r"^PHYSICAL_NATIVE_VIEW_CELLS:([0-9]+)\s*$", "native cell coverage"))
    if checked <= 0 or views > checked:
        raise PhysicalToolError("Invalid native hierarchy coverage")
    if views:
        return {"status": "reject", "classification": "task_input_contract",
                "rejection_code": "unsupported_abstract_view", "abstract_view_count": views,
                "native_cells_checked": checked, "drc_style": None, "drc_violations": None,
                "manufacturability_determined": False,
                "reason": "Native LEFview abstracts are unsupported; the submitted GDS must supply full physical geometry."}
    style = single(r"^PHYSICAL_DRC_STYLE:(.*?)\s*$", "DRC style")
    if style != "drc(full)":
        raise PhysicalToolError("Native DRC did not run the required drc(full) style")
    count = int(single(r"^PHYSICAL_DRC_COUNT:([0-9]+)\s*$", "DRC count"))
    return {"status": "pass" if count == 0 else "reject", "classification": "native_drc",
            "rejection_code": "native_full_drc_violations" if count else None,
            "abstract_view_count": 0, "native_cells_checked": checked,
            "drc_style": style, "drc_violations": count,
            "reason": "Layout has pinned-PDK drc(full) violations" if count else None,
            "foundry_signoff_claimed": False}


def run_full_drc(work, rcfile, *, top="layout", timeout=900, mask_fidelity="auto", diagnostics=False):
    """Run one native DRC with separately bounded mask-fidelity checks.

    The native process retains its entire timeout. Automatic preflight gets
    at most 90 additional seconds and a triggered XOR audit gets at most 120.
    An unfaithful or incomplete representation is a checker error, never a
    physical failure score. The original submitted GDS remains unchanged.
    """
    work, rcfile = Path(work).resolve(), Path(rcfile).resolve()
    began = time.monotonic()
    script, log = work / "physical_full_drc.tcl", work / "physical_full_drc.log"
    argv = ["magic", "-dnull", "-noconsole", "-rcfile", str(rcfile), script.name]
    record = {"schema": "ams.full-native-drc.v2", "policy_id": POLICY_ID, "status": "started",
              "argv": argv, "timeout_seconds": timeout, "source_sha256": sha256(__file__),
              "gds_sha256": sha256(work / "layout.gds"),
              "rcfile": str(rcfile), "rcfile_sha256": sha256(rcfile),
              "extract_performed": False, "geometry_modified": False,
              "mask_fidelity_mode_requested": mask_fidelity, "mask_fidelity_enabled": False,
              "magic_process_started": False, "preflight_timeout_seconds": 90,
              "xor_timeout_seconds": 120, "maximum_stage_seconds": timeout + 210}
    tech = rcfile.with_name("sky130A.tech")
    if tech.is_file():
        record["tech_sha256"] = sha256(tech)
    try:
        witness_box = None
        if mask_fidelity not in (False, True, "auto"):
            raise PhysicalToolError("Unknown mask-fidelity mode")
        if mask_fidelity:
            stage_began = time.monotonic()
            preparation = mask_python_stage(work, "preflight", timeout=90, mode=mask_fidelity)
            record["preflight_seconds"] = time.monotonic() - stage_began
            if preparation["input_sha256"] != record["gds_sha256"]:
                raise PhysicalToolError("Submitted GDS changed during preflight")
            mask_fidelity = preparation["mask_fidelity_active"]
            witness_box = preparation["box"]
            if mask_fidelity and record.get("tech_sha256") != PINNED_TECH_SHA256:
                raise PhysicalToolError("Mask fidelity requires the exact qualified SKY130 technology")
        record["mask_fidelity_enabled"] = mask_fidelity
        script.write_text(full_drc_tcl(top=top, mask_fidelity=mask_fidelity,
                                      witness_box=witness_box, diagnostics=diagnostics))
        record["script_sha256"] = sha256(script)
        with log.open("w") as stream:
            stage_began = time.monotonic()
            proc = subprocess.Popen(argv, cwd=work, stdout=stream, stderr=subprocess.STDOUT,
                                    start_new_session=True)
            record["magic_process_started"] = True
            try:
                record["returncode"] = proc.wait(timeout=timeout)
            except subprocess.TimeoutExpired as error:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
                record.update(returncode=proc.returncode, timed_out=True)
                raise PhysicalToolError("Full DRC timed out; physical outcome is unknown") from error
            finally:
                record["native_seconds"] = time.monotonic() - stage_began
        record["timed_out"] = False
        if record["returncode"] != 0:
            raise PhysicalToolError("Native full DRC process failed")
        output = log.read_text(errors="replace")
        parsed = parse_full_drc_output(output)
        if mask_fidelity and not parsed["abstract_view_count"]:
            record["raw_native_drc_before_geometry_fidelity"] = parsed
            stage_began = time.monotonic()
            try:
                record["mask_fidelity"] = mask_python_stage(work, "audit", timeout=120,
                                                            expected_sha=record["gds_sha256"])
            except Exception as error:
                raise PhysicalToolError("Original-mask fidelity could not be established: " + str(error)) from error
            finally:
                record["xor_seconds"] = time.monotonic() - stage_began
        record.update(parsed)
        if diagnostics:
            record["diagnostics_requested"] = True
            record["diagnostic_boxes_emitted"] = len(re.findall(r"^PHYSICAL_DRC_BOX:", output, re.M))
            record["diagnostic_summary"] = re.findall(r"^PHYSICAL_DRC_DIAGNOSTIC_SUMMARY:(.*)$", output, re.M)
        return record
    except PhysicalToolError as error:
        record.update(status="error", classification="checker_execution", reason=str(error))
        raise
    except Exception as error:
        record.update(status="error", classification="checker_execution", reason=str(error))
        raise PhysicalToolError("Full DRC checker could not complete: " + str(error)) from error
    finally:
        record["seconds"] = time.monotonic() - began
        record["log_sha256"] = sha256(log) if log.is_file() else None
        _write(work / "physical_full_drc.actual.json", record)

GUARD_AUDIT_FILENAMES = (
    "physical_input_contract.actual.json", "physical_full_drc.actual.json",
    "physical_mask_preflight.actual.json", "physical_mask_fidelity.actual.json",
    "physical_full_drc.tcl", "__ams_mask_witness_RPM.mag", "__ams_mask_witness_URPM.mag",
    "__ams_mask_witness_rpm_block.mag", "__ams_mask_witness_rpm_generate.mag",
    "physical_full_drc.log", "physical_mask_preflight.log", "physical_mask_audit.log")
GUARD_AUDIT_BUDGET_BYTES = 16 * 1024 * 1024


def export_guard_audit(work, destination="/logs/verifier/physical"):
    """Retain real mask witnesses within a combined 16 MiB guard archive.

    Receipt/geometry evidence precedes logs. Omitted files are named explicitly
    and an incomplete archive cannot be mistaken for retained XOR witnesses.
    I/O failures do not modify electrical or physical scoring.
    """
    try:
        work, destination = Path(work), Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        record = {"schema": "ams.common-physical-guard-archive.v2", "status": "complete",
                  "budget_bytes": GUARD_AUDIT_BUDGET_BYTES, "copied_bytes": 0,
                  "copied_artifact_sha256": {}, "skipped": [], "mask_witnesses_complete": None}
        payload_limit = GUARD_AUDIT_BUDGET_BYTES - 16384
        for name in GUARD_AUDIT_FILENAMES:
            source, target = work / name, destination / name
            eligible = source.is_file() and not source.is_symlink()
            if eligible:
                size = source.stat().st_size
                if record["copied_bytes"] + size <= payload_limit:
                    temporary = target.with_name(target.name + ".tmp")
                    shutil.copyfile(source, temporary)
                    temporary.replace(target)
                    record["copied_bytes"] += size
                    record["copied_artifact_sha256"][name] = sha256(target)
                    continue
                record["status"] = "truncated"
                record["skipped"].append({"name": name, "bytes": size, "reason": "combined guard archive cap"})
            if target.exists():
                target.unlink()
        if (work / "physical_mask_fidelity.actual.json").is_file():
            record["mask_witnesses_complete"] = all(
                name in record["copied_artifact_sha256"] for name in GUARD_AUDIT_FILENAMES
                if name.startswith("__ams_mask_witness_"))
        data = json.dumps(record, indent=2) + "\n"
        if len(data.encode()) > 16384:
            raise OSError("Guard archive manifest exceeds reserved bound")
        temporary = destination / "physical_guard_archive.actual.json.tmp"
        temporary.write_text(data)
        temporary.replace(destination / "physical_guard_archive.actual.json")
        return record
    except OSError as error:
        return {"schema": "ams.common-physical-guard-archive.v2", "status": "export_error", "reason": str(error)}


import hashlib
import json
import math
from pathlib import Path
import re
from fractions import Fraction
from functools import reduce
import subprocess
import sys
import signal
import os
import struct


PINNED_TECH_SHA256 = '31287ea98453d1a4a0fe9e18f8e2a9a0aa411bea3e5eae9db3dd5e450bcd57c0'
MASK_LAYERS = {'RPM': (86, 20), 'URPM': (79, 20)}
WITNESS_NAMES = ('RPM', 'URPM', 'rpm_block', 'rpm_generate')
MAX_WITNESS_BYTES = 16 * 1024 * 1024
MAG_BASE_UNIT_UM = Fraction(1, 100)  # Pinned SKY130 technology lambda.


def mask_mode_from_records(record):
    return any((row['layer'], row['datatype']) in ((86, 20), (79, 20))
               and row['record_kind'] in (0x08, 0x09, 0x2D)
               for row in record['layer_record_counts'])


def mask_sha256(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def _kdb():
    import klayout.db as kdb
    return kdb


def mask_witness_box(gds):
    """Fixed numeric box covering the original hierarchy, with a 2 um halo."""
    kdb = _kdb()
    layout = kdb.Layout()
    layout.read(str(gds))
    if len(layout.top_cells()) != 1 or layout.top_cell().name != 'layout':
        raise ValueError('Mask fidelity needs the already validated layout top')
    box = layout.top_cell().dbbox()
    values = (box.left - 2, box.bottom - 2, box.right + 2, box.top + 2)
    if not all(math.isfinite(x) for x in values):
        raise ValueError('Nonfinite mask witness bounds')
    return tuple(f'{x:.12f}um' for x in values)


def _exact_transform_metadata(gds):
    """Check original GDS transform numbers before KLayout can round them.

    Orthogonal rotations, reflections and exactly represented magnifications
    remain supported. Unsupported transform evidence is a checker error, not
    a physical design rule or a manufacture verdict.
    """
    with Path(gds).open('rb') as stream:
        while True:
            header = stream.read(4)
            if not header:
                return
            if len(header) != 4:
                raise ValueError('Truncated original GDS transform header')
            size, kind, _ = struct.unpack('>HBB', header)
            if size < 4 or size % 2:
                raise ValueError('Invalid original GDS record size')
            payload = stream.read(size - 4)
            if len(payload) != size - 4:
                raise ValueError('Truncated original GDS transform record')
            if kind == 0x1A and len(payload) == 2:
                if int.from_bytes(payload, 'big') & 0x0006:
                    raise ValueError('Exact witness reader cannot certify absolute GDS MAG/ANGLE transforms')
            elif kind in (0x1B, 0x1C):
                if len(payload) != 8:
                    raise ValueError('Invalid original GDS real transform number')
                exponent = (payload[0] & 127) - 64
                value = Fraction(int.from_bytes(payload[1:], 'big'), 2**56)
                value *= Fraction(16)**exponent
                if payload[0] & 128:
                    value = -value
                if Fraction(float(value)) != value:
                    raise ValueError('GDS transform precision exceeds the exact witness reader')
                if kind == 0x1B and value <= 0:
                    raise ValueError('Nonpositive GDS magnification')
                if kind == 0x1C and value % 90:
                    raise ValueError('Exact witness reader cannot certify a nonorthogonal GDS reference transform')


def mask_import_tcl():
    # Names are the pinned technology's actual import layer names, not a list
    # of materials allowed in a candidate. Only these two masks get hints.
    return '''cif ostyle gdsii()
gds maskhints RPM,URPM
puts "PHYSICAL_MASK_HINTS_ENABLED:[gds maskhints]"
'''


def mask_witness_tcl(box):
    if len(box) != 4 or not all(re.fullmatch(r'-?[0-9]+\.[0-9]+um', v) for v in box):
        raise ValueError('Unsafe mask witness box')
    # The source cell is never painted. cif paint's explicit fifth argument
    # is an empty scratch cell containing only the computed witness layer.
    # DRC has completed before this runs. No further native DRC/extract occurs.
    return '''
drc off
set ams_witness_names {RPM URPM rpm_block rpm_generate}
foreach name $ams_witness_names {
    set scratch "__ams_mask_witness_$name"
    if {[lsearch -exact [cellname list allcells] $scratch] >= 0} {
        error {Mask witness scratch name already exists}
    }
    load layout
    select top cell
    box values BOX_TOKEN
    if {$name eq {RPM} || $name eq {URPM}} {
        cif ostyle gdsii()
    } else {
        cif ostyle drc
    }
    set selected_style [cif list ostyle]
    puts "PHYSICAL_MASK_WITNESS_STYLE:$name:$selected_style"
    cif paint $name metal1 $scratch
    load $scratch
    select top cell
    save $scratch
    puts "PHYSICAL_MASK_WITNESS_SAVED:$name"
}
load layout
select top cell
puts PHYSICAL_MASK_WITNESSES_COMPLETED
'''.replace('BOX_TOKEN', ' '.join(box))


def _read_witness(path):
    """Parse only the scratch cell's exact rect/tri paint and native scale."""
    if path.stat().st_size > MAX_WITNESS_BYTES:
        raise ValueError('Mask witness exceeds its evidence limit')
    lines = path.read_text().splitlines()
    if not lines or lines[0] != 'magic' or 'tech sky130A' not in lines:
        raise ValueError('Wrong or absent native MAG witness header')
    scale = Fraction(1)
    records = []
    section = None
    ended = False
    for line in lines[1:]:
        words = line.split()
        if not words:
            continue
        if words[0] == 'magscale':
            if len(words) != 3:
                raise ValueError('Invalid witness scale')
            scale = Fraction(int(words[1]), int(words[2]))
            if scale <= 0:
                raise ValueError('Nonpositive witness scale')
        elif line.startswith('<< ') and line.endswith(' >>'):
            section = line[3:-3]
            if section == 'end':
                ended = True
            elif section not in ('metal1', 'properties', 'checkpaint', 'error_p', 'error_s', 'error_ps'):
                raise ValueError('Unexpected paint in scratch witness: ' + section)
        elif words[0] in ('tech', 'timestamp'):
            continue
        elif words[0] in ('rect', 'tri'):
            if section == 'checkpaint':
                # Saving a fresh scratch cell schedules native pending-DRC
                # checkpaint even while DRC is off. It is status metadata,
                # not part of the computed CIF metal1 witness geometry.
                if words[0] != 'rect' or len(words) != 5:
                    raise ValueError('Malformed native pending-DRC marker')
                tuple(int(v) for v in words[1:])
                continue
            if section != 'metal1':
                # cif paint may schedule error paint, but the DRC-off witness
                # must not contain it. This keeps evidence narrowly defined.
                raise ValueError('Witness geometry outside its metal1 layer')
            if len(words) != (5 if words[0] == 'rect' else 6):
                raise ValueError('Malformed witness geometry')
            coords = tuple(int(v) for v in words[1:5])
            if coords[0] >= coords[2] or coords[1] >= coords[3]:
                raise ValueError('Degenerate witness geometry')
            direction = words[5] if words[0] == 'tri' else None
            if direction not in (None, 'nw', 'ne', 'sw', 'se'):
                raise ValueError('Unknown native triangle orientation')
            records.append((coords, direction))
        else:
            # No hierarchy, labels or user properties belong to these fresh
            # generated scratch cells. Never evaluate MAG strings as Tcl.
            raise ValueError('Unexpected record in native mask witness')
    if not ended:
        raise ValueError('Incomplete native mask witness')
    return MAG_BASE_UNIT_UM * scale, records


def _common_unit(units):
    denominator = math.lcm(*(u.denominator for u in units))
    numerator = reduce(math.gcd, (u.numerator * (denominator // u.denominator) for u in units))
    return Fraction(numerator, denominator)


def _int_coord(value):
    if value.denominator != 1 or not (-2**31 < value < 2**31):
        raise ValueError('Mask witness coordinate cannot be represented exactly')
    return int(value)


def _witness_region(kdb, unit, records, common):
    region = kdb.Region()
    for coords, direction in records:
        left, bottom, right, top = (_int_coord(Fraction(v) * unit / common) for v in coords)
        if direction is None:
            region.insert(kdb.Box(left, bottom, right, top))
        else:
            corners = {'sw': [(left, bottom), (right, bottom), (left, top)],
                       'se': [(left, bottom), (right, bottom), (right, top)],
                       'nw': [(left, bottom), (right, top), (left, top)],
                       'ne': [(right, bottom), (right, top), (left, top)]}
            region.insert(kdb.Polygon([kdb.Point(x, y) for x, y in corners[direction]]))
    return region.merged()


def _raw_region(kdb, layout, layer, common):
    region = kdb.Region()
    index = layout.find_layer(*layer)
    if index is None:
        return region
    multiplier = Fraction(str(layout.dbu)) / common
    if multiplier.denominator != 1:
        raise ValueError('Nonintegral raw GDS scale')
    def compose(parent, child):
        a, b, c, d, x, y = parent
        e, f, g, h, u, v = child
        return (a*e+b*g, a*f+b*h, c*e+d*g, c*f+d*h, a*u+b*v+x, c*u+d*v+y)

    def walk(cell, matrix, ancestors):
        if cell.cell_index() in ancestors:
            raise ValueError('Cyclic GDS hierarchy in exact mask witness')
        ancestors = ancestors | {cell.cell_index()}
        a, b, c, d, x, y = matrix
        for shape in cell.shapes(index).each():
            polygon = None
            if shape.is_box():
                polygon = kdb.Polygon(shape.box)
            elif shape.is_polygon():
                polygon = shape.polygon
            elif shape.is_path():
                path = shape.path
                vertices = list(path.each_point())
                if path.width % 2 or any(p.x != q.x and p.y != q.y for p, q in zip(vertices, vertices[1:])):
                    raise ValueError('Exact witness reader cannot certify a sub-grid or diagonal GDS PATH outline')
                if path.round:
                    raise ValueError('Exact witness reader cannot certify a round-ended GDS PATH outline')
                polygon = path.polygon()
            if polygon is not None:
                if polygon.holes():
                    raise ValueError('Unexpected hole-bearing raw primitive')
                # Never use integer polygon.transformed(iterator.trans()): it
                # can round a fractional hierarchy before the equality test.
                points = [kdb.Point(_int_coord((a*p.x+b*p.y+x)*multiplier),
                                    _int_coord((c*p.x+d*p.y+y)*multiplier))
                          for p in polygon.each_point_hull()]
                region.insert(kdb.Polygon(points))
        for instance in cell.each_inst():
            transform = instance.cplx_trans
            angle = Fraction(float(transform.angle))
            scale = Fraction(float(transform.mag))
            if angle % 90 or scale <= 0:
                raise ValueError('KLayout reference transform cannot be represented exactly')
            orientation = kdb.Trans(int(angle / 90) % 4, transform.is_mirror(), 0, 0)
            ex, ey = orientation.trans(kdb.Point(1, 0)), orientation.trans(kdb.Point(0, 1))
            na, nb = (instance.na, instance.nb) if instance.is_regular_array() else (1, 1)
            va, vb = instance.a, instance.b
            for ia in range(na):
                for ib in range(nb):
                    child = (scale*ex.x, scale*ey.x, scale*ex.y, scale*ey.y,
                             Fraction(transform.disp.x + ia*va.x + ib*vb.x),
                             Fraction(transform.disp.y + ia*va.y + ib*vb.y))
                    walk(layout.cell(instance.cell_index), compose(matrix, child), ancestors)
    walk(layout.top_cell(), (Fraction(1), Fraction(0), Fraction(0), Fraction(1), Fraction(0), Fraction(0)), set())
    return region.merged()


def audit_mask_witnesses(work, log, *, expected_gds_sha256):
    """Exact original-mask and DRC-computed-layer proof; mismatch is an error.

    Native full DRC remains the only rule engine. This comparison does not
    classify the manufacturability of an unrepresented shape and has no
    geometric tolerance or shape whitelist.
    """
    work = Path(work)
    record = {'schema': 'ams.raw-rpm-urpm-drc-fidelity.v1', 'status': 'started',
              'input_sha256': expected_gds_sha256, 'geometry_tolerance_um': 0,
              'generated_hints_from_raw_input': True, 'trust_user_hint_properties': False,
              'native_rule_or_technology_modified': False,
              'scratch_geometry_used_for_extraction': False, 'comparisons': []}
    destination = work / 'physical_mask_fidelity.actual.json'
    try:
        if mask_sha256(work / 'layout.gds') != expected_gds_sha256:
            raise ValueError('Submitted GDS changed during the physical stage')
        _exact_transform_metadata(work / 'layout.gds')
        if len(re.findall(r'^PHYSICAL_MASK_HINTS_ENABLED:1\s*$', log, re.M)) != 1:
            raise ValueError('Missing exact native mask-hint enable readback')
        if len(re.findall(r'^PHYSICAL_MASK_WITNESSES_COMPLETED\s*$', log, re.M)) != 1:
            raise ValueError('Missing mask witness completion')
        witnesses = {}
        total_bytes = 0
        for name in WITNESS_NAMES:
            style = 'gdsii()' if name in MASK_LAYERS else 'drc'
            if len(re.findall(r'^PHYSICAL_MASK_WITNESS_STYLE:' + name + ':' + re.escape(style) + r'\s*$', log, re.M)) != 1:
                raise ValueError('Wrong native CIF witness style for ' + name)
            if len(re.findall(r'^PHYSICAL_MASK_WITNESS_SAVED:' + name + r'\s*$', log, re.M)) != 1:
                raise ValueError('Missing native mask witness for ' + name)
            path = work / ('__ams_mask_witness_' + name + '.mag')
            total_bytes += path.stat().st_size
            if total_bytes > MAX_WITNESS_BYTES:
                raise ValueError('Combined mask witnesses exceed the evidence limit')
            unit, geometry = _read_witness(path)
            witnesses[name] = {'unit': unit, 'geometry': geometry,
                               'path': str(path), 'sha256': mask_sha256(path)}
        kdb = _kdb()
        layout = kdb.Layout()
        layout.read(str(work / 'layout.gds'))
        if len(layout.top_cells()) != 1 or layout.top_cell().name != 'layout':
            raise ValueError('Raw input has an invalid witness top')
        raw_unit = Fraction(str(layout.dbu))
        common = _common_unit([raw_unit] + [w['unit'] for w in witnesses.values()])
        generated = {name: _witness_region(kdb, w['unit'], w['geometry'], common)
                     for name, w in witnesses.items()}
        raw = {name: _raw_region(kdb, layout, layer, common)
               for name, layer in MASK_LAYERS.items()}
        expected_drc = (raw['RPM'] | raw['URPM']) - generated['rpm_block']
        pairs = [(name, raw[name], generated[name]) for name in MASK_LAYERS]
        pairs.append(('DRC_rpm_generate', expected_drc, generated['rpm_generate']))
        matched = True
        for name, expected, actual in pairs:
            added, missing = actual - expected, expected - actual
            exact = added.is_empty() and missing.is_empty()
            matched = matched and exact
            record['comparisons'].append({
                'name': name, 'exact_geometry_match': exact,
                'input_area_um2': float(expected.area() * common**2),
                'computed_area_um2': float(actual.area() * common**2),
                'extra_area_um2': float(added.area() * common**2),
                'missing_area_um2': float(missing.area() * common**2),
                'extra_bbox_units': str(added.bbox()) if not added.is_empty() else None,
                'missing_bbox_units': str(missing.bbox()) if not missing.is_empty() else None,
            })
        record['common_coordinate_unit_um'] = str(common)
        record['raw_gds_unit_um'] = str(raw_unit)
        record['klayout_version'] = kdb.__version__
        record['witnesses'] = [{k: str(v) for k, v in w.items() if k != 'geometry'}
                               | {'name': name, 'primitive_count': len(w['geometry'])}
                               for name, w in witnesses.items()]
        record['mask_witness_bytes'] = total_bytes
        if not matched:
            raise ValueError('Native mask reconstruction differs from the actual submitted RPM/URPM geometry')
        record['status'] = 'pass'
        return record
    except Exception as error:
        record.update(status='error', classification='checker_geometry_fidelity', reason=str(error))
        raise
    finally:
        destination.write_text(json.dumps(record, indent=2) + '\n')


def mask_python_stage(work, operation, *, timeout, mode=None, expected_sha=None):
    """Bound one Python geometry step independently of the native DRC budget."""
    if timeout <= 0:
        raise TimeoutError('No positive bounded budget for mask ' + operation)
    work = Path(work)
    log = work / ('physical_mask_' + operation + '.log')
    argv = [sys.executable, str(Path(__file__).resolve()), '--ams-mask-worker', operation,
            str(work), str(mode), str(expected_sha)]
    with log.open('w') as stream:
        process = subprocess.Popen(argv, cwd=work, stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            returncode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise TimeoutError('Bounded mask ' + operation + ' exceeded its deadline')
    if returncode:
        raise ValueError('Mask ' + operation + ' worker failed; see ' + log.name)
    target = 'physical_mask_preflight.actual.json' if operation == 'preflight' else 'physical_mask_fidelity.actual.json'
    return json.loads((work / target).read_text())


def mask_worker_main(argv, original_record_scanner):
    operation, work_name, mode, expected_sha = argv
    work = Path(work_name)
    if operation == 'preflight':
        # This is the exact same original-record scanner as the input guard;
        # no native properties or oracle identity determine activation.
        record = original_record_scanner(work / 'layout.gds')
        active = mode == 'True' or (mode == 'auto' and mask_mode_from_records(record))
        output = {'status': 'pass', 'mask_fidelity_active': active,
                  'input_sha256': record['input_sha256'],
                  'box': list(mask_witness_box(work / 'layout.gds')) if active else None}
        (work / 'physical_mask_preflight.actual.json').write_text(json.dumps(output, indent=2) + '\n')
    elif operation == 'audit':
        audit_mask_witnesses(work, (work / 'physical_full_drc.log').read_text(errors='replace'),
                             expected_gds_sha256=expected_sha)
    else:
        raise ValueError('Unknown private mask worker operation')


DRC_DIAGNOSTICS_TCL = '# Optional bounded evidence, after the authoritative DRC count was captured.\n# This procedure never changes or replaces that count or the grade decision.\nproc ams_bounded_drc_diagnostics {total} {\n    set max_boxes 1000\n    set max_bytes 1048576\n    set reserve 2048\n    set emitted 0\n    set bytes 0\n    set truncated [expr {$total > $max_boxes}]\n    set failed 0\n    set scale {}\n    catch {set scale [cif scale out]}\n    set limit [expr {min($total, $max_boxes)}]\n    for {set i 1} {$i <= $limit} {incr i} {\n        if {[catch {\n            drc list find $i\n            set coords [box values]\n            set reasons [drc list why]\n        } diagnostic_error]} {\n            set failed 1\n            break\n        }\n        # Bound strings before base64 encoding; base64 cannot add log lines.\n        set clipped 0\n        if {[string length $reasons] > 16384} {\n            set reasons [string range $reasons 0 16383]\n            set clipped 1\n            set truncated 1\n        }\n        set encoded [binary encode base64 -maxlen 0 [encoding convertto utf-8 $reasons]]\n        set line "PHYSICAL_DRC_BOX:$i|[join $coords ,]|$clipped|$encoded"\n        set n [expr {[string bytelength $line] + 1}]\n        if {$bytes + $n > $max_bytes - $reserve} {\n            set truncated 1\n            break\n        }\n        puts $line\n        incr bytes $n\n        incr emitted\n    }\n    if {$emitted < $total} {set truncated 1}\n    puts "PHYSICAL_DRC_DIAGNOSTIC_SUMMARY:$emitted|$bytes|$truncated|$failed|$scale"\n}\n'


if __name__ == "__main__" and sys.argv[1:2] == ["--ams-mask-worker"]:
    mask_worker_main(sys.argv[2:], inspect_gds_input)
