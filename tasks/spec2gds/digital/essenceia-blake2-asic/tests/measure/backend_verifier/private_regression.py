"""Score the supplemental functional fixture as a separate, verifier-only GL suite."""

import hashlib
import math
from pathlib import Path
import re


GROUP = {"id": "F_private_regression", "members": ["supplemental_functional_suite"]}
ROLE = "private_regression_testbench"
CHACHA_TB = "ed5e3976a80c4ea89821996c8ce89ebd78fb2933eac319698b62e55be07f96e4"
JPEG_TB = "1d9fd0bdc6616027f47761258ef48644162f2d496602885b8ae05e5ab897953a"


def configuration(policy):
    config = policy.get("private_regression")
    groups = [group for group in policy["functional"] if group["id"] == GROUP["id"]]
    if config is None:
        if groups:
            raise ValueError("private regression group has no configuration")
        return None
    if (type(config) is not dict or set(config) != {"schema_version", "testbench", "sha256", "timeout_seconds"}
            or type(config["schema_version"]) is not int or config["schema_version"] != 1
            or config["testbench"] != "smoke_tb.v" or type(config["sha256"]) is not str
            or not re.fullmatch(r"[0-9a-f]{64}", config["sha256"])
            or type(config["timeout_seconds"]) is not int or config["timeout_seconds"] != 3600
            or groups != [GROUP] or policy["functional"][-1] != GROUP):
        raise ValueError("invalid private regression policy")
    return config


def primary_policy(policy):
    if configuration(policy) is None:
        return policy
    return dict(policy, functional=policy["functional"][:-1], private_regression=None)


def fixture(policy, directory):
    config = configuration(policy)
    if config is None:
        return None
    path = Path(directory) / config["testbench"]
    if path.is_symlink() or not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest() != config["sha256"]:
        raise ValueError("private regression testbench missing or changed")
    return path


def completed_negative(text, config, counts, metrics):
    """Recognize the exact final fatal of a signed, fully executed fixture."""
    if config["sha256"] != "19017b8924e45de19925c69e863950b21c31b6b7b626bb065dc8a593f821b1ae" or not 0 <= counts[0] < counts[1] == 3:
        return False
    passed = int(counts[0])
    cycles = metrics.get("total_op_cycles", 0)
    if metrics.get("op_count") != 3 or not (cycles > 0):
        return False
    lines = text.strip().splitlines()
    if len(lines) != 3 - passed + 6 or lines[-6:-2] != [
        f"IC_ATLAS_METRIC=pass_count={passed}",
        "IC_ATLAS_METRIC=total_count=3",
        f"IC_ATLAS_METRIC=total_op_cycles={int(cycles)}",
        "IC_ATLAS_METRIC=op_count=3",
    ]:
        return False
    if (not re.fullmatch(r"FATAL: (?:[^:\n]*/)?smoke_tb\.v:80: BLAKE2s directed mismatch", lines[-2])
            or not re.fullmatch(r"\s*Time: \d+\s+Scope: smoke_tb", lines[-1])):
        return False
    # Mismatches must occur in fixture order. A missing output is printed as got=-1.
    expected = iter([(32, '508c5e8c327c14e2e1a72ba34eeb452f37458b209ed63a294d999b4c86675982'), (32, '8984fa8b82801281a6ca4c3aefea2f6d0efb87f63c51b3fd11445532530df520'), (16, '45359cfa893bde4446086f814dc1af8700000000000000000000000000000000')])
    for line in lines[:-6]:
        hit = re.fullmatch(r"mismatch nn=(16|32) got=(-?\d{1,2}) observed=([0-9a-fxz]{64}) expected=([0-9a-f]{64})", line)
        if not hit or not -1 <= int(hit[2]) <= int(hit[1]):
            return False
        if hit[1] == hit[2] and hit[3] == hit[4]:
            return False
        if (int(hit[1]), hit[4]) not in expected:
            return False
    return True


def parse(text, returncode, timed_out, policy):
    config = configuration(policy)
    if config is None:
        raise ValueError("private regression policy required")
    if type(returncode) is not int or type(timed_out) is not bool:
        raise ValueError("private regression execution receipt missing")
    metrics, invalid_performance, seen = {}, [], set()
    performance_names = {"total_op_cycles", "op_count", "avg_op_cycles", "total_cycles", "perf_ns"}
    for line in text.splitlines():
        if line.startswith("IC_ATLAS_METRIC="):
            payload = line.removeprefix("IC_ATLAS_METRIC=")
            if "=" not in payload:
                raise ValueError("malformed private regression metric")
            name, literal = payload.split("=", 1)
            if not name or name in seen:
                raise ValueError("duplicate private regression metric")
            seen.add(name)
            try:
                value = float(literal)
            except ValueError:
                if name in performance_names and re.fullmatch(r"[xXzZ]+", literal.strip()):
                    invalid_performance.append(name)
                    continue
                raise
            if not math.isfinite(value):
                if name in performance_names:
                    invalid_performance.append(name)
                    continue
                raise ValueError("nonfinite private regression metric")
            if name in performance_names and (value < 0 or (
                    name in {"total_op_cycles", "op_count", "total_cycles"} and not value.is_integer())):
                invalid_performance.append(name)
                continue
            metrics[name] = value
    if invalid_performance:
        metrics = {name: value for name, value in metrics.items() if name not in performance_names}
    counts = [metrics.get(name) for name in ("pass_count", "total_count")]
    valid = all(type(value) is float and value.is_integer() for value in counts)
    valid = valid and 0 <= counts[0] <= counts[1] and counts[1] > 0
    diagnostics = ["invalid private regression performance metric: " + name for name in invalid_performance]
    summaries = []
    for line in text.splitlines():
        match = None
        if config["sha256"] == CHACHA_TB:
            match = re.fullmatch(r"Passed/Failed ([0-9]+)/0", line)
            normal = bool(match and valid and int(match[1]) == counts[0] == counts[1])
        elif config["sha256"] == JPEG_TB:
            match = re.fullmatch(r"SMOKE SUMMARY: checks=([0-9]+) passed=([0-9]+) failed=0", line)
            normal = bool(match and valid and int(match[1]) == int(match[2]) == counts[0] == counts[1])
        else:
            normal = False
        if normal:
            summaries.append(line)
        elif re.search(r"\b(?:FAIL(?:ED|URE)?|FATAL|ERROR|TIMEOUT|WATCHDOG|MISMATCH)\b", line, re.I):
            diagnostics.append(line)
    if len(summaries) > 1:
        raise ValueError("duplicate private regression completion summary")
    if config["sha256"] in (CHACHA_TB, JPEG_TB) and valid and counts[0] == counts[1] and len(summaries) != 1:
        diagnostics.append("missing private regression completion summary")
    if not valid:
        diagnostics.append("missing or invalid private regression assertion counts")
    if metrics.get("errors", 0) != 0:
        diagnostics.append("nonzero private regression errors metric")
    complete = bool(valid and returncode == 0 and not timed_out)
    if valid and not timed_out and returncode == 1 and not invalid_performance:
        complete = completed_negative(text, config, counts, metrics)
    passed = complete and counts[0] == counts[1] and not diagnostics
    return {"passed": passed, "complete": complete, "metrics": metrics, "diagnostics": diagnostics,
            "recognized_zero_failure_summary": summaries}


def combine(primary, secondary, policy):
    if configuration(policy) is None:
        return primary
    if [row["id"] for row in primary["groups"]] != [group["id"] for group in primary_policy(policy)["functional"]]:
        raise ValueError("primary functional group membership differs")
    for name in ("passed", "complete"):
        if type(secondary.get(name)) is not bool:
            raise ValueError("invalid private regression verdict")
    row = {"id": GROUP["id"], "state": "PASS" if secondary["passed"] else "FAIL",
           "reason": "supplemental functional suite passed" if secondary["passed"] else "supplemental functional suite failed or incomplete",
           "evidence": [{"check_id": GROUP["members"][0], "passed": secondary["passed"]}]}
    return dict(primary, groups=primary["groups"] + [row], complete=primary["complete"] and secondary["complete"],
                private_regression=secondary)


def execute(policy, testbench, design, library, output, run_command, environment, tools):
    config = configuration(policy)
    if config is None:
        raise ValueError("private regression policy required")
    if hashlib.sha256(Path(testbench).read_bytes()).hexdigest() != config["sha256"]:
        raise ValueError("private regression input changed before execution")
    output = Path(output)
    compiled = output / "private_regression.vvp"
    compile_receipt, unused = run_command(
        [tools["iverilog"], "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-o", compiled, design, testbench, library],
        output, environment, config["timeout_seconds"], output / "private_regression_compile.log")
    receipts = {"compile": compile_receipt}
    if compile_receipt["returncode"] != 0 or compile_receipt["timed_out"] or compile_receipt.get("output_error"):
        parsed = {"passed": False, "complete": False, "metrics": {}, "diagnostics": ["private regression compile failed"],
                  "recognized_zero_failure_summary": []}
    else:
        execution, text = run_command([tools["vvp"], compiled], output, environment,
                                      config["timeout_seconds"], output / "private_regression.log")
        receipts["execution"] = execution
        parsed = parse(text, execution["returncode"], execution["timed_out"], policy)
        if execution.get("output_error"):
            parsed.update(passed=False, complete=False)
    if hashlib.sha256(Path(testbench).read_bytes()).hexdigest() != config["sha256"]:
        raise ValueError("private regression input changed during execution")
    return dict(receipts, parsed=parsed)


def replay(receipt, read_artifact, policy):
    compile_receipt = receipt.get("compile", {})
    command = compile_receipt.get("argv")
    if (type(command) is not list or len(command) != 9
            or any(type(value) is not str for value in command)
            or Path(command[0]).name != "iverilog"
            or command[1:5] != ["-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-o"]
            or [Path(value).name for value in command[5:]] != ["private_regression.vvp", "6_final.v", "smoke_tb.v", "cells.v"]):
        raise ValueError("private regression compile command differs")
    read_artifact(compile_receipt["log"], compile_receipt["log_sha256"])
    if type(compile_receipt.get("returncode")) is not int or type(compile_receipt.get("timed_out")) is not bool:
        raise ValueError("private regression compile receipt missing")
    if compile_receipt["returncode"] != 0 or compile_receipt["timed_out"] or compile_receipt.get("output_error"):
        parsed = {"passed": False, "complete": False, "metrics": {}, "diagnostics": ["private regression compile failed"],
                  "recognized_zero_failure_summary": []}
    else:
        execution = receipt.get("execution", {})
        argv = execution.get("argv")
        if (type(argv) is not list or len(argv) != 2 or type(argv[0]) is not str
                or Path(argv[0]).name != "vvp" or argv[1] != command[5]):
            raise ValueError("private regression execution command differs")
        text = read_artifact(execution["log"], execution["log_sha256"]).decode("utf-8", errors="strict")
        parsed = parse(text, execution.get("returncode"), execution.get("timed_out"), policy)
        if execution.get("output_error"):
            parsed.update(passed=False, complete=False)
    if receipt.get("parsed") != parsed:
        raise ValueError("private regression verdict differs from raw log")
    return parsed
