#!/usr/bin/env python3
"""Measure benchmark activity power from a previously verified ODB archive."""

import argparse
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent


def digest(path):
    sha = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            sha.update(chunk)
    return sha.hexdigest()


def read_json(path):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result

    return json.loads(Path(path).read_text(), object_pairs_hook=pairs,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(value)))


def parse_power_report(path, annotation_path, physical_pins=None):
    report = read_json(path)
    expected = {"Sequential", "Combinational", "Clock", "Macro", "Pad", "Total"}
    if set(report) != expected:
        raise ValueError("unexpected power report groups")
    for name, row in report.items():
        if set(row) != {"internal", "switching", "leakage", "total"}:
            raise ValueError("incomplete power components: " + name)
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in row.values()):
            raise ValueError("invalid power component")
        if not math.isclose(sum(row[k] for k in ("internal", "switching", "leakage")),
                            row["total"], rel_tol=1e-4, abs_tol=1e-15):
            raise ValueError("inconsistent power components")
                                                                                
        if row["switching"] < 0 or row["leakage"] < 0:
            raise ValueError("negative switching or leakage power: " + name)
    total = report["Total"]
    if any(total[k] < 0 for k in total) or total["total"] <= 0:
        raise ValueError("negative aggregate component or nonpositive total power")
    for key, value in total.items():
        if not math.isclose(sum(report[g][key] for g in expected - {"Total"}),
                            value, rel_tol=1e-4, abs_tol=1e-15):
            if key == "leakage":
                if __package__:
                    from .activity_evidence import confirmed_leakage
                else:
                    from activity_evidence import confirmed_leakage
                if confirmed_leakage(report, read_json(Path(path).with_name("instance_power.json"))):
                    continue
            raise ValueError("power group totals disagree")
    text = Path(annotation_path).read_text()
    if text.splitlines().count("IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1") != 1:
        raise ValueError("activity coverage report incomplete")
    counts = {}
    for key in ("vcd", "unannotated"):
        values = re.findall(r"^" + key + r"\s+(\d+)\s*$", text, re.MULTILINE)
        if len(values) > 1:
            raise ValueError("duplicate activity coverage count")
        counts[key] = int(values[0]) if values else 0
    missing = []
    if "Unannotated pins:" in text:
        missing = [line.strip() for line in text.split("Unannotated pins:", 1)[1].splitlines()
                   if line.strip() and line.strip() != "IC_ATLAS_ACTIVITY_ANNOTATION_DONE=1"]
    if len(missing) != counts["unannotated"] or len(set(missing)) != len(missing):
        raise ValueError("incomplete unannotated pin inventory")
    physical = {}
    if physical_pins:
        for line in Path(physical_pins).read_text().splitlines():
            pin, kind = line.split("\t")
            if kind not in {"CORE_ANTENNACELL", "CORE_WELLTAP", "CORE_SPACER", "CORE_FEEDTHROUGH"} or pin in physical:
                raise ValueError("invalid physical-only pin inventory")
            physical[pin] = kind
    required_missing = [pin for pin in missing if pin not in physical]
    counts["exempted_physical_pins"] = len(missing) - len(required_missing)
    counts["required_unannotated"] = len(required_missing)
    if counts["vcd"] <= 0 or required_missing:
        raise ValueError("incomplete activity annotation: " + json.dumps(counts))
    return {"power_mw": total["total"] * 1000, "components_w": total,
            "groups_w": report, "annotation": counts}


def archive_file(root, relative):
    plain = root / relative
    candidates = [p for p in (plain, Path(str(plain) + ".gz")) if p.is_file()]
    if len(candidates) != 1:
        raise ValueError("missing or ambiguous archived file: " + str(plain))
    return candidates[0]


def measure(args):
    import verify as backend
    from activity_workloads import (load_profile, instrument_testbench, parse_window_markers,
                                    validate_functional_completion)
    from activity_validation import prepare_activity_window, validate_activity

    output = args.output.absolute()
    output.mkdir(parents=True, exist_ok=False)
    result = {"schema_version": 1, "measurement_version": "benchmark-activity-power-v1",
              "input_loading_revision": "archive-cells-fallback-v1",
              "complete": False, "passed": False, "inputs": [], "stages": {}, "errors": []}
    try:
        profile = load_profile(args.workload)
        result["workload"] = profile
        result["workload_sha256"] = digest(args.workload)
        prior_path = args.backend_dir / "result.json"
        prior = backend.read_json(prior_path)
        if prior.get("complete") is not True or prior.get("passed") is not True:
            raise ValueError("source backend verification is not complete and passed")
        if prior.get("top") != profile.get("design_top"):
            raise ValueError("workload and archived design top differ")
        result["source_backend"] = {"path": str(prior_path), "sha256": digest(prior_path),
                                    "odb_sha256": prior["odb_sha256"]}
        result["measurement_inputs_id"] = args.measurement_inputs_id
        corners = prior["effective_profile"]["corners"]
        if len(corners) != 1:
            raise ValueError("this activity workload currently requires one measurement corner")
        corner = corners[0]["name"]
        result["corner"] = corner
        frozen = output / "inputs"
        frozen.mkdir()
        copied = {}

        def copy_input(relative, expected=None):
            source = archive_file(args.backend_dir, relative)
            name = Path(relative).name
            target = frozen / name
            backend.snapshot(source, target, result["inputs"], decompress=source.suffix == ".gz")
            if expected is not None and digest(target) != expected:
                raise ValueError("archived input hash mismatch: " + relative)
            copied[name] = target
            return target

        names = ("design.odb", "measure.sdc", "tech_lef.tlef", "cell_lef.lef", "cells.v", corner + ".lib")
        for name in names:
            entries = [r for r in prior["inputs"] if Path(r["snapshot"]).parts[-2:] == ("inputs", name)]
            if name == "cells.v" and not entries and getattr(args, "cells", None) is not None:
                if any((args.backend_dir / ("inputs/" + name + suffix)).exists() for suffix in ("", ".gz")):
                    raise ValueError("unmanifested archived cells library cannot be overridden")
                expected = args.expected_cells_sha256
                if not isinstance(expected, str) or not re.fullmatch(r"[a-f0-9]{64}", expected):
                    raise ValueError("fallback cells library requires an explicit SHA256")
                target = frozen / name
                backend.snapshot(args.cells, target, result["inputs"])
                if digest(target) != expected:
                    raise ValueError("fallback cells library hash mismatch")
                copied[name] = target
                result["cells_fallback"] = {"source": str(args.cells), "sha256": expected,
                                            "reason": "original backend omitted functional library"}
                continue
            if len(entries) != 1:
                raise ValueError("missing unique source identity: " + name)
            copy_input("inputs/" + name, entries[0]["snapshot_sha256"])
        if digest(copied["design.odb"]) != prior["odb_sha256"]:
            raise ValueError("source ODB identity differs")
        metric_log = args.backend_dir / ("metrics_" + corner + ".log")
        markers = backend.parse_markers(metric_log.read_text(), "IC_ATLAS_METRIC=")
        spef_hash = markers.get("grader_spef_sha256", "")
        if not re.fullmatch(r"[a-f0-9]{64}", spef_hash):
            raise ValueError("missing original extracted parasitic identity")
        copy_input("corner_" + corner + "/grader_extract.spef", spef_hash)
        tb = backend.snapshot(args.testbench, frozen / "reference_tb.v", result["inputs"])
        defines = (backend.functional_arguments(args.functional_config, frozen, result["inputs"])
                   if getattr(args, "functional_config", None) is not None else [])
        instrumented = output / "activity_tb.v"
        instrumented.write_bytes(instrument_testbench(tb.read_bytes(), profile))
        result["instrumented_tb_sha256"] = digest(instrumented)
        module_files = [HERE / "activity_power.tcl", HERE / "activity_power.py",
                        HERE / "activity_prepare.tcl", HERE / "activity_measure.tcl",
                        backend.BASE / "netlist_derivation_procs.tcl",
                        HERE / "activity_validation.py", HERE / "activity_workloads/__init__.py",
                        HERE / "verify.py", HERE / "activity_vcd_namespace.py"]
        result["measurement_sources"] = {str(path): digest(path) for path in module_files}
        env = {key: value for key, value in os.environ.items()
               if key in ("PATH", "LD_LIBRARY_PATH", "LANG", "LC_ALL", "TMPDIR", "PYTHONPATH")}
        env["PATH"] = "/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:/OpenROAD-flow-scripts/tools/install/yosys/bin:" + env.get("PATH", "/usr/bin:/bin")
        env.update(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1")
        tools = {}
        for tool in ("openroad", "iverilog", "vvp", "yosys"):
            binary = shutil.which(tool, path=env["PATH"])
            if not binary:
                raise ValueError("required tool unavailable: " + tool)
            tools[tool] = {"path": binary, "sha256": digest(Path(binary).resolve())}
        result["tools"] = tools
        if tools["openroad"]["sha256"] != prior["tools"]["openroad"]["sha256"]:
            raise ValueError("OpenROAD binary differs from original extraction")

        def run(name, argv, timeout=3600):
            receipt, text = backend.run_command(argv, output, env, timeout, output / (name + ".log"))
            result["stages"][name] = receipt
            if receipt["returncode"] != 0 or receipt["timed_out"] or receipt.get("output_error"):
                raise ValueError("measurement stage failed: " + name)
            return text

        helper = backend.BASE / "netlist_derivation_procs.tcl"
        env.update(EDB_POWER_INPUTS=str(frozen), EDB_POWER_TOP=prior["top"], EDB_POWER_CORNER=corner,
                   EDB_POWER_OUTPUT=str(output), EDB_POWER_HELPER=str(helper), IC_ATLAS_ACTIVITY_CONNECTIVITY="1")
        run("derive_netlist", ["openroad", "-no_init", "-exit", HERE / "activity_prepare.tcl"])
        derived = output / "derived.v"
        result["netlist_sha256"] = digest(derived)
        run("functional_compile", ["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0",
                                   *defines, "-s", profile["tb_top"], "-o", output / "functional.vvp",
                                   derived, instrumented, copied["cells.v"]], args.functional_timeout)
        functional = run("functional", ["vvp", output / "functional.vvp"], args.functional_timeout)
        result["functional"] = validate_functional_completion(functional, profile)
        window = parse_window_markers(functional, profile)
        result["window"] = window
        validation_profile = dict(profile)
        if profile.get("window_policy") == "operation":
            validation_profile["expected_window_cycles"] = window["cycles"]
        activity = output / "window.vcd"
        result["activity_preparation"] = prepare_activity_window(
            output / profile.get("waveform_file", "activity.vcd"), activity, validation_profile,
            window["begin_ns"], window["end_ns"], ports_path=output / "derived.v.ports.txt")
        checked = validate_activity(activity, validation_profile, connectivity_path=output / "derived.v.connectivity.json")
        result["activity"] = checked
        if checked.get("passed") is not True:
            raise ValueError("activity waveform failed validation")
        env.update(EDB_ACTIVITY_VCD=str(activity), EDB_ACTIVITY_SCOPE=profile["dut_scope"],
                   IC_ATLAS_ACTIVITY_PERIOD_NS=str(profile["expected_period_ns"]),
                   IC_ATLAS_ACTIVITY_CLOCK_PORT=profile["clock_signal"])
        run("activity_power", ["openroad", "-no_init", "-exit", HERE / "activity_measure.tcl"])
        result.update(parse_power_report(output / "power/power.json", output / "power/activity_annotation.txt",
                                         output / "power/activity_physical_pins.tsv"))
        duration = checked["duration_ns"]
        result["window_energy_nj"] = result["power_mw"] * duration / 1000
        result["changed_inputs"] = [r["source"] for r in result["inputs"]
                                    if digest(r["source"]) != r["source_sha256"]
                                    or digest(r["snapshot"]) != r["snapshot_sha256"]]
        if result["changed_inputs"]:
            raise ValueError("measurement inputs changed")
        if (digest(args.workload) != result["workload_sha256"]
                or any(digest(path) != sha for path, sha in result["measurement_sources"].items())):
            raise ValueError("measurement code or workload changed")
        result.update(complete=True, passed=True)
    except (OSError, ValueError, TypeError, KeyError) as error:
        result["errors"].append(str(error))
    (output / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"output": str(output), "passed": result["passed"],
                      "power_mw": result.get("power_mw"), "errors": result["errors"]}))
    return 0 if result["passed"] else 1


def resume_power(args):
    """Resume STA using the hash-bound successful simulation and waveform."""
    import verify as backend
    from activity_workloads import load_profile, validate_functional_completion

    source = args.resume_from.resolve(strict=True)
    if digest(source) != args.resume_source_sha256:
        raise ValueError("partial measurement identity differs")
    result = read_json(source)
    if (result.get("errors") != ["measurement stage failed: activity_power"]
            or result.get("activity", {}).get("passed") is not True
            or result.get("functional", {}).get("passed") is not True):
        raise ValueError("resumption requires successful simulation and validated activity")
    profile = load_profile(args.workload)
    if (digest(args.workload) != result["workload_sha256"]
            or args.measurement_inputs_id != result["measurement_inputs_id"]
            or digest(args.backend_dir / "result.json") != result["source_backend"]["sha256"]):
        raise ValueError("resumption workload or source backend differs")
    for entry in result["inputs"]:
        if (digest(entry["source"]) != entry["source_sha256"]
                or digest(entry["snapshot"]) != entry["snapshot_sha256"]):
            raise ValueError("partial measurement inputs changed")
    for name in ("derive_netlist", "functional_compile", "functional"):
        if result["stages"][name]["returncode"] != 0 or result["stages"][name]["timed_out"]:
            raise ValueError("cannot reuse unsuccessful stage: " + name)
    if digest(source.parent / "window.vcd") != result["activity"]["vcd_sha256"]:
        raise ValueError("validated waveform changed")
    validate_functional_completion((source.parent / "functional.log").read_text(), profile)
    output = args.output.absolute()
    shutil.copytree(source.parent, output)
    (output / "result.json").rename(output / "previous_result.json")
    if (output / "power").exists():
        (output / "power").rename(output / "previous_power")
    result["resumed_execution"] = {"result_path": str(source), "result_sha256": digest(source),
        "retained_result": str(output / "previous_result.json"),
        "measurement_sources": dict(result["measurement_sources"]),
        "reused_stages": ["derive_netlist", "functional_compile", "functional", "activity"],
        "reason": "repeat only STA after correcting VCD instance-name transport"}
    for entry in result["inputs"]:
        entry["snapshot"] = str(output / "inputs" / Path(entry["snapshot"]).name)
    modules = [HERE / name for name in ("activity_power.tcl", "activity_power.py", "activity_prepare.tcl",
               "activity_measure.tcl", "activity_validation.py", "activity_workloads/__init__.py",
               "verify.py", "activity_vcd_namespace.py")]
    modules.append(backend.BASE / "netlist_derivation_procs.tcl")
    result["measurement_sources"] = {str(path): digest(path) for path in modules}
    env = {key: value for key, value in os.environ.items()
           if key in ("PATH", "LD_LIBRARY_PATH", "LANG", "LC_ALL", "TMPDIR", "PYTHONPATH")}
    env["PATH"] = "/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:" + env.get("PATH", "/usr/bin:/bin")
    binary = Path(shutil.which("openroad", path=env["PATH"]))
    if digest(binary.resolve()) != result["tools"]["openroad"]["sha256"]:
        raise ValueError("resumption OpenROAD differs")
    env.update(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", EDB_POWER_INPUTS=str(output / "inputs"),
        EDB_POWER_TOP=profile["design_top"], EDB_POWER_CORNER=result["corner"], EDB_POWER_OUTPUT=str(output),
        EDB_ACTIVITY_VCD=str(output / "window.vcd"), EDB_ACTIVITY_SCOPE=profile["dut_scope"],
        IC_ATLAS_ACTIVITY_PERIOD_NS=str(profile["expected_period_ns"]),
        IC_ATLAS_ACTIVITY_CLOCK_PORT=profile["clock_signal"])
    receipt, _ = backend.run_command([binary, "-no_init", "-exit", HERE / "activity_measure.tcl"],
                                     output, env, 3600, output / "activity_power_resumed.log")
    result.update(complete=False, passed=False, errors=[])
    result["stages"]["activity_power"] = receipt
    try:
        if receipt["returncode"] != 0 or receipt["timed_out"] or receipt.get("output_error"):
            raise ValueError("measurement stage failed: activity_power")
        result.update(parse_power_report(output / "power/power.json", output / "power/activity_annotation.txt",
                                         output / "power/activity_physical_pins.tsv"))
        result["window_energy_nj"] = result["power_mw"] * result["activity"]["duration_ns"] / 1000
        result["changed_inputs"] = [row["source"] for row in result["inputs"]
            if digest(row["source"]) != row["source_sha256"] or digest(row["snapshot"]) != row["snapshot_sha256"]]
        if result["changed_inputs"]:
            raise ValueError("resumed measurement inputs changed")
        result.update(complete=True, passed=True)
    except (OSError, ValueError, TypeError, KeyError) as error:
        result["errors"].append(str(error))
    (output / "result.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    print(json.dumps({"output": str(output), "passed": result["passed"], "power_mw": result.get("power_mw")}))
    return 0 if result["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--power-report", type=Path)
    parser.add_argument("--annotation-report", type=Path)
    parser.add_argument("--physical-pins", type=Path)
    parser.add_argument("--backend-dir", type=Path)
    parser.add_argument("--testbench", type=Path)
    parser.add_argument("--functional-config", type=Path)
    parser.add_argument("--functional-timeout", type=int, default=3600)
    parser.add_argument("--workload", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--measurement-inputs-id")
    parser.add_argument("--resume-from", type=Path)
    parser.add_argument("--resume-source-sha256")
    parser.add_argument("--cells", type=Path, help="trusted library for an archive without a cells.v manifest entry")
    parser.add_argument("--expected-cells-sha256", help="fixed-input SHA256 required with --cells")
    args = parser.parse_args()
    if args.functional_timeout <= 0:
        parser.error("--functional-timeout must be positive")
    if (args.cells is None) != (args.expected_cells_sha256 is None):
        parser.error("--cells and --expected-cells-sha256 must be supplied together")
    if (args.resume_from is None) != (args.resume_source_sha256 is None):
        parser.error("--resume-from and --resume-source-sha256 must be supplied together")
    if args.expected_cells_sha256 is not None and not re.fullmatch(r"[a-f0-9]{64}", args.expected_cells_sha256):
        parser.error("--expected-cells-sha256 must be a lowercase SHA256 digest")
    if args.power_report:
        try:
            print(parse_power_report(args.power_report, args.annotation_report, args.physical_pins)["power_mw"])
            return 0
        except (OSError, ValueError, TypeError, KeyError) as error:
            print(str(error), file=sys.stderr)
            return 1
    if not all((args.backend_dir, args.testbench, args.workload, args.output)):
        parser.error("measurement requires --backend-dir, --testbench, --workload and --output")
    return resume_power(args) if args.resume_from else measure(args)


if __name__ == "__main__":
    sys.exit(main())
