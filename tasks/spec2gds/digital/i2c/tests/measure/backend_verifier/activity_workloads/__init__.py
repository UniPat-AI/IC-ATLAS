"""Hash-bound instrumentation of trusted functional suites for activity power."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re


class WorkloadError(ValueError):
    pass


class WindowBoundsError(WorkloadError):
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
    if value.get("instrumenter") not in ("aoocs_four_channel_dma_v1", "trusted_suite_segment_v1"):
        raise WorkloadError("unsupported activity workload instrumenter")
    if value["instrumenter"] == "trusted_suite_segment_v1":
        _validate_segment_profile(value)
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
    if profile.get("window_policy") == "operation":
        if cycles <= 0 or not math.isclose(duration, cycles * profile["source_period_ns"], rel_tol=0, abs_tol=1e-6):
            raise WorkloadError("activity window does not match the bounded operation workload")
        if not (profile["min_window_cycles"] <= cycles and (
                profile["max_window_cycles"] is None
                or cycles <= profile["max_window_cycles"])):
            raise WindowBoundsError("activity window does not match the bounded operation workload")
        return {"begin_ns": start["time_ns"], "end_ns": end["time_ns"],
                "begin_cycle": start["cycle"], "end_cycle": end["cycle"],
                "cycles": cycles, "source_duration_ns": duration,
                "duration_ns": cycles * profile["expected_period_ns"]}
    if (cycles != profile["expected_window_cycles"]
            or not math.isclose(duration, profile["expected_window_duration_ns"], rel_tol=0, abs_tol=1e-6)
            or not math.isclose(duration, cycles * profile["expected_period_ns"], rel_tol=0, abs_tol=1e-6)):
        raise WorkloadError("activity window differs from the fixed workload duration")
    return {"begin_ns": start["time_ns"], "end_ns": end["time_ns"],
            "begin_cycle": start["cycle"], "end_cycle": end["cycle"],
            "cycles": cycles, "duration_ns": duration}


def validate_functional_completion(text: str, profile: dict) -> dict:
    if profile.get("instrumenter") == "trusted_suite_segment_v1":
        return _validate_segment_completion(text, profile)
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
    if profile.get("instrumenter") == "trusted_suite_segment_v1":
        return _instrument_segment(source, profile)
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


_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_$]*\Z")
_CONDITION = re.compile(r"[A-Za-z0-9_$' \t()=!<>|&+\-]+\Z")


def _validate_segment_profile(profile: dict) -> None:
    for key, expected in {
        "schema_version": 1, "instrumenter": "trusted_suite_segment_v1",
        "window_policy": "operation", "time_normalization": "source_to_grading",
        "time_unit_ns": 1.0, "time_precision_ps": 1,
        "waveform_file": "activity.vcd", "marker_prefix": "IC_ATLAS_POWER_WINDOW=",
        "functional_suite_prefix": "IC_ATLAS_FUNCTIONAL_SUITE_END=",
    }.items():
        if profile.get(key) != expected or isinstance(profile.get(key), bool):
            raise WorkloadError(f"invalid trusted suite segment field: {key}")
    for key in ("design_top", "tb_top", "clock_signal", "reset_signal",
                "tb_clock_signal", "tb_reset_signal"):
        if not isinstance(profile.get(key), str) or not _NAME.fullmatch(profile[key]):
            raise WorkloadError(f"invalid workload signal/module: {key}")
    scope = profile.get("dut_scope", "").split(".")
    if len(scope) != 2 or scope[0] != profile["tb_top"] or not _NAME.fullmatch(scope[1]):
        raise WorkloadError("invalid direct testbench DUT scope")
    if type(profile.get("reset_inactive")) is not int or profile["reset_inactive"] not in (0, 1):
        raise WorkloadError("invalid inactive reset value")
    for key in ("source_period_ns", "expected_period_ns"):
        value = profile.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0.002:
            raise WorkloadError(f"invalid workload period: {key}")
    lower, upper = profile.get("min_window_cycles"), profile.get("max_window_cycles")
    if (type(lower) is not int or lower < 2 or "max_window_cycles" not in profile
            or (upper is not None and (type(upper) is not int or upper < lower))):
        raise WorkloadError("invalid operation window cycle bounds")
    for label in ("begin", "end"):
        anchor = profile.get(label + "_anchor")
        condition = profile.get(label + "_condition", "1'b1")
        if not isinstance(anchor, str) or not anchor.strip():
            raise WorkloadError(f"missing {label} workload anchor")
        if not isinstance(condition, str) or not _CONDITION.fullmatch(condition):
            raise WorkloadError(f"invalid {label} workload condition")
        if type(profile.get(label + "_after", False)) is not bool:
            raise WorkloadError(f"invalid {label} anchor position")
    if type(profile.get("end_nonblocking", False)) is not bool:
        raise WorkloadError("invalid nonblocking window end")
    if type(profile.get("declare_timescale", False)) is not bool:
        raise WorkloadError("invalid explicit time-unit declaration")
    warmup = profile.get("warmup_hook")
    if warmup is not None and (warmup != "siphash_long_mode_v1" or profile["design_top"] != "siphash"):
        raise WorkloadError("unknown workload warmup hook")
    groups = profile.get("functional_required_groups")
    if (not isinstance(groups, list) or not groups or len(groups) != len(set(groups))
            or any(not isinstance(item, str) or not item for item in groups)):
        raise WorkloadError("missing or invalid functional group coverage")
    digest = profile.get("source_tb_sha256")
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise WorkloadError("missing source testbench SHA-256")


def _validate_segment_completion(text: str, profile: dict) -> dict:
    prefix = profile["functional_suite_prefix"]
    records = [line[len(prefix):] for line in text.splitlines() if line.startswith(prefix)]
    if len(records) != 1:
        raise WorkloadError("activity measurement requires exactly one completed functional suite")
    try:
        suite = json.loads(records[0])
    except json.JSONDecodeError as error:
        raise WorkloadError("invalid functional suite completion") from error
    if (not isinstance(suite, dict) or set(suite) != {"schema_version", "check_count", "passed_count"}
            or any(type(value) is not int for value in suite.values())
            or suite["schema_version"] != 1 or suite["check_count"] <= 0
            or suite["check_count"] != suite["passed_count"]):
        raise WorkloadError("functional suite is incomplete or failed")
    required = set(profile["functional_required_groups"])
    seen = set()
    check_prefix = "IC_ATLAS_FUNCTIONAL_CHECK="
    for line in text.splitlines():
        if line.startswith(check_prefix):
            try:
                record = json.loads(line[len(check_prefix):])
            except json.JSONDecodeError as error:
                raise WorkloadError("invalid functional check JSON") from error
            if (not isinstance(record, dict) or record.get("passed") is not True
                    or record.get("group_id") not in required
                    or not isinstance(record.get("check_id"), str) or not record["check_id"]):
                raise WorkloadError("functional check failed or has an unknown group")
            seen.add(record["group_id"])
    if seen != required:
        raise WorkloadError("functional suite did not cover all required groups")
    metrics = {}
    for key in ("pass_count", "total_count", "total_op_cycles", "op_count"):
        metric_prefix = "IC_ATLAS_METRIC=" + key + "="
        values = [line[len(metric_prefix):] for line in text.splitlines() if line.startswith(metric_prefix)]
        if len(values) != 1 or not re.fullmatch(r"[0-9]+", values[0]) or int(values[0]) <= 0:
            raise WorkloadError(f"missing or invalid functional metric: {key}")
        metrics[key] = int(values[0])
    if metrics["pass_count"] != metrics["total_count"] or "WATCHDOG:" in text:
        raise WorkloadError("functional metrics indicate incomplete or failed work")
    return {"passed": True, "suite": suite, "metrics": metrics,
            "required_groups": sorted(required), "completed_groups": sorted(seen)}


def _instrument_segment(source: bytes, profile: dict) -> bytes:
    _validate_segment_profile(profile)
    if hashlib.sha256(source).hexdigest() != profile["source_tb_sha256"]:
        raise WorkloadError("source testbench SHA-256 does not match workload profile")
    try:
        text = source.decode("utf-8")
    except UnicodeDecodeError as error:
        raise WorkloadError("testbench is not UTF-8") from error
    if any(token in text for token in ("IC_ATLAS_POWER_WINDOW=", "$dumpvars", "$dumpfile", "ic_atlas_power_")):
        raise WorkloadError("source already contains waveform instrumentation")
    if profile.get("declare_timescale", False):
        if "`timescale" in text:
            raise WorkloadError("explicit workload time unit would replace a source declaration")
        text = "`timescale 1ns/1ps\n" + text
    clock, reset = profile["tb_clock_signal"], profile["tb_reset_signal"]
    inactive, instance = profile["reset_inactive"], profile["dut_scope"].split(".")[1]
    end_body = ("ic_atlas_power_state = 3;" if profile.get("end_nonblocking", False) else
                f"@(negedge {clock}); #0.001; ic_atlas_power_close;")
                                                                        
                                                                             
    helpers = f'''
  integer ic_atlas_power_cycle = 0;
  integer ic_atlas_power_state = 0;
  always @(posedge {clock}) ic_atlas_power_cycle = ic_atlas_power_cycle + 1;
  task ic_atlas_power_begin;
    begin
      if (ic_atlas_power_state != 0) $fatal(1, "duplicate power window begin");
      ic_atlas_power_state = 1;
    end
  endtask
  always @(negedge {clock}) begin
    #0.001;
    if (ic_atlas_power_state == 1) begin
      if ({reset} !== 1'b{inactive}) $fatal(1, "power window begins in reset");
      ic_atlas_power_state = 2;
      $display("IC_ATLAS_POWER_WINDOW={{\\"event\\":\\"begin\\",\\"time_ns\\":%.3f,\\"cycle\\":%0d}}", $realtime, ic_atlas_power_cycle);
      $dumpfile("activity.vcd");
      $dumpvars(0, {instance});
    end else if (ic_atlas_power_state == 3) begin
      ic_atlas_power_close;
    end
  end
  task ic_atlas_power_close;
    begin
      if ({reset} !== 1'b{inactive}) $fatal(1, "power window ends in reset");
      $display("IC_ATLAS_POWER_WINDOW={{\\"event\\":\\"end\\",\\"time_ns\\":%.3f,\\"cycle\\":%0d}}", $realtime, ic_atlas_power_cycle);
      $dumpflush;
      $dumpoff;
      ic_atlas_power_state = 4;
    end
  endtask
  task ic_atlas_power_end;
    begin
      if (ic_atlas_power_state != 2) $fatal(1, "power window end without begin");
      {end_body}
    end
  endtask
'''
    if profile.get("warmup_hook") == "siphash_long_mode_v1":
        helpers += '''
  task ic_atlas_power_warmup;
    integer saved_total_op_cycles, saved_op_count, saved_start_cycle;
    reg [31:0] long_word2, long_word3;
    begin
      saved_total_op_cycles = total_op_cycles;
      saved_op_count = op_count;
      saved_start_cycle = start_cycle;
      bus_write(8'h0a, 32'h1);
      start_cycle = cycle_count;
      bus_write(8'h08, 32'h1);
      compress_block(64'h0000000000000000);
      bus_write(8'h08, 32'h4);
      wait_result;
      bus_read(8'h22, long_word2);
      bus_read(8'h23, long_word3);
      if ((^long_word2 === 1'bx) || (^long_word3 === 1'bx))
        $fatal(1, "long-mode power warmup did not initialize the upper result");
      bus_write(8'h0a, 32'h0);
      total_op_cycles = saved_total_op_cycles;
      op_count = saved_op_count;
      start_cycle = saved_start_cycle;
    end
  endtask
'''
    for label in ("begin", "end"):
        anchor = profile[label + "_anchor"]
        condition = profile.get(label + "_condition", "1'b1")
        hook = f"\n      if ({condition}) ic_atlas_power_{label};\n"
        if label == "begin" and profile.get("warmup_hook"):
            hook = "\n      ic_atlas_power_warmup;\n" + hook
        replacement = anchor + hook if profile.get(label + "_after", False) else hook + anchor
        text = _replace_once(text, anchor, replacement, label + " operation")
    module = "module " + profile["tb_top"] + ";"
    text = _replace_once(text, module, module, "testbench module")
    text = _replace_once(text, "endmodule", helpers + "\nendmodule", "testbench end")
    return text.encode("utf-8")
