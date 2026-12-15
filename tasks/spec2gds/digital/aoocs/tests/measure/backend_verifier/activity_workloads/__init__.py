"""Hash-bound instrumentation of trusted functional suites for activity power."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path


class WorkloadError(ValueError):
    pass


def load_profile(path: str | Path) -> dict:
    value = json.loads(Path(path).read_bytes())
    if not isinstance(value, dict):
        raise WorkloadError("activity workload profile must be an object")
    if value.get("schema_version") != 1:
        raise WorkloadError("unsupported activity workload schema")
    if value.get("instrumenter") == "public_gate_replay_v2":
        lo, hi = value.get("min_window_cycles"), value.get("max_window_cycles")
        if (type(lo) is not int or lo < 2 or "max_window_cycles" not in value
                or (hi is not None and (type(hi) is not int or hi < lo))):
            raise WorkloadError("invalid gate cycle contract")
        original = value["functional_profile"]
        shared = ("design_top", "source_tb_sha256", "expected_period_ns", "clock_signal",
                  "reset_signal", "reset_inactive")
        if (not value.get("driver_sha256") or value["dut_scope"] != "cf_public_tb.dut"
                or any(value[key] != original[key] for key in shared)):
            raise WorkloadError("invalid gate replay profile")
        return value
    if value.get("instrumenter") != "aoocs_four_channel_dma_v1":
        raise WorkloadError("unsupported activity workload instrumenter")
    return value


def parse_window_markers(text: str, profile: dict) -> dict:
    prefix = profile["marker_prefix"]
    records = []
    for line in text.splitlines():
        if line.startswith(prefix):
            try:
                record = json.loads(line[len(prefix):])
            except json.JSONDecodeError as error:
                raise WorkloadError("invalid activity window JSON") from error
            if (type(record) is not dict or set(record) != {"event", "time_ns", "cycle"}
                    or type(record["time_ns"]) not in (int, float)
                    or not math.isfinite(record["time_ns"]) or record["time_ns"] < 0
                    or type(record["cycle"]) is not int or record["cycle"] < 0):
                raise WorkloadError("invalid activity window record")
            records.append(record)
    if len(records) != 2 or [record["event"] for record in records] != ["begin", "end"]:
        raise WorkloadError("activity window requires exactly one ordered begin and end")
    start, end = records
    cycles = end["cycle"] - start["cycle"]
    duration = end["time_ns"] - start["time_ns"]
    if profile.get("instrumenter") == "public_gate_replay_v2":
        if not ((profile["min_window_cycles"] <= cycles and (
                (profile.get("instrumenter") == "public_gate_replay_v2"
                 and profile["max_window_cycles"] is None)
                or cycles <= profile["max_window_cycles"])) and
                math.isclose(duration, cycles * profile["expected_period_ns"], rel_tol=0, abs_tol=1e-6)):
            raise WorkloadError("invalid gate replay duration")
        return {"begin_ns": start["time_ns"], "end_ns": end["time_ns"],
                "begin_cycle": start["cycle"], "end_cycle": end["cycle"],
                "cycles": cycles, "source_duration_ns": duration, "duration_ns": duration}
    if (cycles != profile["expected_window_cycles"]
            or not math.isclose(duration, profile["expected_window_duration_ns"], rel_tol=0, abs_tol=1e-6)
            or not math.isclose(duration, cycles * profile["expected_period_ns"], rel_tol=0, abs_tol=1e-6)):
        raise WorkloadError("activity window differs from the fixed workload duration")
    return {"begin_ns": start["time_ns"], "end_ns": end["time_ns"],
            "begin_cycle": start["cycle"], "end_cycle": end["cycle"],
            "cycles": cycles, "duration_ns": duration}


def validate_functional_completion(text: str, profile: dict) -> dict:
    prefix = profile["functional_suite_prefix"]
    ends = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
    expected = profile["functional_suite_check_count"]
    if len(ends) != 1:
        raise WorkloadError("activity measurement requires the complete functional suite")
    try:
        end = json.loads(ends[0])
    except json.JSONDecodeError as error:
        raise WorkloadError("invalid functional suite completion") from error
    if (end != {"schema_version": 1, "check_count": expected, "passed_count": expected}
            or any(type(value) is not int for value in end.values())):
        raise WorkloadError("functional suite is incomplete or failed")
    values = {}
    for key, target in profile["functional_expected_metrics"].items():
        metric_prefix = "IC_ATLAS_METRIC=" + key + "="
        emitted = [line[len(metric_prefix):] for line in text.splitlines() if line.startswith(metric_prefix)]
        if len(emitted) != 1 or emitted[0] != str(target):
            raise WorkloadError(f"functional metric differs from fixed workload: {key}")
        values[key] = target
    if "WATCHDOG:" in text:
        raise WorkloadError("functional watchdog invalidates activity measurement")
    return {"passed": True, "suite": end, "metrics": values}


def _replace_once(source: str, old: str, new: str, label: str) -> str:
    if source.count(old) != 1:
        raise WorkloadError(f"workload anchor must occur exactly once: {label}")
    return source.replace(old, new, 1)


def instrument_testbench(source: bytes, profile: dict) -> bytes:
    """Return an instrumented copy; never write or modify the source testbench."""
    if not isinstance(source, bytes):
        raise WorkloadError("source testbench must be bytes")
    required = {
        "schema_version": 1,
        "id": "aoocs_four_channel_dma_v1",
        "instrumenter": "aoocs_four_channel_dma_v1",
        "design_top": "ocs_audio",
        "tb_top": "reference_tb",
        "dut_scope": "reference_tb.dut",
        "clock_signal": "CLK_I",
        "reset_signal": "reset_n",
        "reset_inactive": 1,
        "source_period_ns": 10.0,
        "expected_period_ns": 9.0,
        "time_unit_ns": 1.0,
        "time_precision_ps": 1,
        "warmup_cycles": 100,
        "expected_window_cycles": 1400,
        "expected_window_duration_ns": 12600.0,
        "waveform_file": "activity.vcd",
        "marker_prefix": "IC_ATLAS_POWER_WINDOW=",
    }
    if any(profile.get(key) != value or isinstance(profile.get(key), bool)
           for key, value in required.items()):
        raise WorkloadError("profile does not match the versioned AOOCS workload")
    if hashlib.sha256(source).hexdigest() != profile.get("source_tb_sha256"):
        raise WorkloadError("source testbench SHA-256 does not match workload profile")
    try:
        text = source.decode("utf-8")
    except UnicodeDecodeError as error:
        raise WorkloadError("testbench is not UTF-8") from error
    if "IC_ATLAS_POWER_WINDOW=" in text or "$dumpvars" in text or "$dumpfile" in text:
        raise WorkloadError("source already contains waveform instrumentation")
    text = _replace_once(text, "    always #5 CLK_I = ~CLK_I;",
                         "    always #4.5 CLK_I = ~CLK_I;", "clock")
    start = """        dma_con = 11'b010_0000_1111;
        ls_div  = 30;
        pc_div  = 6;
        repeat (700) step;"""
    replacement = """        dma_con = 11'b010_0000_1111;
        ls_div  = 30;
        pc_div  = 6;
        repeat (100) step;
        if (reset_n !== 1'b1) $fatal(1, "power window starts in reset");
        $display("IC_ATLAS_POWER_WINDOW={\\"event\\":\\"begin\\",\\"time_ns\\":%.3f,\\"cycle\\":%0d}", $realtime, cyc);
        $dumpfile("activity.vcd");
        $dumpvars(0, dut);
        repeat (600) step;"""
    text = _replace_once(text, start, replacement, "four-channel window start")
    end = """        ack_lat = 2;
        repeat (400) step;
        ack_lat = 0;

        // IC_ATLAS_FUNCTIONAL_INSTRUMENTATION_BEGIN
        grading_phase("F05_multiple_channels", "four_channels");"""
    replacement = """        ack_lat = 2;
        repeat (400) step;
        if (reset_n !== 1'b1) $fatal(1, "power window ends in reset");
        $display("IC_ATLAS_POWER_WINDOW={\\"event\\":\\"end\\",\\"time_ns\\":%.3f,\\"cycle\\":%0d}", $realtime, cyc);
        $dumpflush;
        $dumpoff;
        ack_lat = 0;

        // IC_ATLAS_FUNCTIONAL_INSTRUMENTATION_BEGIN
        grading_phase("F05_multiple_channels", "four_channels");"""
    text = _replace_once(text, end, replacement, "four-channel window end")
    return text.encode("utf-8")
