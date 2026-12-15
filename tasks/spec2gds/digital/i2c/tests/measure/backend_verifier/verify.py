#!/usr/bin/env python3
"""Run mandatory physical checks on one copied, immutable ODB snapshot.

The caller supplies a trusted profile, SDC, top name, and optionally a hidden
testbench. This command verifies one design; it does not change OTQ scores.
"""

import argparse
import gzip
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import time
import zlib

if __package__:
    from . import activity_evidence, checkpoint_checks, private_regression, static_ir, i2c_performance
else:
    import activity_evidence
    import checkpoint_checks
    import private_regression
    import static_ir
    import i2c_performance


HERE = Path(__file__).resolve().parent
BASE = HERE / "base" if (HERE / "base").is_dir() else HERE.parent / "templates/grader_orfs/authored_assets"
BASE_FILES = ("endorse_odb.sh", "endorse_signoff.tcl",
              "extract_metrics.tcl", "netlist_derivation_procs.tcl", "restore_bus_ports.py")
RESOURCE_KEYS = ("tech_lef", "cell_lef", "cell_gds", "klayout_tech",
                 "drc_deck", "lvs_deck", "cell_cdl", "rcx_rules", "rc_setup_tcl")
STAGES = ("trusted_odb", "endorse", "metrics", "power", "geometry_export", "connectivity",
          "lvs", "functional")
PROFILE_KEYS = set(RESOURCE_KEYS) | {
    "schema_version", "platform_dir", "gds_utils", "corners", "power_nets",
    "ground_nets", "power_voltage", "setup_policy", "ir_drop_max_mv", "timeouts",
}
BASE_FLAGS = ("placement_complete", "placement_legal", "route_complete",
              "parasitics_valid", "hold_tool_ok", "hold_clean", "drv_tool_ok",
              "drv_clean", "antenna_tool_ok", "antenna_clean", "gds_build_ok",
              "drc_tool_ok")
METRICS = ("wns_ns", "effcp_ns", "chip_area_um2", "die_area_um2",
           "core_area_um2", "power_mw", "cell_count", "drc_count")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.$/-]*\Z")
LOG_LIMIT = 64 * 1024 * 1024
OLD_SIGNOFF_CALL = '''IC_ATLAS_ODB="$ODB" IC_ATLAS_ENDORSE_OUT="$OUT" PLATFORM_DIR="$PDK" \\
    openroad -no_init -exit "$GRADER_DIR/endorse_signoff.tcl" > "$SIGN_LOG" 2>&1 || true'''
NEW_SIGNOFF_CALL = '''SIGNOFF_PROCESS_RC=0
IC_ATLAS_ODB="$ODB" IC_ATLAS_ENDORSE_OUT="$OUT" PLATFORM_DIR="$PDK" \\
    openroad -no_init -exit "$GRADER_DIR/endorse_signoff.tcl" > "$SIGN_LOG" 2>&1 || SIGNOFF_PROCESS_RC=$?
printf 'IC_ATLAS_PROCESS=signoff_rc=%s\\n' "$SIGNOFF_PROCESS_RC"'''


class VerificationError(ValueError):
    pass


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise VerificationError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(path):
    def invalid(value):
        raise VerificationError(f"non-finite JSON value: {value}")
    return json.loads(Path(path).read_text(), object_pairs_hook=unique_object,
                      parse_constant=invalid)


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def validate_profile(config):
    if not isinstance(config, dict) or set(config) != PROFILE_KEYS:
        raise VerificationError("profile has missing or unknown fields")
    if type(config["schema_version"]) is not int or config["schema_version"] != 1:
        raise VerificationError("unsupported profile schema")
    for key in RESOURCE_KEYS + ("platform_dir", "gds_utils"):
        if not isinstance(config[key], str) or not config[key] or "\x00" in config[key]:
            raise VerificationError(f"invalid path: {key}")
    nets = []
    for key in ("power_nets", "ground_nets"):
        values = config[key]
        if not isinstance(values, list) or not values:
            raise VerificationError(f"{key} must be nonempty")
        for value in values:
            if not isinstance(value, str) or not NAME.fullmatch(value):
                raise VerificationError(f"invalid supply net: {value!r}")
        nets.extend(values)
    if len(nets) != len(set(nets)):
        raise VerificationError("duplicate or overlapping supply nets")
    if not finite(config["power_voltage"]) or config["power_voltage"] <= 0:
        raise VerificationError("power_voltage must be finite and positive")
    if config["setup_policy"] not in ("metric", "required"):
        raise VerificationError("setup_policy must be metric or required")
    ir_limit = config["ir_drop_max_mv"]
    if ir_limit is not None and (not finite(ir_limit) or ir_limit < 0):
        raise VerificationError("ir_drop_max_mv must be null or finite nonnegative")
    corners = config["corners"]
    if not isinstance(corners, list) or not corners:
        raise VerificationError("at least one timing corner is required")
    names = []
    for corner in corners:
        if not isinstance(corner, dict) or set(corner) != {"name", "liberty"}:
            raise VerificationError("invalid timing corner")
        if not isinstance(corner["name"], str) or not re.fullmatch(r"[A-Za-z0-9_-]+", corner["name"]):
            raise VerificationError("invalid corner name")
        if not isinstance(corner["liberty"], str) or not corner["liberty"]:
            raise VerificationError("invalid corner liberty")
        names.append(corner["name"])
    if len(names) != len(set(names)):
        raise VerificationError("duplicate timing corner")
    limits = config["timeouts"]
    if not isinstance(limits, dict) or set(limits) != set(STAGES):
        raise VerificationError("timeouts must name every stage")
    if any(type(v) is not int or not 1 <= v <= 86400 for v in limits.values()):
        raise VerificationError("timeouts must be positive bounded integers")
    return config


def parse_markers(text, prefix):
    result = {}
    for line in text.splitlines():
        if not line.startswith(prefix):
            continue
        key, sep, value = line[len(prefix):].partition("=")
        if not sep or not key or key in result:
            raise VerificationError(f"malformed or duplicate marker: {line}")
        result[key] = value
    return result


def numeric_markers(text, required):
    raw = parse_markers(text, "IC_ATLAS_METRIC=")
    result = {}
    for key in required:
        try:
            value = float(raw[key])
        except (ValueError, KeyError) as error:
            raise VerificationError(f"missing or invalid metric: {key}") from error
        if not math.isfinite(value):
            raise VerificationError(f"non-finite metric: {key}")
        result[key] = value
    return result


def baseline_result(text, rc):
    processes = parse_markers(text, "IC_ATLAS_PROCESS=")
    if not re.fullmatch(r"[0-9]+", processes.get("signoff_rc", "")):
        raise VerificationError("missing inner OpenROAD process status")
    flags = parse_markers(text, "IC_ATLAS_SIGNOFF=")
    missing = [key for key in BASE_FLAGS if flags.get(key) not in ("0", "1")]
    if missing:
        raise VerificationError(f"missing backend results: {missing}")
    if text.splitlines().count("IC_ATLAS_INFO=endorse_signoff_done=1") != 1:
        raise VerificationError("signoff did not terminate exactly once")
    checks = {}
    for key in ("flow:completed", "flow:drc_clean", "signoff:clean"):
        matches = re.findall(r"^IC_ATLAS_CHECK=(PASS|FAIL):" + re.escape(key) + r"$", text, re.M)
        if len(matches) != 1:
            raise VerificationError(f"missing or duplicate gate: {key}")
        checks[key] = matches[0] == "PASS"
    metrics = numeric_markers(text, ("route_drc_count", "unrouted_multipin"))
    passed = (rc == 0 and processes["signoff_rc"] == "0" and all(value == "1" for value in flags.values())
              and all(checks.values()) and all(v == 0 for v in metrics.values()))
    return {"passed": passed, "complete": True, "checks": checks,
            "flags": flags, "metrics": metrics, "processes": processes}


def adapt_endorse_script(text):
    if text.count(OLD_SIGNOFF_CALL) != 1:
        raise VerificationError("unsupported inherited signoff invocation")
    return text.replace(OLD_SIGNOFF_CALL, NEW_SIGNOFF_CALL, 1)


def adapt_signoff_tcl(text):
    for name, variable in (("hold", "hold_rpt"), ("drv", "drv")):
        old = f'''  catch {{ set {variable} [sta::redirect_string_end] }}
  if {{${name}_rc}} {{'''
        new = f'''  set {name}_read_rc [catch {{ set {variable} [sta::redirect_string_end] }} {name}_read_err]
  if {{${name}_read_rc}} {{
    puts "IC_ATLAS_INFO={name}_readback_err=${name}_read_err"
  }}
  if {{${name}_rc || ${name}_read_rc}} {{'''
        if text.count(old) != 1:
            raise VerificationError(f"unsupported inherited {name} readback block")
        text = text.replace(old, new, 1)
    return text


def tcl_list(values):
    escapes = {"\\": "\\\\", '"': '\\"', "$": "\\$", "[": "\\[", "]": "\\]",
               "\n": "\\n", "\r": "\\r", "\t": "\\t"}
    return " ".join('"' + "".join(escapes.get(char, char) for char in value) + '"'
                    for value in values)


def metric_result(text, rc, setup_policy):
    measured = numeric_markers(text, METRICS + ("parasitics_valid", "grader_spef_bytes"))
    valid = (rc == 0 and measured["parasitics_valid"] == 1 and measured["grader_spef_bytes"] > 0
             and all(measured[key] > 0 for key in
                     ("effcp_ns", "chip_area_um2", "die_area_um2", "core_area_um2", "cell_count"))
             and measured["cell_count"].is_integer() and measured["power_mw"] >= 0
             and measured["drc_count"] == 0)
    setup_ok = setup_policy == "metric" or measured["wns_ns"] >= 0
    return {"passed": valid and setup_ok, "complete": True, "metrics": measured,
            "setup_policy": setup_policy, "setup_meets_sdc": measured["wns_ns"] >= 0}


def functional_result(text, rc, policy=None, *, timed_out=False):
    if policy is not None:
        grouped = checkpoint_checks.parse_functional(text, rc, policy, timed_out=timed_out, legacy=False)
        return {"passed": grouped["complete"] and all(row["state"] == "PASS" for row in grouped["groups"]),
                "complete": grouped["complete"], "metrics": grouped.get("metrics", {}),
                "functional_groups": grouped}
    metrics = numeric_markers(text, ("pass_count", "total_count"))
    pc, tc = metrics["pass_count"], metrics["total_count"]
    if pc != int(pc) or tc != int(tc) or not 0 <= pc <= tc or tc <= 0:
        raise VerificationError("invalid functional test counts")
    return {"passed": rc == 0 and pc == tc, "complete": True, "metrics": metrics}


def run_command(argv, cwd, env, timeout, log):
    start = time.monotonic()
    log = Path(log)
    timed_out = False
    with log.open("xb") as stream:
        proc = subprocess.Popen([str(v) for v in argv], cwd=cwd, env=env,
                                stdout=stream, stderr=subprocess.STDOUT,
                                start_new_session=True)
        try:
            rc = proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            os.killpg(proc.pid, signal.SIGKILL)
            rc = proc.wait()
    receipt = {"argv": [str(v) for v in argv], "returncode": rc,
               "timed_out": timed_out, "elapsed_s": time.monotonic() - start,
               "log": str(log), "log_sha256": sha256(log)}
    if log.stat().st_size > LOG_LIMIT:
        receipt["output_error"] = "log exceeds parsing limit; raw log retained"
        return receipt, ""
    return receipt, log.read_text(errors="replace")


def checked_module_result(path, receipt, expected_hashes, required_checks):
    data = read_json(path)
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise VerificationError("invalid module result schema")
    if type(data.get("complete")) is not bool or type(data.get("passed")) is not bool:
        raise VerificationError("module result lacks boolean terminal status")
    checks = data.get("checks")
    if not isinstance(checks, dict) or any(type(checks.get(k)) is not bool for k in required_checks):
        raise VerificationError("module result lacks required checks")
    if any(data.get(k) != v for k, v in expected_hashes.items()):
        raise VerificationError("module result input identity mismatch")
    if data["passed"] and (not data["complete"] or not all(checks[k] for k in required_checks)):
        raise VerificationError("inconsistent module PASS")
    data["passed"] = bool(data["passed"] and receipt["returncode"] == 0
                          and not receipt["timed_out"] and not receipt.get("output_error"))
    return data


def snapshot(source, target, provenance, decompress=False):
    source = Path(source).resolve(strict=True)
    if not source.is_file():
        raise VerificationError(f"not a regular file: {source}")
    before = source.stat()
    source_hash = sha256(source)
    opener = gzip.open if decompress else open
    try:
        with opener(source, "rb") as fi, target.open("xb") as fo:
            shutil.copyfileobj(fi, fo, 1024 * 1024)
    except (EOFError, gzip.BadGzipFile, zlib.error) as error:
        raise VerificationError(f"invalid compressed ODB: {source}") from error
    target.chmod(0o400)
    after = source.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise VerificationError(f"input changed while copying: {source}")
    if sha256(source) != source_hash:
        raise VerificationError(f"input changed while copying: {source}")
    provenance.append({"source": str(source), "source_sha256": source_hash,
                       "snapshot": str(target), "snapshot_sha256": sha256(target)})
    return target


def load_activity_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verify(args):
    output = args.output.absolute()
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    report = {"schema_version": 1, "verifier_version": "backend-v1",
              "passed": False, "complete": False, "top": args.top,
              "profile": str(args.profile.resolve()), "checks": {},
              "functional_verification": {"requested": bool(args.testbench), "status": "NOT_RUN"},
              "stages": {}, "inputs": [], "errors": []}
    env = {key: value for key, value in os.environ.items()
           if key in ("PATH", "LD_LIBRARY_PATH", "LANG", "LC_ALL", "TMPDIR")}
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "QT_QPA_PLATFORM": "offscreen"})
    env["PATH"] = "/OpenROAD-flow-scripts/tools/install/OpenROAD/bin:/OpenROAD-flow-scripts/tools/install/yosys/bin:" + env.get("PATH", "/usr/bin:/bin")

    invalid_wiring = False

    def stage(name, argv, stage_env, timeout, parser):
        if invalid_wiring:
            result = {"passed": False, "complete": False,
                      "error": "invalid wire terminal references", "blocked_by": "trusted_odb"}
            report["stages"][name] = result
            return result
        receipt = None
        try:
            receipt, text = run_command(argv, output, stage_env, timeout, output / f"{name}.log")
            result = parser(text, receipt)
            result["execution"] = receipt
            if receipt["timed_out"] or receipt.get("output_error"):
                result["passed"] = False
                result["complete"] = False
            report["stages"][name] = result
        except (OSError, ValueError, TypeError, KeyError) as error:
            report["stages"][name] = {"passed": False, "complete": False, "error": str(error)}
            if receipt is not None:
                report["stages"][name]["execution"] = receipt
        return report["stages"][name]

    try:
        config = validate_profile(read_json(args.profile))
        if not NAME.fullmatch(args.top):
            raise VerificationError("invalid top name")
        platform = Path(args.platform_dir or config["platform_dir"]).resolve(strict=True)
        report["effective_profile"] = config
        report["platform_dir"] = str(platform)
        for tool in (("openroad", "klayout", "bash", "iverilog", "vvp") if args.testbench
                     else ("openroad", "klayout", "bash")):
            found = shutil.which(tool, path=env["PATH"])
            if not found:
                raise VerificationError(f"required tool unavailable: {tool}")
            report.setdefault("tools", {})[tool] = {"path": found, "sha256": sha256(Path(found).resolve())}
        frozen = output / "inputs"
        frozen.mkdir()
        activity_path = getattr(args, "activity_workload", None)
        if activity_path is None:
            adjacent = args.profile.parent / "activity_workload.json"
            activity_path = adjacent if adjacent.is_file() else None
        activity_profile = None
        if activity_path is not None:
            if not args.testbench:
                raise VerificationError("activity workload requires the hidden functional testbench")
            copied = snapshot(activity_path, frozen / "activity_workload.json", report["inputs"])
            activity_profile = read_json(copied)
            registered = HERE / "activity_workloads" / (str(activity_profile.get("id")) + ".json")
            if sha256(registered) != sha256(copied):
                raise VerificationError("activity workload differs from the manifest-bound profile")
            if activity_profile.get("design_top") != args.top:
                raise VerificationError("activity workload top differs from the design")
            report["activity_workload"] = {"id": activity_profile.get("id"), "sha256": sha256(copied)}
        odb = snapshot(args.odb, frozen / "design.odb", report["inputs"], args.odb.suffix == ".gz")
        sdc = snapshot(args.sdc, frozen / "measure.sdc", report["inputs"])
        snapshot(args.profile, frozen / "profile.json", report["inputs"])
        report["odb_sha256"] = sha256(odb)
        ir_policy_path = None
        if config["ir_drop_max_mv"] is not None:
            if (config["ir_drop_max_mv"] != 54.0 or config["power_voltage"] != 1.8
                    or config["power_nets"] != ["VDD"] or config["ground_nets"] != ["VSS"]
                    or len(config["corners"]) != 1 or activity_profile is None):
                raise VerificationError("static IR requires the fixed 1.8 V, 54 mV activity policy")
            ir_policy_path = snapshot(args.profile.parent / "ir_policy.json",
                                      frozen / "ir_policy.json", report["inputs"])
        resources = {}
        for key in RESOURCE_KEYS:
            src = Path(config[key])
            if not src.is_absolute():
                src = platform / src
                                                                         
            name = "rcx_patterns.rules" if key == "rcx_rules" else key + src.suffix
            resources[key] = snapshot(src, frozen / name, report["inputs"])
        bundle = output / "bundle"
        bundle.mkdir()
        snapshot(HERE / "private_regression.py", bundle / "private_regression.py", report["inputs"])
        for name in BASE_FILES:
            snapshot(BASE / name, bundle / name, report["inputs"])
            adapters = {"endorse_odb.sh": (adapt_endorse_script, "preserve_inner_signoff_rc_v1"),
                        "endorse_signoff.tcl": (adapt_signoff_tcl, "require_report_readback_v1")}
            if name in adapters:
                script = bundle / name
                adapter, transformation = adapters[name]
                adapted = adapter(script.read_text())
                script.chmod(0o600)
                script.write_text(adapted)
                script.chmod(0o400)
                report["inputs"][-1].update(snapshot_sha256=sha256(script),
                                           transformation=transformation)
        snapshot(sdc, bundle / "measure.sdc", report["inputs"])
        utils = output / "gds_utils"
        utils.mkdir()
        for name in ("def2stream.py", "generate_klayout_tech.py"):
            snapshot(Path(config["gds_utils"]) / name, utils / name, report["inputs"])
        for name in ("openroad_checks.tcl", "trusted_odb.py", "drc_report.py", "export_connectivity.py", "connectivity.py", "lvs.py", "verify.py", "checkpoint_checks.py", "functional_recheck.py", "i2c_performance.py"):
            snapshot(HERE / name, bundle / name, report["inputs"])
        if ir_policy_path is not None:
            for name in ("static_ir.py", "static_ir.tcl", "static_ir_common.tcl"):
                snapshot(HERE / name, bundle / name, report["inputs"])
        if activity_profile is not None:
            env["IC_ATLAS_ACTIVITY_CONNECTIVITY"] = "1"
            for name in ("activity_validation.py", "activity_power.tcl", "activity_power.py", "activity_vcd_namespace.py", "activity_evidence.py"):
                snapshot(HERE / name, bundle / name, report["inputs"])
            (bundle / "public_power").mkdir()
            for filename, expected in activity_profile["driver_sha256"].items():
                copied = snapshot(HERE / "public_power" / filename,
                                  bundle / "public_power" / filename, report["inputs"])
                if sha256(copied) != expected:
                    raise VerificationError("power driver hash mismatch")
            (bundle / "activity_workloads").mkdir()
            snapshot(HERE / "activity_workloads/__init__.py", bundle / "activity_workloads/__init__.py", report["inputs"])
            snapshot(registered, bundle / "activity_workloads" / registered.name, report["inputs"])
            for source in (HERE / "vcd").rglob("*"):
                if source.is_file() and "__pycache__" not in source.parts:
                    target = bundle / source.relative_to(HERE)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    snapshot(source, target, report["inputs"])
            activity_workloads = load_activity_module(bundle / "activity_workloads/__init__.py", "backend_activity_workloads")
            activity_validation = load_activity_module(bundle / "activity_validation.py", "backend_activity_validation")
        drc_spec = importlib.util.spec_from_file_location("backend_drc_report", bundle / "drc_report.py")
        drc_module = importlib.util.module_from_spec(drc_spec)
        drc_spec.loader.exec_module(drc_module)
        env.update({"IC_ATLAS_ODB": str(odb), "IC_ATLAS_TOP": args.top,
                    "IC_ATLAS_GRADER_DIR": str(bundle), "PLATFORM_DIR": str(frozen),
                    "TECH_LEF": str(resources["tech_lef"]), "SC_LEF": str(resources["cell_lef"]),
                    "IC_ATLAS_STD_GDS": str(resources["cell_gds"]),
                    "IC_ATLAS_KLAYOUT_LYT": str(resources["klayout_tech"]),
                    "IC_ATLAS_DRC_DECK": str(resources["drc_deck"]),
                    "IC_ATLAS_GDS_UTILS": str(utils)})
        limits = config["timeouts"]
        trusted_report = output / "trusted_odb.json"
        trusted_lefs = [resources["tech_lef"], resources["cell_lef"]]
        trusted_env = {**env, "IC_ATLAS_TRUSTED_LEFS": json.dumps([str(p) for p in trusted_lefs]),
                       "IC_ATLAS_TRUSTED_ODB_REPORT": str(trusted_report)}
        trusted = stage("trusted_odb", ["openroad", "-no_init", "-python", "-exit", bundle / "trusted_odb.py"],
                        trusted_env, limits["trusted_odb"],
                        lambda text, r: checked_module_result(trusted_report, r,
                            {"odb_sha256": report["odb_sha256"],
                             "trusted_lefs": [{"path": str(p), "sha256": sha256(p)} for p in trusted_lefs]},
                            ("trusted_odb_metadata",)))
        report["checks"]["trusted_library"] = trusted["passed"]
        invalid_wiring = trusted.get("complete") is True and trusted.get("wire_integrity") is False
        corners = []
        deferred_metrics = []
        for corner in config["corners"]:
            liberty = Path(corner["liberty"])
            if not liberty.is_absolute():
                liberty = platform / liberty
            lib = snapshot(liberty, frozen / (corner["name"] + ".lib"), report["inputs"])
            corner_out = output / ("corner_" + corner["name"])
            current = {**env, "LIB_FILES": tcl_list([str(lib)]), "IC_ATLAS_ENDORSE_OUT": str(corner_out)}

            def backend_parser(text, receipt):
                checked = baseline_result(text, receipt["returncode"])
                if checked["flags"]["drc_tool_ok"] == "1":
                    drc = drc_module.validate_drc_report(corner_out / "6_drc.lyrdb", args.top)
                    checked["drc_report"] = drc
                    checked["passed"] = bool(checked["passed"] and drc["passed"]
                                              and drc["item_count"] == checked["metrics"]["route_drc_count"])
                return checked

            result = stage("backend_" + corner["name"],
                           ["bash", bundle / "endorse_odb.sh"], current, limits["endorse"],
                           backend_parser)
            report["checks"]["backend:" + corner["name"]] = result["passed"]

            metric_env = {**current, "IC_ATLAS_DRC_COUNT": str(result.get("metrics", {}).get("route_drc_count", -1))}
            if activity_profile is None:
                metric = stage("metrics_" + corner["name"], ["openroad", "-no_init", "-exit", bundle / "extract_metrics.tcl"],
                               metric_env, limits["metrics"],
                               lambda text, r: metric_result(text, r["returncode"], config["setup_policy"]))
                report["checks"]["timing_metrics:" + corner["name"]] = metric["passed"]
            else:
                deferred_metrics.append((corner["name"], metric_env))
            corners.append((corner_out, current))

        first, first_env = corners[0]
        extra_out = output / "power"
        extra_out.mkdir()
        extra_env = {**first_env, "IC_ATLAS_ENDORSE_OUT": str(extra_out),
                     "IC_ATLAS_POWER_NETS": tcl_list(config["power_nets"]),
                     "IC_ATLAS_GROUND_NETS": tcl_list(config["ground_nets"]),
                     "IC_ATLAS_POWER_VOLTAGE": str(config["power_voltage"]),
                     "IC_ATLAS_RUN_IR": "0",
                     "IC_ATLAS_RC_SETUP": str(resources["rc_setup_tcl"]),
                     "IC_ATLAS_CDL_MASTERS": tcl_list([str(resources["cell_cdl"])])}

        def power_parser(text, receipt):
            flags = parse_markers(text, "IC_ATLAS_SIGNOFF=")
            if text.splitlines().count("IC_ATLAS_EXTRA_DONE=1") != 1:
                raise VerificationError("extra OpenROAD checks did not complete")
            required = ("design_identity", "pg_connectivity", "pg_tool_ok", "pg_pin_coverage", "cdl_export")
            if any(flags.get(key) not in ("0", "1") for key in required):
                raise VerificationError("missing identity, PG, or CDL check")
            checks = {key: flags[key] == "1" for key in required}
            measured = {}
            return {"passed": receipt["returncode"] == 0 and all(checks.values()),
                    "complete": True, "checks": checks, "metrics": measured,
                    "ir_required": False}

        power = stage("power", ["openroad", "-no_init", "-exit", bundle / "openroad_checks.tcl"],
                      extra_env, limits["power"], power_parser)
        report["checks"]["power_and_identity"] = power["passed"]

        geometry = output / "geometry.json"
        geometry_sha = None
        geo_env = {**first_env, "IC_ATLAS_CONNECTIVITY_GEOMETRY": str(geometry),
                   "IC_ATLAS_TRUSTED_LEFS": json.dumps([str(resources["tech_lef"]), str(resources["cell_lef"])]),
                   "IC_ATLAS_POWER_NETS": json.dumps(config["power_nets"]),
                   "IC_ATLAS_GROUND_NETS": json.dumps(config["ground_nets"])}

        def export_parser(text, receipt):
            if receipt["returncode"] != 0 or not geometry.is_file():
                raise VerificationError("geometry export failed")
            data = read_json(geometry)
            if (data.get("complete") is not True or data.get("schema_version") != 1
                    or data.get("top") != args.top or data.get("odb_sha256") != report["odb_sha256"]):
                raise VerificationError("incomplete geometry export")
            return {"passed": True, "complete": True, "geometry_sha256": sha256(geometry)}

        exported = stage("geometry_export", ["openroad", "-no_init", "-python", "-exit", bundle / "export_connectivity.py"],
                         geo_env, limits["geometry_export"], export_parser)
        report["checks"]["geometry_export"] = exported["passed"]
        if exported["passed"]:
            geometry_sha = exported["geometry_sha256"]
        connectivity_result = output / "connectivity.json"
        if exported["passed"]:
            connected = stage("connectivity", ["klayout", "-b", "-r", bundle / "connectivity.py", "-rd", f"geometry={geometry}", "-rd", f"output={connectivity_result}"],
                              first_env, limits["connectivity"],
                              lambda text, r: checked_module_result(connectivity_result, r,
                                  {"geometry_sha256": geometry_sha}, ("signal_connectivity", "pg_metal_connectivity")))
        else:
            connected = {"passed": False, "complete": False, "error": "geometry export failed"}
            report["stages"]["connectivity"] = connected
        report["checks"]["metal_connectivity"] = connected["passed"]

        lvs_out = output / "lvs"
        cdl = extra_out / "reference.cdl"
        gds = first / "6_final.gds"
        if exported["passed"] and cdl.is_file() and gds.is_file():
            lvs = stage("lvs", [sys.executable, bundle / "lvs.py", "--deck", resources["lvs_deck"],
                               "--gds", gds, "--cdl", cdl, "--masters", resources["cell_cdl"],
                               "--output", lvs_out, "--top", args.top,
                               "--port-map", geometry, "--port-map-sha256", geometry_sha,
                               "--odb-sha256", report["odb_sha256"],
                               "--klayout", report["tools"]["klayout"]["path"], "--timeout", str(limits["lvs"])]
                              + [arg for name in config["ground_nets"] for arg in ("--ground-net", name)],
                        first_env, limits["lvs"] + 30,
                        lambda text, r: checked_module_result(lvs_out / "result.json", r,
                            {"gds_sha256": sha256(gds), "reference_cdl_sha256": sha256(cdl),
                             "masters_sha256": sha256(resources["cell_cdl"]),
                             "port_map_sha256": geometry_sha, "odb_sha256": report["odb_sha256"],
                             "ground_nets": config["ground_nets"]}, ("device_lvs",)))
        else:
            lvs = {"passed": False, "complete": False, "error": "GDS, reference CDL, or verified geometry unavailable"}
            report["stages"]["lvs"] = lvs
        report["checks"]["device_lvs"] = lvs["passed"]

        if args.testbench:
            tb = snapshot(args.testbench, frozen / "reference_tb.v", report["inputs"])
            if not args.glsim_lib:
                raise VerificationError("--testbench requires --glsim-lib")
            gl_lib = snapshot(args.glsim_lib, frozen / "cells.v", report["inputs"])
            compiled_tb = tb
            if activity_profile is not None:
                compiled_tb = frozen / "activity_tb.v"
                compiled_tb.write_bytes(activity_workloads.instrument_testbench(tb.read_bytes(), activity_profile["functional_profile"]))
                compiled_tb.chmod(0o400)
                report["activity_workload"]["instrumented_tb_sha256"] = sha256(compiled_tb)
            compiled = output / "functional.vvp"
            compile_result = stage("functional_compile", ["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-o", compiled,
                                    first / "6_final.v", compiled_tb, gl_lib], first_env, limits["functional"],
                                   lambda text, r: {"passed": r["returncode"] == 0 and compiled.is_file(), "complete": r["returncode"] == 0})
            if compile_result["passed"]:
                gl = stage("functional", ["vvp", compiled], first_env, limits["functional"],
                           lambda text, r: functional_result(text, r["returncode"],
                               checkpoint_checks.load_policy(args.check_policy), timed_out=r["timed_out"]))
            else:
                gl = {"passed": False, "complete": False, "error": "GL compile failed"}
                report["stages"]["functional"] = gl
            report["checks"]["functional"] = gl["passed"]
            report["functional_verification"]["status"] = "PASS" if gl["passed"] else "FAIL"
            policy = checkpoint_checks.load_policy(args.check_policy)
            regression_tb = private_regression.fixture(policy, args.check_policy.parent)
            if regression_tb is not None:
                regression_tb = snapshot(regression_tb, frozen / "smoke_tb.v", report["inputs"])
                secondary = private_regression.execute(policy, regression_tb, first / "6_final.v", gl_lib,
                    output, run_command, first_env, {name: report["tools"][name]["path"] for name in ("iverilog", "vvp")})
                report["private_regression"] = secondary
                report["checks"]["private_regression"] = secondary["parsed"]["passed"]
                report["checks"]["functional"] = gl["passed"] and secondary["parsed"]["passed"]
                report["functional_verification"]["status"] = "PASS" if report["checks"]["functional"] else "FAIL"

        if activity_profile is not None:
            activity_file = output / "activity_window.vcd"
            try:
                if not report["checks"].get("functional"):
                    raise VerificationError("activity measurement requires a passing functional run")
                functional_text = (output / "functional.log").read_text()
                functional_profile = activity_profile["functional_profile"]
                activity_workloads.validate_functional_completion(functional_text, functional_profile)
                activity_workloads.parse_window_markers(functional_text, functional_profile)
                power_run = stage(
                    "power_stimulus",
                    [sys.executable, "-I", "-B", bundle / "public_power/run.py", first / "6_final.v",
                     "--library", gl_lib, "--out", output / activity_profile["waveform_file"]],
                    first_env, limits["functional"],
                    lambda text, r: {"passed": r["returncode"] == 0, "complete": r["returncode"] == 0})
                if not power_run["passed"]:
                    receipt = power_run.get("execution")
                    if receipt and not receipt.get("output_error") and activity_evidence.power_wall_timeout(
                            receipt, (output / "power_stimulus.log").read_text(errors="replace")):
                        raise VerificationError(activity_evidence.POWER_TIMEOUT_ERROR)
                    raise VerificationError("shared power simulation failed, see power_stimulus.log")
                power_text = (output / "power_stimulus.log").read_text()
                window = activity_workloads.parse_window_markers(power_text, activity_profile)
                validation_profile = dict(activity_profile, expected_window_cycles=window["cycles"])
                prepared = activity_validation.prepare_activity_window(
                    output / activity_profile["waveform_file"], activity_file, validation_profile,
                    window["begin_ns"], window["end_ns"], ports_path=first / "6_final.v.ports.txt")
                checked = activity_validation.validate_activity(
                    activity_file, validation_profile, connectivity_path=first / "6_final.v.connectivity.json")
                activity = {**checked, "window": window, "preparation": prepared}
            except (OSError, ValueError, TypeError, KeyError) as error:
                activity = {"passed": False, "complete": False, "error": str(error)}
            report["stages"]["activity"] = activity
            report["checks"]["activity"] = activity["passed"]
            (output / "activity_result.json").write_text(json.dumps(activity, indent=2, allow_nan=False) + "\n")
            for corner_name, metric_env in deferred_metrics:
                if not activity["passed"]:
                    report["stages"]["metrics_" + corner_name] = {
                        "passed": False, "complete": False, "error": "valid workload activity unavailable",
                        "blocked_by": "functional" if report["checks"].get("functional") is False else "activity"}
                    report["checks"]["timing_metrics:" + corner_name] = False
                    continue
                metric_env.update(IC_ATLAS_ACTIVITY_VCD=str(activity_file),
                                  IC_ATLAS_ACTIVITY_SCOPE=activity_profile["dut_scope"],
                                  IC_ATLAS_ACTIVITY_PERIOD_NS=str(activity_profile["expected_period_ns"]),
                                  IC_ATLAS_ACTIVITY_CLOCK_PORT=activity_profile["clock_signal"],
                                  IC_ATLAS_ACTIVITY_OUTPUT=str(output / ("activity_power_" + corner_name)))
                metric = stage("metrics_" + corner_name, ["openroad", "-no_init", "-exit", bundle / "extract_metrics.tcl"],
                               metric_env, limits["metrics"],
                               lambda text, r: metric_result(text, r["returncode"], config["setup_policy"]))
                report["checks"]["timing_metrics:" + corner_name] = metric["passed"]

        if ir_policy_path is not None:
            corner_name = config["corners"][0]["name"]
            dependencies = ("activity", "power_and_identity", "timing_metrics:" + corner_name)
            if all(report["checks"].get(name) is True for name in dependencies):
                ir_inputs = {
                    "odb": odb, "tech_lef": resources["tech_lef"],
                    "cell_lef": resources["cell_lef"], "liberty": frozen / (corner_name + ".lib"),
                    "spef": first / "grader_extract.spef", "vcd": output / "activity_window.vcd",
                    "sdc": sdc, "rc_setup": resources["rc_setup_tcl"],
                    "openroad_checks": bundle / "openroad_checks.tcl",
                    "reference_power": output / ("activity_power_" + corner_name) / "power.json",
                    "activity_result": output / "activity_result.json",
                }
                ir_result = static_ir.measure(ir_inputs, ir_policy_path, output / "static_ir",
                    run_command=run_command, env=env, timeout=limits["power"])
                report["stages"]["static_ir"] = ir_result
                report["checks"]["static_ir"] = ir_result.get("passed") is True
            else:
                report["stages"]["static_ir"] = {"complete": False, "passed": False,
                    "blocked_by": [name for name in dependencies if report["checks"].get(name) is not True],
                    "error": "qualified activity, extracted power and connected supplies are required"}
                report["checks"]["static_ir"] = False

        corner_name = config["corners"][0]["name"]
        performance_dependencies = ("functional", "timing_metrics:" + corner_name)
        if all(report["checks"].get(name) is True for name in performance_dependencies):
            effcp = report["stages"]["metrics_" + corner_name]["metrics"]["effcp_ns"]
            report["performance_contract"] = i2c_performance.timing(effcp)
            performance_tb = frozen / "performance_tb.v"
            performance_tb.write_bytes(i2c_performance.instrument(tb.read_bytes(), effcp))
            performance_tb.chmod(0o400)
            performance_binary = output / "performance.vvp"
            compiled = stage("performance_compile", [report["tools"]["iverilog"]["path"],
                "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-o", performance_binary,
                first / "6_final.v", performance_tb, gl_lib], first_env, limits["functional"],
                lambda text, r: {"passed": r["returncode"] == 0 and performance_binary.is_file(),
                                 "complete": r["returncode"] == 0})
            if compiled["passed"]:
                performance = stage("performance", [report["tools"]["vvp"]["path"], performance_binary],
                    first_env, limits["functional"], lambda text, r:
                    i2c_performance.parse(text, r["returncode"], r["timed_out"], effcp))
            else:
                performance = {"complete": False, "passed": False, "error": "performance compile failed"}
                report["stages"]["performance"] = performance
        else:
            performance = {"complete": False, "passed": False,
                "error": "performance requires complete functionality and achieved timing"}
            report["stages"]["performance"] = performance
        report["checks"]["performance"] = performance["passed"]

        changed = [record["source"] for record in report["inputs"]
                   if sha256(record["source"]) != record["source_sha256"]
                   or sha256(record["snapshot"]) != record["snapshot_sha256"]]
        report["checks"]["inputs_unchanged"] = not changed
        report["changed_inputs"] = changed
        report["complete"] = all(result["complete"] for result in report["stages"].values())
        report["passed"] = report["complete"] and all(report["checks"].values())
    except (OSError, ValueError, TypeError, KeyError) as error:
        report["errors"].append(str(error))
    report["artifacts"] = {}
    for candidate in sorted(output.rglob("*")):
        if candidate.is_file() and not candidate.is_symlink():
            relative = candidate.relative_to(output).as_posix()
            if relative != "result.json":
                report["artifacts"][relative] = {"sha256": sha256(candidate), "bytes": candidate.stat().st_size}
    (output / "result.json").write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print("IC_ATLAS_CHECK=" + ("PASS" if report["passed"] else "FAIL") + ":signoff:clean")
    print(f"IC_ATLAS_VERIFIER_REPORT={output / 'result.json'}")
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--odb", type=Path, required=True)
    parser.add_argument("--sdc", type=Path, required=True)
    parser.add_argument("--top", required=True)
    parser.add_argument("--output", type=Path, required=True, help="new directory; never overwritten")
    parser.add_argument("--profile", type=Path, default=HERE / "profiles/sky130hd.json")
    parser.add_argument("--platform-dir", type=Path)
    parser.add_argument("--testbench", type=Path)
    parser.add_argument("--glsim-lib", type=Path)
    parser.add_argument("--check-policy", type=Path, default=HERE.parent / "grading_checks.json")
    parser.add_argument("--activity-workload", type=Path,
                        help="trusted activity profile; defaults beside --profile")
    args = parser.parse_args()
    try:
        return verify(args)
    except OSError as error:
        print(f"verifier: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
