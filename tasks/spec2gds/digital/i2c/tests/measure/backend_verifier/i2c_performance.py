"""Fixed-payload bus throughput at the achieved clock, with a fixed bus ceiling."""

import hashlib
import json
import math
from pathlib import Path
import re


SOURCE_SHA256 = "cf88ced50ea51208b35c61ced356fa5aa4cf7ea5b05bcfba5ce4aaf4a85b1995"
POLICY = "i2c-fixed-payload-throughput-v1"
EVENT_PREFIX = "IC_ATLAS_PERFORMANCE_EVENT="
DONE_PREFIX = "IC_ATLAS_PERFORMANCE_DONE="
METRICS = ("payload_throughput_bytes_per_ns", "payload_bytes", "payload_window_ns",
           "payload_window_cycles", "short_transaction_latency_ns",
           "performance_period_ns", "performance_prescale")


def timing(effcp_ns):
    if type(effcp_ns) not in (int, float) or not math.isfinite(effcp_ns) or effcp_ns <= 0:
        raise ValueError("invalid achieved performance period")
    half_period_ps = max(1, math.ceil(effcp_ns * 500))
    period_ps = 2 * half_period_ps
    prescale = max(1, math.ceil(20000 / period_ps))
    if not 1 <= prescale <= 65535:
        raise ValueError("performance prescale outside the register range")
    return {"policy": POLICY, "source_tb_sha256": SOURCE_SHA256,
            "period_ps": period_ps, "prescale": prescale,
            "payload_bytes": 4, "bus_min_half_period_ps": 40000}


MAIN = r'''
    localparam integer PERF_PERIOD_PS = @PERIOD_PS@;
    localparam integer PERF_PRESCALE = @PRESCALE@;
    reg perf_armed = 0;
    reg perf_active = 0;
    integer perf_rise = -1, perf_fall = -1;
    integer perf_hi_min = 2147483647, perf_lo_min = 2147483647;
    integer perf_gap_max = 0;
    integer perf_clock_min = 2147483647, perf_clock_max = 0;
    integer perf_clock_delta;
    realtime perf_last_clock = 0;

    always @(posedge clk) begin
        if (perf_last_clock != 0) begin
            perf_clock_delta = $rtoi(($realtime - perf_last_clock) * 1000 + 0.5);
            if (perf_clock_delta < perf_clock_min) perf_clock_min = perf_clock_delta;
            if (perf_clock_delta > perf_clock_max) perf_clock_max = perf_clock_delta;
        end
        perf_last_clock = $realtime;
        if (perf_armed) begin
            if (scl && op_scl_d && !sda && op_sda_d) begin
                if (perf_active) $fatal(1, "unexpected repeated START in fixed payload");
                perf_active = 1;
                perf_rise = -1;
                perf_fall = -1;
                $display("IC_ATLAS_PERFORMANCE_EVENT={\"event\":\"start\",\"cycle\":%0d,\"time_ps\":%.0f}", cycle, $realtime * 1000);
            end else if (scl && op_scl_d && sda && !op_sda_d) begin
                if (!perf_active) $fatal(1, "STOP without START");
                perf_active = 0;
                $display("IC_ATLAS_PERFORMANCE_EVENT={\"event\":\"stop\",\"cycle\":%0d,\"time_ps\":%.0f}", cycle, $realtime * 1000);
            end
            if (perf_active && !scl && op_scl_d) begin
                if (perf_rise >= 0 && cycle - perf_rise < perf_hi_min)
                    perf_hi_min = cycle - perf_rise;
                perf_fall = cycle;
            end
            if (perf_active && scl && !op_scl_d) begin
                if (perf_fall >= 0 && cycle - perf_fall < perf_lo_min)
                    perf_lo_min = cycle - perf_fall;
                if (perf_rise >= 0 && cycle - perf_rise > perf_gap_max)
                    perf_gap_max = cycle - perf_rise;
                perf_rise = cycle;
            end
        end
    end

    initial begin : main
        sl_tx[0] = 8'h81;
        apply_reset;
        axil_write(REG_PRESCALE, 4'h3, PERF_PRESCALE);
        axil_read(REG_PRESCALE, rd);
        if (rd !== PERF_PRESCALE) $fatal(1, "prescale readback failed");
        axil_write(REG_DATA, 4'h3, 32'h0000005A);
        axil_write(REG_COMMAND, 4'hF, 32'h00001450);
        wait_busy;
        wait_idle;
        if (sl_rx_n != 1 || sl_rx[0] !== 8'h5A || sl_stop_cnt != 1)
            $fatal(1, "warmup failed");
        @(negedge clk);
        sl_rx_n = 0;
        sl_clear_counts;
        perf_armed = 1;

        axil_write(REG_DATA, 4'h3, 32'h000000A5);
        axil_write(REG_DATA, 4'h3, 32'h0000003C);
        axil_write(REG_DATA, 4'h3, 32'h000002C3);
        axil_write(REG_COMMAND, 4'hF, 32'h00001850);
        wait_busy;
        wait_idle;
        if (sl_rx_n != 3 || sl_rx[0] !== 8'hA5 || sl_rx[1] !== 8'h3C ||
            sl_rx[2] !== 8'hC3 || sl_start_cnt != 1 || sl_stop_cnt != 1)
            $fatal(1, "fixed write payload failed");
        axil_read(REG_STATUS, rd);
        if (rd !== 32'h00004900) $fatal(1, "write completion status failed");

        axil_write(REG_COMMAND, 4'hF, 32'h00001250);
        wait_busy;
        wait_idle;
        axil_read(REG_STATUS, rd);
        if (rd !== 32'h00000900) $fatal(1, "read completion status failed");
        axil_read(REG_DATA, rd);
        if (rd !== 32'h00000381) $fatal(1, "fixed read payload failed");
        axil_read(REG_STATUS, rd);
        if (rd !== 32'h00004900) $fatal(1, "read queue not drained");
        if (sl_rx_n != 3 || sl_tx_n != 1 || sl_start_cnt != 2 || sl_stop_cnt != 2 ||
            sl_nak_cnt != 1 || sl_ack_cnt != 0 || host_bad || mirror_bad || perf_active)
            $fatal(1, "fixed payload protocol completion failed");
        if (perf_clock_min != PERF_PERIOD_PS || perf_clock_max != PERF_PERIOD_PS ||
            perf_hi_min < 2*PERF_PRESCALE || perf_lo_min < 2*PERF_PRESCALE ||
            perf_gap_max > 4*PERF_PRESCALE+32)
            $fatal(1, "fixed clock or bus timing failed");
        $display("IC_ATLAS_PERFORMANCE_DONE={\"schema_version\":1,\"payload_bytes\":%0d,\"write_bytes\":%0d,\"read_bytes\":%0d,\"start_count\":%0d,\"stop_count\":%0d,\"period_ps\":%0d,\"prescale\":%0d,\"clock_min_ps\":%0d,\"clock_max_ps\":%0d,\"min_high_cycles\":%0d,\"min_low_cycles\":%0d,\"max_rise_gap_cycles\":%0d}", sl_rx_n + sl_tx_n, sl_rx_n, sl_tx_n, sl_start_cnt, sl_stop_cnt, PERF_PERIOD_PS, PERF_PRESCALE, perf_clock_min, perf_clock_max, perf_hi_min, perf_lo_min, perf_gap_max);
        $finish;
    end
'''


def instrument(source, effcp_ns):
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("performance testbench source identity differs")
    clock = timing(effcp_ns)
    text = source.decode("utf-8")
    start, end = "    initial begin : main\n", "    initial begin : watchdog\n"
    if text.count(start) != 1 or text.count(end) != 1:
        raise ValueError("performance source anchors differ")
    begin_index, end_index = text.index(start), text.index(end)
    if begin_index >= end_index or text.count("    localparam integer CLK = 10;") != 1:
        raise ValueError("performance source clock or block order differs")
    body = MAIN.replace("@PERIOD_PS@", str(clock["period_ps"])).replace("@PRESCALE@", str(clock["prescale"]))
    text = text[:begin_index] + body + "\n" + text[end_index:]
    text = text.replace("    localparam integer CLK = 10;",
                        "    localparam realtime CLK = %.3f;" % (clock["period_ps"] / 1000), 1)
    return text.encode("utf-8")


def _object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("duplicate performance JSON member")
        result[name] = value
    return result


def parse(text, returncode, timed_out, effcp_ns):
    if type(returncode) is not int or type(timed_out) is not bool:
        raise ValueError("performance execution status missing")
    if returncode != 0 or timed_out:
        raise ValueError("performance simulation did not complete successfully")
    clock = timing(effcp_ns)
    events, terminals = [], []
    ended = False
    for line in text.splitlines():
        for prefix, records in ((EVENT_PREFIX, events), (DONE_PREFIX, terminals)):
            if line.startswith(prefix):
                if ended:
                    raise ValueError("performance event after terminal record")
                row = json.loads(line[len(prefix):], object_pairs_hook=_object)
                if type(row) is not dict:
                    raise ValueError("performance record is not an object")
                records.append(row)
                ended = prefix == DONE_PREFIX
        if re.search(r"\b(?:FAIL(?:ED|URE)?|FATAL|ERROR|WATCHDOG)\b", line, re.I):
            raise ValueError("performance simulation reported a failure")
    if len(events) != 4 or [row.get("event") for row in events] != ["start", "stop", "start", "stop"]:
        raise ValueError("fixed workload requires two complete ordered transactions")
    for row in events:
        if (set(row) != {"event", "cycle", "time_ps"} or
                any(type(row[key]) is not int or row[key] < 0 for key in ("cycle", "time_ps"))):
            raise ValueError("invalid observed performance event")
    for before, after in zip(events, events[1:]):
        if (after["cycle"] <= before["cycle"] or
                after["time_ps"] - before["time_ps"] != (after["cycle"] - before["cycle"]) * clock["period_ps"]):
            raise ValueError("observed performance timestamps disagree with the replay clock")
    expected = {"schema_version": 1, "payload_bytes": 4, "write_bytes": 3,
                "read_bytes": 1, "start_count": 2, "stop_count": 2,
                "period_ps": clock["period_ps"], "prescale": clock["prescale"],
                "clock_min_ps": clock["period_ps"], "clock_max_ps": clock["period_ps"]}
    bus_keys = {"min_high_cycles", "min_low_cycles", "max_rise_gap_cycles"}
    if len(terminals) != 1:
        raise ValueError("performance terminal record missing or duplicated")
    done = terminals[0]
    if (set(done) != set(expected) | bus_keys or any(type(value) is not int for value in done.values())
            or any(done[key] != value for key, value in expected.items())):
        raise ValueError("fixed payload or clock terminal accounting differs")
    if (any(done[key] < 2 * clock["prescale"] or done[key] * clock["period_ps"] < 40000
            for key in ("min_high_cycles", "min_low_cycles"))
            or not 4 * clock["prescale"] <= done["max_rise_gap_cycles"] <= 4 * clock["prescale"] + 32):
        raise ValueError("observed performance bus bounds failed")
    window_cycles = events[-1]["cycle"] - events[0]["cycle"]
    window_ns = (events[-1]["time_ps"] - events[0]["time_ps"]) / 1000
    latency_ns = sum(events[index + 1]["time_ps"] - events[index]["time_ps"] for index in (0, 2)) / 2000
    metrics = {"payload_throughput_bytes_per_ns": 4 / window_ns, "payload_bytes": 4,
               "payload_window_ns": window_ns, "payload_window_cycles": window_cycles,
               "short_transaction_latency_ns": latency_ns,
               "performance_period_ns": clock["period_ps"] / 1000,
               "performance_prescale": clock["prescale"]}
    if any(not math.isfinite(value) or value <= 0 for value in metrics.values()):
        raise ValueError("nonpositive or nonfinite performance measurement")
    return {"passed": True, "complete": True, "contract": clock, "events": events,
            "terminal": done, "metrics": metrics}


def replay(reader, snapshots, fixed_inputs, effcp_ns, corner):
    contract = timing(effcp_ns)
    if reader.report.get("performance_contract") != contract:
        raise ValueError("performance contract differs from achieved timing")
    if snapshots.get("inputs/reference_tb.v") != fixed_inputs["testbench"]:
        raise ValueError("performance source differs from fixed functional input")
    source = reader.hashed("inputs/reference_tb.v", SOURCE_SHA256)
    if reader.read("inputs/performance_tb.v") != instrument(source, effcp_ns):
        raise ValueError("performance testbench differs from deterministic instrumentation")
    reader.hashed("inputs/cells.v", fixed_inputs["glsim_lib"])
    design_path = "corner_" + corner + "/6_final.v"
    reader.read(design_path)
    compiled, compile_run, _ = reader.execution("performance_compile")
    stage, execution, text = reader.execution("performance")
    tools = reader.report["tools"]
    if any(tools[name]["sha256"] != fixed_inputs["tool." + name] for name in ("iverilog", "vvp")):
        raise ValueError("performance tool identity differs")
    command = compile_run["argv"]
    if (len(command) != 9 or command[:5] != [tools["iverilog"]["path"], "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-o"]
            or [reader.relative(value) for value in command[5:]] !=
                ["performance.vvp", design_path, "inputs/performance_tb.v", "inputs/cells.v"]
            or compile_run["returncode"] != 0 or compiled.get("passed") is not True
            or execution["argv"] != [tools["vvp"]["path"], command[5]]):
        raise ValueError("performance compile or execution command differs")
    parsed = parse(text, execution["returncode"], execution["timed_out"], effcp_ns)
    if any(stage.get(key) != value for key, value in parsed.items()):
        raise ValueError("performance raw replay differs from cached stage")
    return parsed
