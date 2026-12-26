#!/usr/bin/env python3
"""Bind fixed grading groups to trusted verifier artifacts, never agent logs."""

import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path, PurePosixPath
import re
import shutil

if __package__:
    from . import private_regression, activity_evidence, static_ir
else:
    import private_regression
    import activity_evidence
    import static_ir


SCHEMA_VERSION = 1
CHECK_POLICY_VERSION = "history-check-groups-static-ir-v2"
STATES = ("PASS", "FAIL", "NOT_RUN", "ERROR")
FUNCTIONAL_PREFIX = "IC_ATLAS_FUNCTIONAL_CHECK="
SUITE_PREFIX = "IC_ATLAS_FUNCTIONAL_SUITE_END="
PHYSICAL_GROUPS = (
    ("P01_identity", ("trusted_library", "inputs_unchanged", "design_identity")),
    ("P02_placement", ("placement_complete", "placement_legal")),
    ("P03_routing", ("route_complete", "unrouted_multipin")),
    ("P04_hold", ("hold_tool_ok", "hold_clean")),
    ("P05_drv", ("drv_tool_ok", "drv_clean")),
    ("P06_antenna", ("antenna_tool_ok", "antenna_clean")),
    ("P07_gds_export", ("gds_build_ok", "gds_artifact")),
    ("P08_drc", ("drc_tool_ok", "drc_report", "route_drc_count")),
    ("P09_measurement", ("parasitics_valid", "grader_spef_bytes", "positive_metrics")),
    ("P10_pg_pins", ("pg_pin_coverage",)),
    ("P11_pg_network", ("pg_tool_ok", "pg_connectivity")),
    ("P12_signal_metal", ("geometry_export", "signal_connectivity")),
    ("P13_pg_metal", ("geometry_export", "pg_metal_connectivity")),
    ("P14_device_lvs", ("gds_identity", "cdl_identity", "device_lvs")),
    ("P15_static_ir_drop", ("fixed_supply_boundary", "paired_pg_voltage", "activity_load_current")),
)
FIXED_KEYS = ("sdc", "testbench", "glsim_lib", "profile", "functional_config",
              "benchmark_hex", "backend_manifest", "task_config", "scoring_policy", "ir_supply_policy")
RESOURCE_KEYS = ("tech_lef", "cell_lef", "cell_gds", "klayout_tech", "drc_deck",
                 "lvs_deck", "cell_cdl", "rcx_rules", "rc_setup_tcl")
SHA = re.compile(r"[0-9a-f]{64}\Z")


class EvidenceError(ValueError):
    pass


class DesignDependency(EvidenceError):
    """An authenticated design rejection prevented a dependent check."""

    def __init__(self, reason, evidence):
        super().__init__(reason)
        self.evidence = evidence


def performance_skipped_for_drc(report, drc_row, corner, measured, verified_count):
    """Only an independently verified DRC rejection can explain this missing run."""
    stage = report["stages"].get("performance")
    return (drc_row["state"] == "FAIL"
            and measured["drc_count"] == verified_count and verified_count > 0
            and report["checks"].get("functional") is True
            and report["checks"].get("timing_metrics:" + corner) is False
            and "performance_contract" not in report
            and "performance_compile" not in report["stages"]
            and stage == {"complete": False, "passed": False,
                          "error": "performance requires complete functionality and achieved timing"})


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_sha256(path):
    value = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            value.update(chunk)
    return value.hexdigest()


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise EvidenceError("duplicate JSON key: " + key)
        result[key] = value
    return result


def parse_json(data):
    def invalid(value):
        raise EvidenceError("non-finite JSON: " + value)
    return json.loads(data, object_pairs_hook=unique_object, parse_constant=invalid)


def require_sha(value, label):
    if type(value) is not str or not SHA.fullmatch(value):
        raise EvidenceError("invalid SHA-256: " + label)
    return value


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def evaluation_identity(odb_sha256, check_policy_sha256, fixed_inputs):
    require_sha(odb_sha256, "ODB")
    require_sha(check_policy_sha256, "check policy")
    required = set(FIXED_KEYS) | {"resource." + key for key in RESOURCE_KEYS} | {
        "tool." + name for name in ("openroad", "klayout", "bash", "iverilog", "vvp")}
    if (type(fixed_inputs) is not dict or required - set(fixed_inputs)
            or any(type(key) is not str for key in fixed_inputs)
            or not any(key.startswith("liberty.") for key in fixed_inputs)):
        raise EvidenceError("fixed evaluation inputs are incomplete")
    for role, value in fixed_inputs.items():
        if type(role) is not str or not role:
            raise EvidenceError("invalid fixed input role")
        if value is None and role in ("functional_config", "benchmark_hex"):
            continue
        require_sha(value, role)
    inputs = {"schema_version": 1, "input_odb_sha256": odb_sha256,
              "check_policy_sha256": check_policy_sha256, "fixed_inputs": dict(fixed_inputs)}
    return digest(canonical(inputs))


def collect_fixed_inputs(policy_path, *, sdc, testbench, glsim_lib, profile,
                         task_config, scoring_policy, functional_config=None,
                         backend_manifest=None, platform_dir=None, tool_paths=None):
    policy_path = Path(policy_path)
    policy = load_policy(policy_path)
    paths = {"sdc": sdc, "testbench": testbench, "glsim_lib": glsim_lib,
             "profile": profile, "task_config": task_config,
             "scoring_policy": scoring_policy,
             "backend_manifest": backend_manifest or policy_path.parent / "backend_verifier/MANIFEST.json"}
    fixed = {name: file_sha256(path) for name, path in paths.items()}
    regression_tb = private_regression.fixture(policy, policy_path.parent)
    if regression_tb is not None:
        fixed[private_regression.ROLE] = file_sha256(regression_tb)
    validate_backend_manifest(paths["backend_manifest"])
    fixed.update(functional_config=None, benchmark_hex=None)
    if functional_config is not None:
        functional_config = Path(functional_config)
        config = parse_json(functional_config.read_bytes())
        fixed["functional_config"] = file_sha256(functional_config)
        if config.get("benchmark_hex") is True:
            fixed["benchmark_hex"] = file_sha256(functional_config.parent / "benchmark.hex")
    fixed["ir_supply_policy"] = file_sha256(Path(profile).parent / "ir_policy.json")
    profile_data = parse_json(Path(profile).read_bytes())
    platform = Path(platform_dir or profile_data["platform_dir"])
    for key in RESOURCE_KEYS:
        path = Path(profile_data[key])
        fixed["resource." + key] = file_sha256(path if path.is_absolute() else platform / path)
    for corner in profile_data["corners"]:
        path = Path(corner["liberty"])
        fixed["liberty." + corner["name"]] = file_sha256(path if path.is_absolute() else platform / path)
    for tool in ("openroad", "klayout", "bash", "iverilog", "vvp"):
        path = (tool_paths or {}).get(tool) or shutil.which(tool)
        if not path:
            raise EvidenceError("required tool unavailable: " + tool)
        fixed["tool." + tool] = file_sha256(Path(path).resolve())
    return fixed


def validate_backend_manifest(path):
    path = Path(path)
    manifest = parse_json(path.read_bytes())
    if manifest.get("schema_version") != 1 or type(manifest.get("files")) is not list:
        raise EvidenceError("invalid backend manifest")
    seen = set()
    for row in manifest["files"]:
        name = EvidenceReader.safe_relative(row["path"])
        member = path.parent / name
        if name in seen or member.is_symlink() or not member.resolve().is_relative_to(path.parent.resolve()):
            raise EvidenceError("ambiguous backend manifest membership")
        seen.add(name)
        if file_sha256(member) != require_sha(row["sha256"], "backend source"):
            raise EvidenceError("backend source differs from manifest: " + name)
    actual = {member.relative_to(path.parent).as_posix() for member in path.parent.rglob("*")
              if member.is_file() and member != path and "__pycache__" not in member.parts}
    if seen != actual:
        raise EvidenceError("backend manifest does not cover its complete source bundle")
    return manifest


def load_policy(path):
    data = parse_json(Path(path).read_bytes())
    if (type(data) is not dict or type(data.get("schema_version")) is not int or data["schema_version"] != 1
            or data.get("check_policy_version") != CHECK_POLICY_VERSION
            or type(data.get("task")) is not str or not data["task"]
            or type(data.get("top")) is not str or not data["top"]):
        raise EvidenceError("invalid check policy identity")
    for category in ("functional", "physical"):
        groups = data.get(category)
        if type(groups) is not list or not groups:
            raise EvidenceError("empty check policy category: " + category)
        ids = []
        for group in groups:
            if type(group) is not dict or type(group.get("id")) is not str:
                raise EvidenceError("invalid group record")
            ids.append(group["id"])
            members = group.get("members")
            if (type(members) is not list or not members
                    or any(type(member) is not str or not member for member in members)
                    or len(set(members)) != len(members)):
                raise EvidenceError("invalid fixed group members: " + group["id"])
        if len(set(ids)) != len(ids):
            raise EvidenceError("duplicate group ID")
    if data["physical"] != [{"id": name, "members": list(members)} for name, members in PHYSICAL_GROUPS]:
        raise EvidenceError("physical group registry differs from the fixed fifteen groups")
    if data.get("profile", {}).get("setup_policy") != "metric" or data.get("profile", {}).get("ir_drop_max_mv") != 54.0:
        raise EvidenceError("unsupported setup or IR policy; a new check policy is required")
    if data.get("functional_count_mode") not in ("one_event_per_assertion", "scenario_aggregate"):
        raise EvidenceError("functional count interpretation must be declared")
    if data.get("functional_exit_codes") not in ([0], [0, 1]):
        raise EvidenceError("unsupported functional normal exit convention")
    private_regression.configuration(data)
    return data


def group_rows(policy, category, state="NOT_RUN", reason="not evaluated"):
    return [{"id": group["id"], "state": state, "reason": reason, "evidence": []}
            for group in policy[category]]


def trusted_functional_watchdogs(text, policy):
    """Match exact terminal messages from the supported fixed testbenches."""
    patterns = {
        "EF_QSPI_XIP_CTRL": r"TIMEOUT",
        "ocs_audio": r"WATCHDOG: simulation did not finish",
        "axis_arb_mux": r"FAIL check=[0-9]+ cyc=[0-9]+ : global watchdog expired",
        "wb_adapter": r"FAIL check=[0-9]+ cyc=[0-9]+ : global watchdog expired",
        "cam": r"FAIL: global simulation timeout",
        "sha256": r"FAIL: global simulation timeout",
        "sine_dds": r"===========Your Design Failed=========== \(global timeout\)",
        "gcd": r"GLOBAL TIMEOUT: suite did not complete",
        "i2c_master_axil": r"FAIL watchdog: simulation did not finish",
        "lfsr_crc": r"FAIL watchdog: simulation did not finish",
        "uart": r"FAIL watchdog: simulation did not finish",
        "chacha": r"FAIL watchdog: simulation did not complete",
        "jpeg_encoder": r"FAIL \[watchdog\] cyc=[0-9]+ blocks=[0-9]+ symbols=[0-9]+",
        "montprod": r"FAIL \[watchdog\] at cyc=[0-9]+",
        "aes": r"FAIL \[watchdog\] simulation did not finish within [0-9]+ ns",
        "prince": r"FAIL \[watchdog\] simulation did not finish within [0-9]+ ns",
        "serv_synth_wrapper": r"FATAL: program [0-9]+ did not halt within [0-9]+ cycles",
    }
    pattern = patterns.get(policy.get("top"))
    return [line for line in text.splitlines() if pattern and re.fullmatch(pattern, line)]


def parse_functional(text, returncode, policy, *, timed_out=False, legacy=True):
    """Only a complete fixed suite earns partial functional credit."""
    policy = private_regression.primary_policy(policy)
    groups = group_rows(policy, "functional")
    expected = {(group["id"], member) for group in policy["functional"] for member in group["members"]}
    observed, terminal = {}, None
    error = None
    metrics, performance_errors = {}, []
    try:
        for line in text.splitlines():
            if line.startswith(FUNCTIONAL_PREFIX):
                if terminal is not None:
                    raise EvidenceError("functional check appears after suite end")
                value = parse_json(line[len(FUNCTIONAL_PREFIX):])
                if set(value) != {"group_id", "check_id", "passed"} or type(value["passed"]) is not bool:
                    raise EvidenceError("invalid functional check record")
                key = (value["group_id"], value["check_id"])
                if key not in expected or key in observed:
                    raise EvidenceError("unknown or duplicate functional check ID")
                observed[key] = value["passed"]
            elif line.startswith(SUITE_PREFIX):
                if terminal is not None:
                    raise EvidenceError("duplicate functional suite end")
                terminal = parse_json(line[len(SUITE_PREFIX):])
                if (set(terminal) != {"schema_version", "check_count", "passed_count"}
                        or type(terminal["schema_version"]) is not int or terminal["schema_version"] != 1
                        or any(type(terminal[key]) is not int for key in ("check_count", "passed_count"))):
                    raise EvidenceError("invalid normal functional suite end")
        if type(timed_out) is not bool or type(returncode) is not int:
            raise EvidenceError("functional process did not terminate normally")
        watchdogs = trusted_functional_watchdogs(text, policy)
        if len(watchdogs) > 1 or (watchdogs and terminal is not None):
            raise EvidenceError("functional watchdog contradicts normal suite termination")
        _markers(text, "IC_ATLAS_METRIC=")
        if terminal is None and (timed_out or watchdogs):
            if watchdogs and not timed_out and returncode not in policy.get("functional_exit_codes", [0]):
                raise EvidenceError("unexpected functional watchdog return code")
            termination = "declared_simulation_timeout" if timed_out else "trusted_testbench_watchdog"
            reason = "functional suite incomplete: " + termination
            return {"groups": group_rows(policy, "functional", "NOT_RUN", reason),
                    "complete": False, "requires_functional_recheck": False,
                    "reason": reason, "record_count": len(observed),
                    "metrics": {"performance_metrics_valid": False},
                    "performance_metrics_valid": False, "termination": termination}
        if not observed and terminal is None and legacy:
            return {"groups": groups, "complete": False, "requires_functional_recheck": True,
                    "reason": "legacy log lacks fixed groups and normal suite termination"}
        if timed_out:
            raise EvidenceError("functional process did not terminate normally")
        if terminal is None or set(observed) != expected:
            raise EvidenceError("functional suite or required members are incomplete")
        passed = sum(observed.values())
        if terminal["check_count"] != len(expected) or terminal["passed_count"] != passed:
            raise EvidenceError("functional suite counts differ from the fixed member records")
        allowed = policy.get("functional_exit_codes", [0])
        if returncode not in allowed or (returncode != 0 and passed == len(expected)):
            raise EvidenceError("unexpected functional process return code")
        metrics = functional_metrics(text, performance_errors)
        if (policy["functional_count_mode"] == "one_event_per_assertion"
                and (metrics["pass_count"] != passed or metrics["total_count"] != len(expected))):
            raise EvidenceError("original assertion counts disagree with fixed check records")
        if (passed == len(expected)) != (metrics["pass_count"] == metrics["total_count"]):
            raise EvidenceError("group results disagree with original assertion verdict")
        for row in groups:
            members = [key for key in expected if key[0] == row["id"]]
            row.update(state="PASS" if all(observed[key] for key in members) else "FAIL",
                       reason="all required checks passed" if all(observed[key] for key in members) else "required assertion failed",
                       evidence=[{"check_id": key[1], "passed": observed[key]} for key in sorted(members)])
    except (ValueError, TypeError, KeyError) as exc:
        error = str(exc)
        groups = group_rows(policy, "functional", "ERROR", error)
    result = {"groups": groups, "complete": error is None, "requires_functional_recheck": False,
              "reason": error or "normal suite completed", "record_count": len(observed), "metrics": metrics}
    if performance_errors:
        result.update(performance_metrics_valid=False, invalid_performance_metrics=performance_errors)
    return result


def functional_metrics(text, diagnostics=None):
    raw = _markers(text, "IC_ATLAS_METRIC=")
    performance = {"total_op_cycles", "op_count", "total_cycles", "avg_op_cycles", "perf_ns"}
    values, invalid = {}, []
    for key, literal in raw.items():
        try:
            value = float(literal)
            if key in performance and (not finite(value) or value < 0
                    or (key in {"total_op_cycles", "op_count", "total_cycles"} and int(value) != value)):
                raise ValueError("invalid nonnegative performance number")
        except (ValueError, OverflowError):
            if key not in performance:
                raise EvidenceError("invalid original functional metric: " + key)
            invalid.append({"name": key, "raw": literal, "reason": "invalid_performance_number"})
            continue
        values[key] = value
    for key in ("pass_count", "total_count"):
        value = values.get(key)
        if not finite(value) or value < 0 or int(value) != value:
            raise EvidenceError("invalid original functional count: " + key)
    if not 0 <= values["pass_count"] <= values["total_count"] or values["total_count"] == 0:
        raise EvidenceError("invalid original functional counts")
    if "total_op_cycles" in raw or "op_count" in raw:
        if "total_op_cycles" not in raw or "op_count" not in raw:
            missing = "total_op_cycles" if "total_op_cycles" not in raw else "op_count"
            invalid.append({"name": missing, "raw": None, "reason": "operation_cycle_accounting_incomplete"})
        elif (values.get("op_count") == 0 and "total_op_cycles" in values
              and (values["total_op_cycles"] != 0 or "avg_op_cycles" in raw or "perf_ns" in raw)):
            invalid.append({"name": "op_count", "raw": raw["op_count"],
                            "reason": "operation_count_not_positive"})
            values.pop("avg_op_cycles", None)
            values.pop("perf_ns", None)
        elif "total_op_cycles" in values and "op_count" in values and values["op_count"] > 0:
            average = values["total_op_cycles"] / values["op_count"]
            if "avg_op_cycles" in values and not math.isclose(values["avg_op_cycles"], average, rel_tol=1e-6):
                invalid.append({"name": "avg_op_cycles", "raw": raw["avg_op_cycles"],
                                "reason": "average_differs_from_original_counters"})
                values.pop("avg_op_cycles")
            elif not any(row["name"] == "avg_op_cycles" for row in invalid):
                values["avg_op_cycles"] = average
    if invalid:
        values["performance_metrics_valid"] = False
        if diagnostics is not None:
            diagnostics.extend(invalid)
    return values


class EvidenceReader:
    """Resolve only one pinned verifier workspace, including its gzip archive."""

    def __init__(self, report_path, expected_result_sha256, *, archive_manifest=None,
                 expected_archive_manifest_sha256=None, path_map=None):
        self.report_path = Path(report_path).resolve(strict=True)
        self.root = self.report_path.parent
        require_sha(expected_result_sha256, "trusted backend result")
        raw = self.report_path.read_bytes()
        if digest(raw) != expected_result_sha256:
            raise EvidenceError("trusted backend result hash mismatch")
        self.report = parse_json(raw)
        self.result_sha256 = expected_result_sha256
        self.records = None
        self.source_root = None
        self.cache = {}
        self.path_map = {str(Path(old)): Path(new).resolve() for old, new in (path_map or {}).items()}
        self.archive_manifest_sha256 = None
        if archive_manifest is not None:
            archive_manifest = Path(archive_manifest).resolve(strict=True)
            require_sha(expected_archive_manifest_sha256, "archive manifest")
            raw = archive_manifest.read_bytes()
            if digest(raw) != expected_archive_manifest_sha256:
                raise EvidenceError("archive manifest hash mismatch")
            manifest = parse_json(raw)
            if manifest.get("schema") != "ic_atlas-backend-archive/1":
                raise EvidenceError("unsupported backend archive schema")
            matches = [run for run in manifest.get("runs", [])
                       if archive_manifest.parent / run.get("name", "") == self.root]
            if len(matches) != 1:
                raise EvidenceError("archive does not identify this verifier run exactly once")
            run = matches[0]
            if run.get("capture_complete") is not True or run.get("errors") or run.get("skipped"):
                raise EvidenceError("backend archive capture is incomplete")
            self.source_root = Path(run["source_dir"])
            self.records = {}
            for record in run["files"]:
                relative = self.safe_relative(record["path"])
                self.safe_relative(record["stored_as"])
                if relative in self.records:
                    raise EvidenceError("duplicate backend archive member")
                for key in ("bytes", "stored_bytes"):
                    if type(record.get(key)) is not int or record[key] < 0:
                        raise EvidenceError("invalid archive member size")
                require_sha(record.get("sha256"), "archive raw member")
                require_sha(record.get("stored_sha256"), "archive stored member")
                if record.get("compression") not in ("gzip", "none"):
                    raise EvidenceError("invalid archive member compression")
                self.records[relative] = record
            self.archive_manifest_sha256 = expected_archive_manifest_sha256
            if self.read("result.json") != self.report_path.read_bytes():
                raise EvidenceError("archive result differs from trusted result")
        else:
            candidates = {Path(row["snapshot"]).parent.parent for row in self.report.get("inputs", [])
                          if Path(row.get("snapshot", "")).parent.name == "inputs"}
            if len(candidates) == 1:
                self.source_root = candidates.pop()

    @staticmethod
    def safe_relative(value):
        path = PurePosixPath(value)
        if path.is_absolute() or not path.parts or any(part in (".", "..") for part in path.parts):
            raise EvidenceError("unsafe artifact path")
        return path.as_posix()

    def relative(self, value):
        path = Path(value)
        if not path.is_absolute():
            return self.safe_relative(path.as_posix())
        for root in (self.source_root, self.root):
            if root is not None and path.is_relative_to(root):
                return self.safe_relative(path.relative_to(root).as_posix())
        for old, new in self.path_map.items():
            if path.is_relative_to(old) and new == self.root:
                return self.safe_relative(path.relative_to(old).as_posix())
        raise EvidenceError("artifact outside pinned verifier workspace: " + str(value))

    def read(self, value):
        relative = self.relative(value)
        if relative in self.cache:
            return self.cache[relative]
        record = self.records.get(relative) if self.records is not None else None
        if self.records is not None and record is None:
            raise EvidenceError("artifact missing from archive manifest: " + relative)
        stored = self.root / (record["stored_as"] if record else relative)
        if stored.is_symlink() or not stored.resolve(strict=True).is_relative_to(self.root):
            raise EvidenceError("unsafe artifact storage path")
        raw = stored.read_bytes()
        if record:
            if len(raw) != record["stored_bytes"] or digest(raw) != record["stored_sha256"]:
                raise EvidenceError("stored artifact hash mismatch: " + relative)
            if record["compression"] == "gzip":
                raw = gzip.decompress(raw)
            elif record["compression"] != "none":
                raise EvidenceError("unknown archive compression")
            if len(raw) != record["bytes"] or digest(raw) != record["sha256"]:
                raise EvidenceError("raw artifact hash mismatch: " + relative)
        elif relative in self.report.get("artifacts", {}):
            direct = self.report["artifacts"][relative]
            if digest(raw) != direct.get("sha256") or len(raw) != direct.get("bytes"):
                raise EvidenceError("direct artifact differs from backend receipt: " + relative)
        if len(raw) < 8 * 1024 * 1024:
            self.cache[relative] = raw
        return raw

    def hashed(self, value, expected):
        require_sha(expected, "artifact")
        raw = self.read(value)
        if digest(raw) != expected:
            raise EvidenceError("artifact identity mismatch: " + str(value))
        return raw

    def json(self, value):
        return parse_json(self.read(value))

    def execution(self, name, require_complete=True):
        stage = self.report.get("stages", {}).get(name)
        if type(stage) is not dict:
            raise EvidenceError("stage not run: " + name)
        execution = stage.get("execution")
        if type(execution) is not dict or type(execution.get("returncode")) is not int:
            raise EvidenceError("stage execution receipt missing: " + name)
        if type(execution.get("timed_out")) is not bool:
            raise EvidenceError("stage lacks typed timeout status: " + name)
        if require_complete and (execution.get("timed_out") is not False or execution.get("output_error")
                or stage.get("complete") is not True or execution["returncode"] not in (0, 1)):
            raise EvidenceError("stage execution incomplete: " + name)
        if type(execution.get("argv")) is not list or not execution["argv"]:
            raise EvidenceError("stage command identity missing: " + name)
        raw = self.hashed(execution["log"], execution["log_sha256"])
        return stage, execution, raw.decode("utf-8", errors="strict")


def _markers(text, prefix):
    result = {}
    for line in text.splitlines():
        if line.startswith(prefix):
            key, sep, value = line[len(prefix):].partition("=")
            if not sep or not key or key in result:
                raise EvidenceError("malformed or duplicate backend marker")
            result[key] = value
    return result


def _numbers(text, names):
    raw = _markers(text, "IC_ATLAS_METRIC=")
    result = {name: float(raw[name]) for name in names}
    if any(not finite(value) for value in result.values()):
        raise EvidenceError("non-finite backend metric")
    return result


def _module(reader, name, filename, checks, bindings):
    stage, execution, _ = reader.execution(name)
    data = reader.json(filename)
    if data.get("schema_version") != 1 or data.get("complete") is not True:
        raise EvidenceError("module did not finish: " + name)
    if any(type(data.get("checks", {}).get(key)) is not bool for key in checks):
        raise EvidenceError("module lacks typed check results: " + name)
    if any(data.get(key) != value for key, value in bindings.items()):
        raise EvidenceError("module input binding differs: " + name)
    if {key: value for key, value in stage.items() if key not in ("execution", "passed")} != {
            key: value for key, value in data.items() if key != "passed"}:
        raise EvidenceError("cached module differs from raw result: " + name)
    if all(data["checks"][key] for key in checks) and execution["returncode"] != 0:
        raise EvidenceError("module success lacks successful process exit: " + name)
    return data


def import_functional_receipt(override, result, reader, policy):
    if type(override) is not dict or set(override) != {"path", "sha256"}:
        raise EvidenceError("functional override requires a caller-authenticated path and SHA-256")
    path = Path(override["path"]).resolve(strict=True)
    require_sha(override["sha256"], "functional receipt")
    raw = path.read_bytes()
    if digest(raw) != override["sha256"]:
        raise EvidenceError("functional receipt hash mismatch")
    receipt = parse_json(raw)
    if receipt.get("schema_version") != 1 or receipt.get("kind") != "ic_atlas-functional-recheck":
        raise EvidenceError("invalid functional receipt schema")
    for key in ("input_odb_sha256", "check_policy_sha256", "evaluation_inputs_sha256", "evaluation_inputs", "source_binding"):
        if receipt.get(key) != result[key]:
            raise EvidenceError("functional receipt binding differs: " + key)
    netlist = receipt.get("netlist", {})
    if digest(reader.read(netlist["source_artifact"])) != netlist.get("sha256"):
        raise EvidenceError("functional netlist differs from trusted backend artifact")
    fixed = result["evaluation_inputs"]["fixed_inputs"]
    expected_roles = {"netlist", "testbench", "glsim_lib"}
    if private_regression.configuration(policy) is not None:
        expected_roles.add(private_regression.ROLE)
    expected_roles.update(role for role in ("functional_config", "benchmark_hex") if fixed[role] is not None)
    if set(receipt.get("inputs", {})) != expected_roles:
        raise EvidenceError("functional receipt input members differ")

    def artifact(relative, expected):
        relative = EvidenceReader.safe_relative(relative)
        candidate = path.parent / relative
        if candidate.is_symlink() or not candidate.resolve(strict=True).is_relative_to(path.parent):
            raise EvidenceError("functional artifact escapes its receipt")
        data = candidate.read_bytes()
        if digest(data) != require_sha(expected, "functional artifact"):
            raise EvidenceError("functional artifact hash mismatch")
        return data

    for role, row in receipt["inputs"].items():
        expected = netlist["sha256"] if role == "netlist" else fixed[role]
        if row.get("sha256") != expected:
            raise EvidenceError("functional input identity mismatch: " + role)
        artifact(row["path"], expected)
    if receipt.get("tools") != {name: fixed["tool." + name] for name in ("iverilog", "vvp")}:
        raise EvidenceError("functional tool identity mismatch")
    compile_receipt = receipt.get("compile", {})
    compiled = artifact(compile_receipt["log"], compile_receipt["log_sha256"])
    if type(compile_receipt.get("returncode")) is not int or type(compile_receipt.get("timed_out")) is not bool:
        raise EvidenceError("functional compile execution missing")
    if compile_receipt["returncode"] != 0 or compile_receipt["timed_out"]:
        functional = {"groups": group_rows(private_regression.primary_policy(policy), "functional", "FAIL", "trusted GL compile failed"),
                      "complete": False, "requires_functional_recheck": False, "metrics": {}}
    else:
        execution = receipt.get("execution", {})
        text = artifact(execution["log"], execution["log_sha256"]).decode("utf-8", errors="strict")
        functional = parse_functional(text, execution.get("returncode"), policy,
                                      timed_out=execution.get("timed_out"), legacy=False)
    if private_regression.configuration(policy) is not None:
        secondary = private_regression.replay(receipt["private_regression"], artifact, policy)
        functional = private_regression.combine(functional, secondary, policy)
    if functional != receipt.get("functional"):
        raise EvidenceError("functional receipt differs from complete raw reparse")
    result["functional_receipt_sha256"] = override["sha256"]
    return functional


def functional_measurement_dependency(reader, policy, fixed_inputs, snapshots, corners):
    """Authenticate an intentional measurement skip against the original GL run."""
    report = reader.report
    activity = report.get("stages", {}).get("activity")
    expected_activity = {"passed": False, "complete": False,
                         "error": "activity measurement requires a passing functional run"}
    if (activity != expected_activity or reader.json("activity_result.json") != activity
            or report.get("checks", {}).get("functional") is not False
            or report.get("functional_verification", {}).get("status") != "FAIL"):
        raise EvidenceError("measurement skip lacks a functional failure dependency")
    for corner in corners:
        skipped = report.get("stages", {}).get("metrics_" + corner)
        expected = {"passed": False, "complete": False,
                    "error": "valid workload activity unavailable"}
        if skipped not in (expected, dict(expected, blocked_by="functional")):
            raise EvidenceError("measurement skip differs from the functional dependency")
    for role, relative in (("testbench", "inputs/reference_tb.v"),
                           ("glsim_lib", "inputs/cells.v")):
        if snapshots.get(relative) != fixed_inputs[role]:
            raise EvidenceError("functional dependency uses different fixed inputs")
    compile_stage, compiled, _ = reader.execution("functional_compile")
    if compile_stage.get("passed") is not True or compiled["returncode"] != 0:
        raise EvidenceError("functional dependency did not compile successfully")
    stage, execution, text = reader.execution("functional", require_complete=False)
    functional = parse_functional(text, execution["returncode"], policy,
                                  timed_out=execution["timed_out"], legacy=False)
    if functional.get("termination") in ("trusted_testbench_watchdog", "declared_simulation_timeout"):
        if stage.get("passed") is not False:
            raise EvidenceError("functional timeout contradicts cached verdict")
        if "functional_groups" in stage and stage["functional_groups"] != functional:
                                                                      
            original = parse_functional(text, execution["returncode"], policy, legacy=False)
            if (execution["timed_out"] is not True or stage.get("complete") is not False
                    or stage["functional_groups"] != original):
                raise EvidenceError("functional timeout differs from cached groups")
        return ["functional_compile.log", "functional.log", "activity_result.json"]
    if (functional.get("complete") is not True or functional.get("requires_functional_recheck") is not False
            or stage.get("functional_groups") != functional
            or stage.get("passed") is not all(row["state"] == "PASS" for row in functional["groups"])):
        raise EvidenceError("functional dependency lacks a complete authenticated suite")
    evidence = ["functional_compile.log", "functional.log", "activity_result.json"]
    if private_regression.configuration(policy) is not None:
        if snapshots.get("inputs/smoke_tb.v") != fixed_inputs.get(private_regression.ROLE):
            raise EvidenceError("private regression dependency input binding differs")
        secondary = private_regression.replay(report["private_regression"],
            lambda path, expected: reader.hashed(reader.relative(path), expected), policy)
        functional = private_regression.combine(functional, secondary, policy)
        evidence.extend(("private_regression_compile.log", "private_regression.log"))
    if (functional["complete"] is not True
            or not any(row["state"] == "FAIL" for row in functional["groups"])
            or any(row["state"] not in ("PASS", "FAIL") for row in functional["groups"])):
        raise EvidenceError("measurement skip is not caused by a completed functional failure")
    return evidence


def shared_workload_rejected(reader, snapshots):
    stages = reader.report["stages"]
    if "power_stimulus" not in stages:
        return False
    profile, _ = activity_evidence.registered_power_profile(reader, snapshots)
    activity = reader.json("activity_result.json")
    if activity != stages.get("activity") or activity.get("passed") is not False:
        raise EvidenceError("activity rejection receipt mismatch")
    stage, run, log = activity_evidence.power_stimulus_execution(reader, profile, require_complete=False)
    if not run.get("output_error") and activity_evidence.power_wall_timeout(run, log):
        if (stage.get("passed") is not False or stage.get("complete") is not False
                or activity.get("complete") is not False or activity.get("error") != activity_evidence.POWER_TIMEOUT_ERROR):
            raise EvidenceError("power simulation timeout evidence disagrees")
        raise EvidenceError(activity_evidence.POWER_TIMEOUT_ERROR)
    if run.get("output_error"):
        return False
    if run["returncode"] == 1:
        last = log.rstrip().rpartition("\n")[2]
        return (stage.get("passed") is False and activity.get("complete") is False
                and activity.get("error") == "shared power simulation failed, see power_stimulus.log"
                and last.startswith("public_sim.Mismatch: ")
                and last not in ("public_sim.Mismatch: no RTL source under src/",
                                 "public_sim.Mismatch: candidate did not elaborate against the public interface"))
    checks = activity.get("checks", {})
    required = {"clock_period_and_edges", "reset_inactive", "unknown_activity_within_policy", "expected_duration"}
    if not (run["returncode"] == 0 and stage.get("passed") is True and stage.get("complete") is True
            and activity.get("complete") is True and set(checks) == required
            and checks["unknown_activity_within_policy"] is False
            and all(checks[key] is True for key in required - {"unknown_activity_within_policy"})):
        return False
    if (activity.get("window") != activity_evidence.power_window_receipt(reader, profile, log)
            or activity.get("scope") != profile["dut_scope"]
            or not finite(activity.get("unknown_bit_time_ratio"))
            or not profile.get("max_unknown_bit_time_ratio", 0) < activity["unknown_bit_time_ratio"] <= 1):
        raise EvidenceError("unknown activity rejection differs from workload evidence")
    preparation = activity["preparation"]
    if activity["vcd_sha256"] != preparation["vcd_sha256"]:
        raise EvidenceError("waveform identity differs from preparation")
    activity_evidence.validate_streamed_artifact(reader, profile["waveform_file"], preparation["source_sha256"])
    activity_evidence.validate_streamed_artifact(reader, "activity_window.vcd", activity["vcd_sha256"])
    return True


def bounded_activity_dependency(reader, policy, snapshots):
    """Recognize an authentic, completed operation outside the fixed bounds."""
    try:
        from . import activity_workloads
    except ImportError:
        import activity_workloads
    report = reader.report
    activity = report.get("stages", {}).get("activity", {})
    reason = "activity window does not match the bounded operation workload"
    if activity != {"passed": False, "complete": False, "error": reason}:
        return False
    if reader.json("activity_result.json") != activity:
        raise EvidenceError("activity rejection differs from raw report")
    profile, _ = activity_evidence.registered_power_profile(reader, snapshots)
    _, compiled, _ = reader.execution("functional_compile")
    _, execution, text = reader.execution("functional")
    if compiled["returncode"] != 0 or execution["returncode"] != 0 or execution["timed_out"]:
        raise EvidenceError("bounded activity dependency lacks a completed simulation")
    functional = parse_functional(text, execution["returncode"], policy, legacy=False)
    if not functional["complete"] or any(row["state"] != "PASS" for row in functional["groups"]):
        raise EvidenceError("bounded activity dependency lacks passing functional checks")
    original = profile["functional_profile"]
    activity_workloads.validate_functional_completion(text, original)
    try:
        activity_workloads.parse_window_markers(text, original)
        if "power_stimulus" in report["stages"]:
            _, run, log = activity_evidence.power_stimulus_execution(reader, profile)
            if run["returncode"] == 0:
                activity_workloads.parse_window_markers(log, profile)
    except activity_workloads.WindowBoundsError:
        return True
    raise EvidenceError("activity rejection is not a fixed operation bound violation")


def design_geometry_issue(item):
    """Only explicit design defects reported by the authenticated ODB exporter.

    The caller verifies identity, exit status and non-timeout. A rejected export
    cannot satisfy any dependent connectivity or LVS check.
    """
    code = item.get("code")
    if code in ("WRONG_SUPPLY_BINDING", "MASTER_TYPE_MISMATCH", "UNDECLARED_SUPPLY_NET"):
        return True
    if code == "MASTER_FOOTPRINT_MISMATCH":
        return all(isinstance(item.get(k), str) and item[k] for k in ("instance", "master"))
    if code == "UNCONNECTED_REQUIRED_SIGNAL_TERMINAL":
        return (item.get("io_type") in ("INPUT", "INOUT")
                and isinstance(item.get("endpoint"), str)
                and item["endpoint"].startswith("iterm:") and "/" in item["endpoint"])
    return False


def supply_geometry_dependency(geometry, power_checks, config):
    """Well pins on wrongly bound supplies depend on the failed PG checks."""
    if (power_checks.get("pg_tool_ok") is not True
            or power_checks.get("pg_pin_coverage") is not False
            or power_checks.get("pg_connectivity") is not False):
        return False
    unsupported = geometry["unsupported"]
    endpoints = {row["id"]: row for row in geometry.get("endpoints", [])}
    sources = set()
    for item in unsupported:
        if item.get("code") == "WRONG_SUPPLY_BINDING":
            endpoint = endpoints.get(item.get("endpoint"), {})
            declared = item.get("declared")
            allowed = config["power_nets"] if declared == "POWER" else config["ground_nets"]
            if (declared not in ("POWER", "GROUND") or item.get("net") in allowed
                    or endpoint.get("net") != item.get("net") or not endpoint.get("trusted_internal")
                    or endpoint.get("kind") != "iterm"):
                return False
            sources.add((item["net"], "trusted-lef:" + endpoint["master"] + "/" + endpoint["terminal"]))
    return bool(sources) and all(
        item.get("code") == "WRONG_SUPPLY_BINDING" or (
            item.get("code") == "UNSUPPORTED_NON_PG_WELL_GEOMETRY"
            and (item.get("net"), item.get("source")) in sources)
        for item in unsupported)


def missing_ground_dependency(reader, ports, commands, native, cached, pg_state, top, odb, geometry_sha, grounds):
    """A failed PG network and an authenticated absent port explain this one early exit."""
    reason = "IC-Atlas top ports: trusted ground is absent from reference ports"
    if (pg_state != "FAIL" or ports.get("error") != reason or not grounds
            or ports.get("schema_version") != 1 or ports.get("top") != top
            or ports.get("complete") is not False or ports.get("passed") is not False
            or len(commands) != 1 or commands[0].get("returncode") != 1
            or commands[0].get("timed_out", False) is not False
            or native.get("checks") != {"device_lvs": False} or cached.get("checks") != native["checks"]
            or reason not in reader.read("lvs/lvs.log").decode("utf-8")):
        return False
    # The error predates port binding in KLayout. Use the verified ODB contract,
    # not a missing field in the incomplete port report, as independent evidence.
    contract = reader.json("lvs/port_contract.json")
    if (not contract.get("ports") or contract.get("top") != top
            or contract.get("odb_sha256") != odb or contract.get("port_map_sha256") != geometry_sha
            or ports.get("odb_sha256", odb) != odb or ports.get("port_map_sha256", geometry_sha) != geometry_sha):
        return False
    names = [p["name"].upper() for p in contract["ports"]]
    return bool(all(names) and len(set(names)) == len(names)
                and not set(names).intersection(g.upper() for g in grounds))


def lvs_port_design_rejection(ports):
    reason = ports.get("error", "")
    if reason == "IC-Atlas top ports: active or non-input port has no physical cluster":
        return True
    if type(reason) is not str:
        return False
    match = re.fullmatch(r"IC-Atlas top ports: pin marker touches ([0-9]+) extracted clusters", reason)
    if match is None or int(match[1]) < 2:
        return False
    markers = ports.get("markers")
    if type(markers) is not list or not markers:
        return False
    for index, marker in enumerate(markers):
        if type(marker) is not dict or type(marker.get("clusters")) is not list:
            return False
        clusters = marker["clusters"]
        if any(type(cluster) is not int or cluster <= 0 for cluster in clusters):
            return False
        if len(set(clusters)) != len(clusters):
            return False
        expected = int(match[1]) if index == len(markers) - 1 else None
        if (expected is None and len(clusters) > 1) or (expected is not None and len(clusters) != expected):
            return False
    return True


def build_checkpoint_checks(report_path, policy_path, *, expected_result_sha256,
                            expected_odb_sha256, fixed_inputs, archive_manifest=None,
                            expected_archive_manifest_sha256=None, path_map=None,
                            functional_override=None):
    """Import caller-authenticated evidence; result hashes are not a trust origin."""
    policy = load_policy(policy_path)
    policy_sha = file_sha256(policy_path)
    identity = evaluation_identity(expected_odb_sha256, policy_sha, fixed_inputs)
    result = {"schema_version": 1, "check_policy_version": CHECK_POLICY_VERSION,
              "check_policy_sha256": policy_sha, "input_odb_sha256": expected_odb_sha256,
              "evaluation_inputs_sha256": identity,
              "evaluation_inputs": {"schema_version": 1, "input_odb_sha256": expected_odb_sha256,
                                    "check_policy_sha256": policy_sha, "fixed_inputs": dict(fixed_inputs)},
              "grading_status": "complete", "qualified": False,
              "functional": group_rows(policy, "functional"),
              "physical": group_rows(policy, "physical"), "metrics": {},
              "functional_suite_complete": False, "requires_functional_recheck": False,
              "source_binding": {"backend_result_sha256": expected_result_sha256,
                                 "archive_manifest_sha256": expected_archive_manifest_sha256},
              "errors": []}
    reader = EvidenceReader(report_path, expected_result_sha256,
                            archive_manifest=archive_manifest,
                            expected_archive_manifest_sha256=expected_archive_manifest_sha256,
                            path_map=path_map)
    report = reader.report
    if (type(report.get("schema_version")) is not int or report["schema_version"] != 1
            or report.get("odb_sha256") != expected_odb_sha256
            or report.get("top") != policy["top"]):
        raise EvidenceError("backend result belongs to another ODB")
    snapshots = {}
    for row in report.get("inputs", []):
        relative = reader.relative(row["snapshot"])
        reader.hashed(relative, row["snapshot_sha256"])
        require_sha(row["source_sha256"], "original input")
        if relative in snapshots and snapshots[relative] != row["snapshot_sha256"]:
            raise EvidenceError("conflicting input snapshot identities")
        snapshots[relative] = row["snapshot_sha256"]
    if snapshots.get("inputs/design.odb") != expected_odb_sha256:
        raise EvidenceError("ODB input snapshot not bound")
    for role, relative in (("sdc", "inputs/measure.sdc"), ("profile", "inputs/profile.json")):
        if snapshots.get(relative) != fixed_inputs[role]:
            raise EvidenceError("evaluation input differs from backend snapshot: " + role)
    config = reader.json("inputs/profile.json")
    if (config != report.get("effective_profile") or config.get("setup_policy") != "metric"
            or config.get("ir_drop_max_mv") != 54.0 or config.get("power_voltage") != 1.8):
        raise EvidenceError("backend profile differs from fixed group policy")
    if snapshots.get("inputs/ir_policy.json") != fixed_inputs["ir_supply_policy"]:
        raise EvidenceError("IR supply boundary differs from fixed evaluation inputs")
    for tool, info in report.get("tools", {}).items():
        if fixed_inputs.get("tool." + tool) != info.get("sha256"):
            raise EvidenceError("backend tool identity differs: " + tool)
    if not {"openroad", "klayout", "bash"} <= set(report.get("tools", {})):
        raise EvidenceError("backend tool identities incomplete")
    for key in RESOURCE_KEYS:
        filename = "rcx_patterns.rules" if key == "rcx_rules" else key + Path(config[key]).suffix
        if snapshots.get("inputs/" + filename) != fixed_inputs.get("resource." + key):
            raise EvidenceError("backend resource identity differs: " + key)
    for corner in config["corners"]:
        if snapshots.get("inputs/" + corner["name"] + ".lib") != fixed_inputs.get("liberty." + corner["name"]):
            raise EvidenceError("backend Liberty identity differs: " + corner["name"])
    if report.get("checks", {}).get("inputs_unchanged") is not True or report.get("changed_inputs") != []:
        raise EvidenceError("backend inputs were not preserved")
    rows = {row["id"]: row for row in result["physical"]}
    data = {}

    def evaluate(group_id, operation):
        try:
            passed, evidence = operation()
            rows[group_id].update(state="PASS" if passed else "FAIL",
                                  reason="required checks passed" if passed else "required check failed",
                                  evidence=evidence)
        except DesignDependency as exc:
            rows[group_id].update(state="NOT_RUN", reason=str(exc), evidence=exc.evidence)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            rows[group_id].update(state="ERROR", reason=str(exc))
            result["errors"].append(group_id + ": " + str(exc))

    def power():
        if "power" not in data:
            stage, execution, text = reader.execution("power")
            if text.splitlines().count("IC_ATLAS_EXTRA_DONE=1") != 1:
                raise EvidenceError("power stage normal end missing")
            flags = _markers(text, "IC_ATLAS_SIGNOFF=")
            required = ("design_identity", "pg_pin_coverage", "pg_connectivity", "pg_tool_ok", "cdl_export")
            if any(flags.get(key) not in ("0", "1") for key in required):
                raise EvidenceError("power checks incomplete")
            checks = {key: flags[key] == "1" for key in required}
            if checks != stage.get("checks"):
                raise EvidenceError("power raw checks differ from cached checks")
            if execution["returncode"] != 0 and all(checks.values()):
                raise EvidenceError("power checks claim success after a failed command")
            data["power"] = checks
        return data["power"]

    def identity_check():
        lef_names = {key + Path(config[key]).suffix for key in ("tech_lef", "cell_lef")}
        lefs = [{"path": row["snapshot"], "sha256": row["snapshot_sha256"]}
                for row in report["inputs"] if Path(row["snapshot"]).name in lef_names]
        if len(lefs) != 2:
            raise EvidenceError("trusted LEF identities incomplete")
        try:
            from . import trusted_odb
        except ImportError:
            import trusted_odb
        stage, execution, text = reader.execution("trusted_odb", require_complete=False)
        if text.splitlines().count("IC_ATLAS_TRUSTED_ODB_DONE=1") != 1 or execution["timed_out"]:
            raise EvidenceError("trusted ODB validation did not terminate normally")
        native = reader.json("trusted_odb.json")
        if (execution["returncode"] == 1 and native.get("complete") is False
                and native.get("checks") == {"trusted_odb_metadata": False}
                and native.get("errors") == ["ValueError: duplicate canonical LEF layer"]):
            expected = reader.json("trusted_odb_work/expected.metadata.json")
            expected_text = reader.read("trusted_odb_work/expected.tech.lef").decode("utf-8")
            if trusted_odb.canonical_layers(expected_text, expected["layers"]) != expected["layers"]:
                raise EvidenceError("trusted reference metadata differs from canonical LEF")
            candidate = reader.read("trusted_odb_work/actual.tech.lef").decode("utf-8")
            try:
                trusted_odb.canonical_layers(candidate, expected["layers"])
            except ValueError as exc:
                if str(exc) == "duplicate canonical LEF layer":
                    return False, ["trusted_odb.json", "trusted_odb_work/actual.tech.lef"]
                raise
            raise EvidenceError("candidate canonical LEF does not reproduce the reported rejection")
        trusted = _module(reader, "trusted_odb", "trusted_odb.json", ("trusted_odb_metadata",),
                          {"odb_sha256": expected_odb_sha256, "trusted_lefs": lefs})
        for artifact in trusted.get("artifacts", []):
            reader.hashed(artifact["path"], artifact["sha256"])
        expected = reader.json("trusted_odb_work/expected.metadata.json")
        actual = reader.json("trusted_odb_work/actual.metadata.json")
        differences = trusted_odb.compare_metadata(expected, actual)
        if "wire_integrity" in trusted:
            wiring = reader.json("trusted_odb_work/wire_references.json")
            wire_errors = trusted_odb.wire_mismatches(wiring)
            if trusted["wire_integrity"] is not (not wire_errors):
                raise EvidenceError("wire integrity differs from raw terminal references")
            differences += wire_errors
        if (trusted_odb.fingerprint(expected) != trusted.get("expected_metadata_sha256")
                or trusted_odb.fingerprint(actual) != trusted.get("actual_metadata_sha256")
                or differences != trusted.get("mismatches")
                or (not differences) != trusted["checks"]["trusted_odb_metadata"]):
            raise EvidenceError("trusted library verdict differs from complete metadata comparison")
        return (trusted["checks"]["trusted_odb_metadata"] and power()["design_identity"]
                and report.get("checks", {}).get("inputs_unchanged") is True
                and report.get("changed_inputs") == []), ["trusted_odb.json", "power.log", "inputs/*"]

    evaluate("P01_identity", identity_check)
    if rows["P01_identity"]["state"] != "PASS":
        for row in result["physical"][1:]:
            row.update(state="NOT_RUN", reason="trusted library or input identity not established")
        result["functional"] = group_rows(policy, "functional", "NOT_RUN", "trusted library or input identity not established")
        result["grading_status"] = "evidence_error" if result["errors"] else "complete"
        return result

    def backend(corner):
        name = "backend_" + corner
        if name not in data:
            stage, execution, text = reader.execution(name)
            if text.splitlines().count("IC_ATLAS_INFO=endorse_signoff_done=1") != 1:
                raise EvidenceError("backend normal end missing")
            if _markers(text, "IC_ATLAS_PROCESS=").get("signoff_rc") != "0":
                raise EvidenceError("inner backend process failed")
            flags = _markers(text, "IC_ATLAS_SIGNOFF=")
            metrics = _numbers(text, ("route_drc_count", "unrouted_multipin"))
            if flags != stage.get("flags") or any(metrics.get(key) != value for key, value in stage.get("metrics", {}).items()):
                raise EvidenceError("backend raw values differ from cached values")
            data[name] = (flags, metrics, stage)
        return data[name]

    corners = [corner["name"] for corner in config["corners"]]

    def corner_flags(names):
        passed = True
        for corner in corners:
            flags, _, _ = backend(corner)
            if any(flags.get(name) not in ("0", "1") for name in names):
                raise EvidenceError("required backend flags missing")
            passed &= all(flags[name] == "1" for name in names)
        return passed, ["backend_" + name + ".log" for name in corners]

    for group_id, flags in (("P02_placement", ("placement_complete", "placement_legal")),
                            ("P04_hold", ("hold_tool_ok", "hold_clean")),
                            ("P05_drv", ("drv_tool_ok", "drv_clean")),
                            ("P06_antenna", ("antenna_tool_ok", "antenna_clean"))):
        evaluate(group_id, lambda flags=flags: corner_flags(flags))

    def routing():
        passed, evidence = corner_flags(("route_complete",))
        for corner in corners:
            count = backend(corner)[1].get("unrouted_multipin")
            if not finite(count) or count < 0 or int(count) != count:
                raise EvidenceError("invalid unrouted network count")
            passed &= count == 0
        return passed, evidence

    def gds_export():
        passed, evidence = corner_flags(("gds_build_ok",))
        for corner in corners:
            path = "corner_" + corner + "/6_final.gds"
            if backend(corner)[0]["gds_build_ok"] == "1" and not reader.read(path):
                raise EvidenceError("empty exported GDS")
            evidence.append(path)
        return passed, evidence

    def drc():
        try:
            from . import drc_report
        except ImportError:
            import drc_report
        passed, evidence = corner_flags(("drc_tool_ok",))
        for corner in corners:
            flags, metrics, stage = backend(corner)
            count = metrics.get("route_drc_count")
            if not finite(count) or count < 0 or int(count) != count:
                raise EvidenceError("invalid DRC count")
            if flags["drc_tool_ok"] == "1":
                raw = reader.read("corner_" + corner + "/6_drc.lyrdb")
                parsed = drc_report.validate_drc_report_bytes(raw, report["top"])
                cached = stage.get("drc_report", {})
                if parsed["item_count"] != count or any(parsed.get(key) != cached.get(key) for key in ("passed", "item_count")):
                    raise EvidenceError("DRC report differs from backend result")
                passed &= parsed["passed"] and count == 0
        return passed, evidence

    def measurement():
        if any(report.get("stages", {}).get("metrics_" + corner, {}).get("error")
               == "valid workload activity unavailable" for corner in corners):
            if shared_workload_rejected(reader, snapshots):
                return False, ["power_stimulus.log", "activity_result.json", "inputs/activity_workload.json"]
            if bounded_activity_dependency(reader, policy, snapshots):
                evidence = ["functional.log", "activity_result.json", "inputs/activity_workload.json"]
                if "power_stimulus" in report["stages"]:
                    evidence.append("power_stimulus.log")
                return False, evidence
            evidence = functional_measurement_dependency(reader, policy, fixed_inputs, snapshots, corners)
            raise DesignDependency("functional verification rejected the design; measurement not run", evidence)
        measured = []
        for corner in corners:
            stage, execution, text = reader.execution("metrics_" + corner, require_complete=False)
            raw = _markers(text, "IC_ATLAS_METRIC=")
            if (execution["returncode"] == 0 and not execution["timed_out"]
                    and raw.get("parasitics_valid") == "0" and raw.get("grader_spef_bytes") == "0"
                    and raw.get("grader_spef_sha256") == "none"
                    and set(("wns_ns", "effcp_ns", "power_mw", "chip_area_um2", "cell_count",
                             "die_area_um2", "core_area_um2", "drc_count")) <= set(raw)
                    and stage.get("error") in ("non-finite metric: wns_ns", "non-finite metric: effcp_ns",
                                               "non-finite metric: power_mw")):
                numbers = {key: float(raw[key]) for key in ("wns_ns", "effcp_ns", "power_mw")}
                if any(math.isnan(value) for value in numbers.values()):
                    return False, ["metrics_" + corner + ".log"]
            reader.execution("metrics_" + corner)
            values = _numbers(text, ("wns_ns", "effcp_ns", "chip_area_um2", "die_area_um2",
                                    "core_area_um2", "power_mw", "cell_count", "drc_count",
                                    "parasitics_valid", "grader_spef_bytes"))
            for key, value in stage.get("metrics", {}).items():
                if values.get(key) != value:
                    raise EvidenceError("raw measurement differs from cached result")
            positive = ("effcp_ns", "chip_area_um2", "die_area_um2", "core_area_um2",
                        "cell_count", "power_mw", "grader_spef_bytes")
            if any(not finite(values.get(key)) for key in positive):
                raise EvidenceError("required scoring measurement missing or invalid")
            if (execution["returncode"] != 0 or values.get("parasitics_valid") != 1
                    or not finite(values.get("wns_ns")) or int(values["cell_count"]) != values["cell_count"]):
                return False, ["metrics_" + name + ".log" for name in corners]
            if any(values[key] <= 0 for key in positive):
                return False, ["metrics_" + name + ".log" for name in corners]
            spef = reader.hashed("corner_" + corner + "/grader_extract.spef",
                                 _markers(text, "IC_ATLAS_METRIC=").get("grader_spef_sha256"))
            if len(spef) != values["grader_spef_bytes"]:
                raise EvidenceError("measured SPEF byte count differs from artifact")
            energy, energy_evidence = activity_evidence.benchmark_energy(reader, snapshots, corner, values)
            values.update(energy)
            result.setdefault("benchmark_energy_evidence", {})[corner] = energy_evidence
            measured.append(values)
        try:
            from . import i2c_performance
        except ImportError:
            import i2c_performance
        # verify.metric_result requires zero DRC violations before bus replay.
        # P08 independently checks the DRC database against the backend log.
        flags, routing_metrics, _ = backend(corners[0])
        if (flags.get("drc_tool_ok") == "1"
                and performance_skipped_for_drc(report, rows["P08_drc"], corners[0], measured[0],
                                                routing_metrics["route_drc_count"])):
            raise DesignDependency("I2C performance requires a DRC-clean design",
                                   rows["P08_drc"]["evidence"])
        performance = i2c_performance.replay(reader, snapshots, fixed_inputs,
                                           measured[0]["effcp_ns"], corners[0])
        result["performance_evidence"] = performance
        result["metrics"] = dict(measured[0], **performance["metrics"])
        result["metrics"]["area_um2"] = measured[0]["chip_area_um2"]
        return True, ["metrics_" + name + ".log" for name in corners] + [
            "functional.log", "power_stimulus.log", "activity_result.json", "activity_window.vcd", "inputs/activity_workload.json",
            "performance_compile.log", "performance.log", "inputs/performance_tb.v"]

    evaluate("P03_routing", routing)
    evaluate("P07_gds_export", gds_export)
    evaluate("P08_drc", drc)
    evaluate("P09_measurement", measurement)
    evaluate("P10_pg_pins", lambda: (power()["pg_pin_coverage"], ["power.log"]))
    evaluate("P11_pg_network", lambda: (power()["pg_tool_ok"] and power()["pg_connectivity"], ["power.log"]))

    def geometry_export():
        if "geometry" in data:
            return data["geometry"]
        exported, execution, text = reader.execution("geometry_export", require_complete=False)
        raw = reader.read("geometry.json")
        geometry_sha = digest(raw)
        geometry = parse_json(raw)
        if (geometry.get("schema_version") != 1
                or geometry.get("top") != report["top"] or geometry.get("odb_sha256") != expected_odb_sha256):
            raise EvidenceError("geometry belongs to another design")
        unsupported = geometry.get("unsupported", [])
        if (execution["returncode"] == 1 and not execution["timed_out"]
                and text.splitlines().count("IC_ATLAS_CONNECTIVITY_EXPORT_COMPLETE=0") == 1
                and geometry.get("complete") is False and type(unsupported) is list and unsupported
                and all(type(item) is dict for item in unsupported)
                and (all(design_geometry_issue(item) for item in unsupported)
                     or supply_geometry_dependency(geometry, power(), config))):
            raise DesignDependency("geometry export rejected the design: " +
                                   ", ".join(sorted({item["code"] for item in unsupported})), ["geometry.json"])
        if (geometry.get("complete") is not True or exported.get("complete") is not True
                or exported.get("geometry_sha256") != geometry_sha or execution["returncode"] != 0
                or execution["timed_out"]):
            raise EvidenceError("geometry export did not complete")
        data["geometry"] = (geometry, geometry_sha)
        return data["geometry"]

    def connected(check):
        _, geometry_sha = geometry_export()
        native = _module(reader, "connectivity", "connectivity.json",
                         ("signal_connectivity", "pg_metal_connectivity"), {"geometry_sha256": geometry_sha})
        return native["checks"][check], ["geometry.json", "connectivity.json", "connectivity.log"]

    evaluate("P12_signal_metal", lambda: connected("signal_connectivity"))
    evaluate("P13_pg_metal", lambda: connected("pg_metal_connectivity"))

    def device_lvs():
        _, geometry_sha = geometry_export()
        if rows["P07_gds_export"]["state"] == "FAIL":
            raise DesignDependency("GDS export rejected the design", rows["P07_gds_export"]["evidence"])
        if not power()["cdl_export"]:
            return False, ["power.log"]
        gds = "corner_" + corners[0] + "/6_final.gds"
        cdl = "power/reference.cdl"
        masters = next(relative for relative in snapshots if Path(relative).name.startswith("cell_cdl."))
        bindings = {"gds_sha256": digest(reader.read(gds)), "reference_cdl_sha256": digest(reader.read(cdl)),
                    "masters_sha256": snapshots[masters], "port_map_sha256": geometry_sha,
                    "odb_sha256": expected_odb_sha256, "ground_nets": config["ground_nets"]}
        cached, execution, _ = reader.execution("lvs", require_complete=False)
        native = reader.json("lvs/result.json")
        if any(native.get(key) != value for key, value in bindings.items()):
            raise EvidenceError("LVS input bindings differ")
        for artifact in native.get("artifacts", {}).values():
            reader.hashed(artifact["path"], artifact["sha256"])
        if native.get("complete") is False and execution["returncode"] == 1 and not execution["timed_out"]:
            port_artifact = native.get("artifacts", {}).get("port_binding.json")
            if port_artifact:
                ports = parse_json(reader.hashed(port_artifact["path"], port_artifact["sha256"]))
                reason = ports.get("error")
                commands = native.get("commands", [])
                if missing_ground_dependency(reader, ports, commands, native, cached,
                        rows["P11_pg_network"]["state"], report["top"], expected_odb_sha256,
                        geometry_sha, config["ground_nets"]):
                    raise DesignDependency("supply network check failed and ground port is missing",
                        ["power.log", "geometry.json", "lvs/port_contract.json", "lvs/lvs.log"])
                if (ports.get("schema_version") == 1 and ports.get("top") == report["top"]
                        and ports.get("odb_sha256") == expected_odb_sha256
                        and ports.get("port_map_sha256") == geometry_sha
                        and ports.get("passed") is False and ports.get("complete") is False
                        and lvs_port_design_rejection(ports) and len(commands) == 1
                        and commands[0].get("returncode") == 1 and not commands[0].get("timed_out")
                        and reason in reader.read("lvs/lvs.log").decode("utf-8")
                        and cached.get("checks") == native.get("checks") == {"device_lvs": False}):
                    return False, [gds, cdl, "lvs/port_binding.json", "lvs/lvs.log"]
        native = _module(reader, "lvs", "lvs/result.json", ("device_lvs",), bindings)
        if native["checks"]["device_lvs"] and (not native.get("commands")
                or any(command.get("returncode") != 0 or command.get("timed_out") for command in native["commands"])):
            raise EvidenceError("LVS lacks successful native execution receipts")
        try:
            from . import lvs
        except ImportError:
            import lvs
        artifacts = {name: native["artifacts"][name]["path"]
                     for name in ("database", "extracted", "verification", "ports")}
        artifacts.update(top=report["top"], ground_nets=config["ground_nets"],
                         port_contract=reader.json("lvs/port_contract.json"))
        parsed = lvs.parse_lvs_result(reader.read("lvs/lvs.log").decode("utf-8"),
                                     native["commands"][0]["returncode"], artifacts,
                                     read_artifact=reader.read)
        if any(parsed[key] != native[key] for key in ("complete", "checks", "comparison", "reasons")):
            raise EvidenceError("LVS native readback differs from cached verdict")
        return parsed["checks"]["device_lvs"], [gds, cdl, "lvs/result.json"]

    evaluate("P14_device_lvs", device_lvs)

    def static_ir_drop():
        for dependency in ("P09_measurement", "P10_pg_pins", "P11_pg_network"):
            if rows[dependency]["state"] != "PASS":
                raise DesignDependency("static IR requires " + dependency, rows[dependency]["evidence"])
        corner = corners[0]
        skipped = report.get("stages", {}).get("static_ir", {})
                                                                    
        if (skipped.get("blocked_by") == ["timing_metrics:" + corner]
                and skipped.get("complete") is False and skipped.get("passed") is False
                and skipped.get("error") == "qualified activity, extracted power and connected supplies are required"
                and report.get("checks", {}).get("timing_metrics:" + corner) is False
                and rows["P08_drc"]["state"] == "FAIL"
                and result["metrics"].get("drc_count", 0) > 0):
            raise DesignDependency("DRC rejected the design; static IR not run", rows["P08_drc"]["evidence"])
        paths = {
            "odb": "inputs/design.odb", "tech_lef": "inputs/tech_lef.tlef",
            "cell_lef": "inputs/cell_lef.lef", "liberty": "inputs/" + corner + ".lib",
            "spef": "corner_" + corner + "/grader_extract.spef", "vcd": "activity_window.vcd",
            "sdc": "inputs/measure.sdc", "rc_setup": "inputs/rc_setup_tcl.tcl",
            "openroad_checks": "bundle/openroad_checks.tcl",
            "reference_power": "activity_power_" + corner + "/power.json",
            "activity_result": "activity_result.json", "ir_policy": "inputs/ir_policy.json",
        }
        bindings = {name: digest(reader.read(path)) for name, path in paths.items()}
        policy_data = reader.json("inputs/ir_policy.json")
        replayed = static_ir.replay(lambda name: reader.read("static_ir/" + name), policy_data, bindings)
        cached = report.get("stages", {}).get("static_ir", {})
        for key in ("schema_version", "complete", "passed", "checks", "metrics", "input_sha256", "source_mapping", "rejection"):
            if replayed.get(key) != cached.get(key):
                raise EvidenceError("static IR native replay differs from cached stage: " + key)
        if json.dumps(replayed.get("power_balance"), sort_keys=True) != json.dumps(cached.get("power_balance"), sort_keys=True):
            raise EvidenceError("static IR native replay differs from cached stage: power_balance")
        if replayed.get("complete") is not True:
            raise EvidenceError("static IR native execution incomplete")
        result["metrics"].update(replayed["metrics"])
        return replayed["passed"], ["static_ir/" + name for name in replayed["artifacts"]]

    evaluate("P15_static_ir_drop", static_ir_drop)
    ir_row = rows["P15_static_ir_drop"]
    if ir_row["state"] == "FAIL":
        ir = report["stages"]["static_ir"]
        if "rejection" in ir:
            ir_row["reason"] = ir["rejection"]["reason"]
        else:
            reasons = {reason for item in ir["source_mapping"]["contacts"] for reason in item["errors"]}
            if not ir["checks"]["paired_supply_loss"]:
                reasons.add("paired_supply_loss_exceeded")
            ir_row["reason"] = ", ".join(sorted(reasons)) or "required check failed"
    if functional_override is not None:
        functional = import_functional_receipt(functional_override, result, reader, policy)
    else:
      try:
        if snapshots.get("inputs/reference_tb.v") != fixed_inputs["testbench"] or snapshots.get("inputs/cells.v") != fixed_inputs["glsim_lib"]:
            functional = {"groups": group_rows(policy, "functional"), "complete": False,
                          "requires_functional_recheck": True, "reason": "functional inputs use an earlier suite"}
        else:
            _, compiled, _ = reader.execution("functional_compile", require_complete=False)
            if compiled["returncode"] != 0 or compiled["timed_out"]:
                functional = {"groups": group_rows(private_regression.primary_policy(policy), "functional", "FAIL", "trusted GL compile failed"),
                              "complete": False, "requires_functional_recheck": False, "metrics": {}}
            else:
                _, execution, text = reader.execution("functional", require_complete=False)
                functional = parse_functional(text, execution["returncode"], policy,
                                              timed_out=execution["timed_out"], legacy=False)
            if private_regression.configuration(policy) is not None:
                if snapshots.get("inputs/smoke_tb.v") != fixed_inputs.get(private_regression.ROLE):
                    raise EvidenceError("private regression input binding missing or changed")
                secondary = private_regression.replay(report["private_regression"],
                    lambda path, expected: reader.hashed(reader.relative(path), expected), policy)
                functional = private_regression.combine(functional, secondary, policy)
      except (OSError, ValueError, TypeError, KeyError) as exc:
        functional = {"groups": group_rows(policy, "functional"), "complete": False,
                      "requires_functional_recheck": True, "reason": str(exc)}
    result["functional"] = functional["groups"]
    result["functional_suite_complete"] = functional["complete"]
    result["requires_functional_recheck"] = functional["requires_functional_recheck"]
    # Functional cycles are diagnostic. Performance comes from the physical measurement.
    result["functional_diagnostics"] = functional.get("metrics", {})
    result["metrics"].update({k: value for k, value in result["functional_diagnostics"].items()
                              if k in ("pass_count", "total_count")})
    if result["errors"]:
        result["grading_status"] = "infrastructure_error"
    elif result["requires_functional_recheck"]:
        result["grading_status"] = "requires_functional_recheck"
    elif not functional["complete"]:
        result["grading_status"] = "complete"
    result["qualified"] = (result["grading_status"] == "complete" and functional["complete"]
                           and all(row["state"] == "PASS" for row in result["functional"] + result["physical"]))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-result", type=Path, required=True)
    parser.add_argument("--expected-result-sha256", required=True)
    parser.add_argument("--odb-sha256", required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--evaluation-inputs-file", type=Path, required=True)
    parser.add_argument("--archive-manifest", type=Path)
    parser.add_argument("--expected-archive-manifest-sha256")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    fixed = parse_json(args.evaluation_inputs_file.read_bytes())["fixed_inputs"]
    report = build_checkpoint_checks(args.backend_result, args.policy,
                                    expected_result_sha256=args.expected_result_sha256,
                                    expected_odb_sha256=args.odb_sha256, fixed_inputs=fixed,
                                    archive_manifest=args.archive_manifest,
                                    expected_archive_manifest_sha256=args.expected_archive_manifest_sha256)
    with args.output.open("x") as stream:
        stream.write(json.dumps(report, indent=2, allow_nan=False) + "\n")


if __name__ == "__main__":
    main()
