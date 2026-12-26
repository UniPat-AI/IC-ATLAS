"""Bind benchmark energy to the verified activity window and raw power report."""

import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat

if __package__:
    from . import activity_workloads
else:
    import activity_workloads


VERSION = "same-window-benchmark-energy-v2"
NUMERIC_METRICS = ("benchmark_energy_nj", "activity_duration_ns", "activity_cycles",
                   "activity_period_ns", "benchmark_work_units", "activity_internal_energy_nj",
                   "activity_switching_energy_nj", "activity_leakage_energy_nj")
SHA = re.compile(r"[a-f0-9]{64}\Z")


def _number(value, name, positive=False):
    if type(value) not in (int, float) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError("invalid activity value: " + name)
    return value


def _same(left, right, name):
    if not math.isclose(_number(left, name), _number(right, name), rel_tol=1e-10, abs_tol=1e-8):
        raise ValueError("activity values disagree: " + name)


def _stream_digest(stream):
    value, count = hashlib.sha256(), 0
    for chunk in iter(lambda: stream.read(1 << 20), b""):
        value.update(chunk)
        count += len(chunk)
    return value.hexdigest(), count


def validate_streamed_artifact(reader, relative, expected):
    """Verify large raw/gzip waveforms without buffering them in memory."""
    if type(expected) is not str or not SHA.fullmatch(expected):
        raise ValueError("invalid activity artifact digest")
    relative = reader.relative(relative)
    record = reader.records.get(relative) if reader.records is not None else None
    if reader.records is not None and record is None:
        raise ValueError("activity artifact missing from archive inventory")
    stored = reader.root / (record["stored_as"] if record else relative)
    if stored.is_symlink() or not stored.resolve(strict=True).is_relative_to(reader.root):
        raise ValueError("unsafe activity artifact path")
    descriptor = os.open(stored, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as stream:
        before = os.fstat(stream.fileno())
        if not stat.S_ISREG(before.st_mode):
            raise ValueError("activity artifact is not a regular file")
        stored_digest, stored_bytes = _stream_digest(stream)
        if record and (stored_digest != record["stored_sha256"] or stored_bytes != record["stored_bytes"]):
            raise ValueError("stored activity artifact differs from archive inventory")
        if record and record["compression"] == "gzip":
            stream.seek(0)
            with gzip.GzipFile(fileobj=stream, mode="rb") as decoded:
                raw_digest, raw_bytes = _stream_digest(decoded)
        elif record is None or record["compression"] == "none":
            raw_digest, raw_bytes = stored_digest, stored_bytes
        else:
            raise ValueError("unknown activity artifact compression")
        after = os.fstat(stream.fileno())
        identity = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if identity(before) != identity(after):
            raise ValueError("activity artifact changed while reading")
    if record and (raw_digest != record["sha256"] or raw_bytes != record["bytes"]):
        raise ValueError("raw activity artifact differs from archive inventory")
    direct = reader.report.get("artifacts", {}).get(relative)
    if direct and (raw_digest != direct.get("sha256") or raw_bytes != direct.get("bytes")):
        raise ValueError("activity artifact differs from original backend receipt")
    if raw_digest != expected:
        raise ValueError("activity artifact digest mismatch")
    return raw_bytes


def confirmed_leakage(report, rows):
    """Check both native summation orders. Never replace the measured power."""
    import struct

    def f32(x):
        return struct.unpack("f", struct.pack("f", x))[0]

    def close(x, y):
        return math.isclose(x, y, rel_tol=1e-4, abs_tol=1e-15)

    if type(rows) is not list or not rows:
        return False
    names = set()
    serial = 0.0
    for row in rows:
        if type(row) is not dict or type(row.get("name")) is not str or not row["name"] or row["name"] in names:
            return False
        names.add(row["name"])
        for key in ("internal", "switching", "leakage", "total"):
            if type(row.get(key)) not in (int, float) or not math.isfinite(row[key]):
                return False
        if row["leakage"] < 0 or row["switching"] < 0:
            return False
        serial = f32(serial + f32(row["leakage"]))
    for key in ("internal", "switching", "total"):
        if not close(math.fsum(row[key] for row in rows), report["Total"][key]):
            return False
    grouped = math.fsum(group["leakage"] for name, group in report.items() if name != "Total")
    precise = math.fsum(row["leakage"] for row in rows)
    return (close(precise, grouped) and close(serial, grouped)
            and close(serial, report["Total"]["leakage"]))


def _power_components(report, annotation, physical_text, instances=None):
    groups = {"Sequential", "Combinational", "Clock", "Macro", "Pad", "Total"}
    if type(report) is not dict or set(report) != groups:
        raise ValueError("unexpected activity power groups")
    for name, row in report.items():
        if type(row) is not dict or set(row) != {"internal", "switching", "leakage", "total"}:
            raise ValueError("incomplete activity power components")
        for key, value in row.items():
            _number(value, "power." + name + "." + key)
        if row["switching"] < 0 or row["leakage"] < 0:
            raise ValueError("negative switching or leakage power")
        if not math.isclose(row["internal"] + row["switching"] + row["leakage"], row["total"], rel_tol=1e-4, abs_tol=1e-15):
            raise ValueError("activity power components do not sum")
    total = report["Total"]
    if any(value < 0 for value in total.values()) or total["total"] <= 0:
        raise ValueError("invalid aggregate activity power")
    for key, value in total.items():
        if not math.isclose(sum(report[group][key] for group in groups - {"Total"}), value, rel_tol=1e-4, abs_tol=1e-15):
            if key == "leakage" and instances is not None and confirmed_leakage(report, instances()):
                continue
            raise ValueError("activity power group totals disagree")
    if annotation.splitlines().count("IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1") != 1:
        raise ValueError("activity annotation did not finish")
    counts = {}
    for key in ("vcd", "unannotated"):
        matches = re.findall(r"^" + key + r"\s+(\d+)\s*$", annotation, re.MULTILINE)
        if len(matches) > 1:
            raise ValueError("duplicate activity annotation count")
        counts[key] = int(matches[0]) if matches else 0
    if annotation.count("Unannotated pins:") > 1:
        raise ValueError("duplicate unannotated pin section")
    missing = []
    if "Unannotated pins:" in annotation:
        missing = [line.strip() for line in annotation.split("Unannotated pins:", 1)[1].splitlines()
                   if line.strip() and line.strip() != "IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1"]
    if len(missing) != counts["unannotated"] or len(set(missing)) != len(missing):
        raise ValueError("unannotated pin inventory disagrees")
    physical = {}
    for line in physical_text.splitlines():
        pin, kind = line.split("\t")
        if pin in physical or not pin or kind not in {"CORE_ANTENNACELL", "CORE_WELLTAP", "CORE_SPACER", "CORE_FEEDTHROUGH"}:
            raise ValueError("invalid physical-only activity pin")
        physical[pin] = kind
    if counts["vcd"] <= 0 or any(pin not in physical for pin in missing):
        raise ValueError("required activity pins were not annotated")
    return total


def registered_power_profile(reader, snapshots, registered_profile=None):
    report = reader.report
    profile = reader.json("inputs/activity_workload.json")
    workload_id = profile.get("id")
    if type(workload_id) is not str or not re.fullmatch(r"[A-Za-z0-9_]+", workload_id):
        raise ValueError("invalid activity workload ID")
    profile_path = Path(registered_profile) if registered_profile is not None else Path(__file__).parent / "activity_workloads" / (workload_id + ".json")
    registered = activity_workloads.load_profile(profile_path)
    profile_sha = hashlib.sha256(profile_path.read_bytes()).hexdigest()
    if (registered != profile or snapshots.get("inputs/activity_workload.json") != profile_sha
            or report.get("activity_workload", {}).get("sha256") != profile_sha):
        raise ValueError("activity workload differs from its registered snapshot")
    if profile["design_top"] != report["top"]:
        raise ValueError("activity workload design top differs")
    source_tb_sha = profile["source_tb_sha256"]
    if snapshots.get("inputs/reference_tb.v") != source_tb_sha:
        raise ValueError("activity workload testbench differs from snapshot")
    if profile.get("instrumenter") != "public_gate_replay_v2":
        if registered_profile is not None:
            return profile, profile_sha
        raise ValueError("incorrect power workload version")
    for filename, expected in profile["driver_sha256"].items():
        if snapshots.get("bundle/public_power/" + filename) != expected:
            raise ValueError("power driver differs from registered source: " + filename)
    return profile, profile_sha


def power_stimulus_execution(reader, profile, *, require_complete=True):
    stage, execution, log = reader.execution("power_stimulus", require_complete=require_complete)
    corner = reader.report["effective_profile"]["corners"][0]["name"]
    argv = execution["argv"]
    if (len(argv) != 9 or argv[1:3] != ["-I", "-B"]
            or reader.relative(argv[3]) != "bundle/public_power/run.py"
            or reader.relative(argv[4]) != "corner_" + corner + "/6_final.v"
            or argv[5] != "--library" or reader.relative(argv[6]) != "inputs/cells.v"
            or argv[7] != "--out" or reader.relative(argv[8]) != profile["waveform_file"]
            or reader.relative(execution["log"]) != "power_stimulus.log"):
        raise ValueError("power stimulus command differs from registered gate replay")
    return stage, execution, log


POWER_TIMEOUT_ERROR = "power simulation wall time exhausted; measurement incomplete"


def power_wall_timeout(execution, log):
    return execution["timed_out"] or (
        execution["returncode"] == 1
        and log.rstrip().rpartition("\n")[2] == "TimeoutError: " + POWER_TIMEOUT_ERROR)


def power_window_receipt(reader, profile, log, *, evidence=None):
    window = activity_workloads.parse_window_markers(log, profile)
    receipt = json.loads(log.strip().splitlines()[-1])
    if (receipt["workload"] != profile["id"] or type(receipt["cycles"]) is not int
            or receipt["cycles"] != window["cycles"] or window["begin_cycle"] != 0
            or window["begin_ns"] != 0 or type(receipt["warmup_cycles"]) is not int
            or receipt["warmup_cycles"] < 0):
        raise ValueError("power stimulus receipt differs from registered window")
    if "window_rule" in profile:
        phases = receipt.get("phase_cycles")
        if (type(phases) is not dict or set(phases) != {"reset", "warmup", "measurement", "flush"}
                or any(type(value) is not int or value < 0 for value in phases.values())
                or phases["reset"] + phases["warmup"] != receipt["warmup_cycles"]
                or phases["measurement"] != window["cycles"] or phases["flush"] != 1
                or type(receipt.get("total_cycles")) is not int
                or receipt["total_cycles"] != sum(phases.values())):
            raise ValueError("invalid power simulation phase accounting")
        if evidence is not None:
            evidence.update(phase_cycles=phases, total_cycles=receipt["total_cycles"])
    _same(receipt["period_ns"], profile["expected_period_ns"], "stimulus period")
    _same(receipt["duration_ns"], window["duration_ns"], "stimulus duration")
    corner = reader.report["effective_profile"]["corners"][0]["name"]
    validate_streamed_artifact(reader, "corner_" + corner + "/6_final.v", receipt["netlist_sha256"])
    return window


def benchmark_energy(reader, snapshots, corner, measured, *, registered_profile=None):
    """Validate successful native evidence and derive one fixed-workload energy.

    Call only after the existing P09 design-dependency and failed-metric paths.
    The caller supplies an explicit historical registry for reference adoption;
    ordinary task grading uses the deployed manifest-bound registry.
    """
    profile, profile_sha = registered_power_profile(reader, snapshots, registered_profile)
    report = reader.report
    _, execution, functional_text = reader.execution("functional")
    if execution["returncode"] != 0 or execution.get("timed_out") is not False:
        raise ValueError("activity requires a successful functional process")
    v2 = profile.get("instrumenter") == "public_gate_replay_v2"
    original = profile["functional_profile"] if v2 else profile
    activity_workloads.validate_functional_completion(functional_text, original)
    window = activity_workloads.parse_window_markers(functional_text, original)
    log_evidence = {"functional_log_sha256": execution["log_sha256"]}
    if v2:
        _, power_run, power_text = power_stimulus_execution(reader, profile)
        if power_run["returncode"] != 0:
            raise ValueError("power workload did not complete")
        window = power_window_receipt(reader, profile, power_text, evidence=log_evidence)
        log_evidence["power_log_sha256"] = power_run["log_sha256"]
    activity = reader.json("activity_result.json")
    if activity != report.get("stages", {}).get("activity"):
        raise ValueError("activity result differs from backend report")
    checks = activity.get("checks", {})
    required = {"clock_period_and_edges", "reset_inactive", "unknown_activity_within_policy", "expected_duration"}
    if (activity.get("passed") is not True or activity.get("complete") is not True
            or set(checks) != required or any(value is not True for value in checks.values())):
        raise ValueError("activity evidence did not fully pass")
    if activity.get("window") != window or activity.get("scope") != profile["dut_scope"]:
        raise ValueError("activity window or scope differs from power stimulus")
    period = _number(profile["expected_period_ns"], "period", positive=True)
    duration = _number(activity.get("duration_ns"), "duration", positive=True)
    cycles = window.get("cycles")
    if type(cycles) is not int or cycles <= 0:
        raise ValueError("invalid activity cycle count")
    _same(duration, window["duration_ns"], "window duration")
    _same(duration, cycles * period, "cycle duration")
    _same(activity["clock"]["expected_period_ns"], period, "clock period")
    if activity["clock"]["signal"] != profile["dut_scope"] + "." + profile["clock_signal"]:
        raise ValueError("activity clock signal differs")
    edges = tuple(activity["clock"].get(kind) for kind in ("rising_edges", "falling_edges"))
                                                                        
                                                                          
    if (any(type(value) is not int for value in edges)
            or edges not in ((cycles, cycles), (cycles - 1, cycles), (cycles, cycles - 1))):
        raise ValueError("activity clock edge count differs")
    preparation = activity["preparation"]
    for key in ("begin_ns", "end_ns", "duration_ns"):
        _same(preparation[key], window[key], "prepared " + key)
    if v2:
        validate_streamed_artifact(reader, profile["waveform_file"], preparation["source_sha256"])
    waveform_sha = activity["vcd_sha256"]
    if preparation["vcd_sha256"] != waveform_sha:
        raise ValueError("prepared waveform identity differs")
    validate_streamed_artifact(reader, "activity_window.vcd", waveform_sha)
    _, power_execution, power_log = reader.execution("metrics_" + corner)
    if (power_execution["returncode"] != 0
            or power_log.splitlines().count("IC_ATLAS_ACTIVITY_POWER_DONE=1") != 1):
        raise ValueError("activity power process did not finish successfully")
    directory = "activity_power_" + corner
    total = _power_components(reader.json(directory + "/power.json"),
        reader.read(directory + "/activity_annotation.txt").decode("utf-8"),
        reader.read(directory + "/activity_physical_pins.tsv").decode("utf-8"),
        lambda: reader.json(directory + "/instance_power.json"))
    power = _number(measured["power_mw"], "power_mw", positive=True)
    _same(power, total["total"] * 1000, "raw power")
    energy = power * duration / 1000
    _number(energy, "benchmark_energy_nj", positive=True)
    return {"benchmark_energy_nj": energy, "activity_duration_ns": duration,
            "activity_cycles": cycles, "activity_period_ns": period, "benchmark_work_units": 1,
            "activity_internal_energy_nj": total["internal"] * duration,
            "activity_switching_energy_nj": total["switching"] * duration,
            "activity_leakage_energy_nj": total["leakage"] * duration,
            "setup_meets_activity_clock": measured["wns_ns"] >= 0}, {
        "schema_version": 1, "measurement_policy": VERSION if v2 else "same-window-benchmark-energy-v1",
        "work_unit": "one_complete_fixed_benchmark_window", "workload_id": profile["id"],
        "workload_sha256": profile_sha, "waveform_sha256": waveform_sha,
        **log_evidence, "corner": corner,
        "power_interpretation": "Fixed grading-clock zero-delay benchmark estimate; not energy at effcp or signoff energy.",
    }
