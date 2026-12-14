"""Validate the fixed AES command mix and derive its latency diagnostics."""

import math


COMMAND_COUNTS = {"init": 108, "next": 116}
COUNTERS = ("total_op_cycles", "op_count", "init_total_cycles", "init_op_count",
            "next_total_cycles", "next_op_count")
DERIVED = ("avg_op_cycles", "perf_ns", "init_avg_cycles", "init_latency_ns",
           "next_avg_cycles", "next_latency_ns")
METRICS = COUNTERS + DERIVED


def command_metrics(metrics, *, require_period=False):
    """Use the unchanged command-weighted mean; never infer missing counters."""
    if metrics.get("performance_metrics_valid") is False:
        raise ValueError("AES performance metrics were rejected")
    values = {}
    for name in COUNTERS:
        value = metrics.get(name)
        if (type(value) not in (int, float) or not math.isfinite(value)
                or value <= 0 or value >= 2**53 or int(value) != value):
            raise ValueError("invalid AES command counter: " + name)
        values[name] = int(value)
    for command, expected in COMMAND_COUNTS.items():
        if values[command + "_op_count"] != expected:
            raise ValueError("AES command distribution differs: " + command)
    if values["op_count"] != values["init_op_count"] + values["next_op_count"]:
        raise ValueError("AES command counts do not sum to op_count")
    if values["total_op_cycles"] != values["init_total_cycles"] + values["next_total_cycles"]:
        raise ValueError("AES command cycles do not sum to total_op_cycles")
    values["avg_op_cycles"] = values["total_op_cycles"] / values["op_count"]
    for command in COMMAND_COUNTS:
        values[command + "_avg_cycles"] = values[command + "_total_cycles"] / values[command + "_op_count"]
    period = metrics.get("effcp_ns")
    if period is not None or require_period:
        if type(period) not in (int, float) or not math.isfinite(period) or period <= 0:
            raise ValueError("invalid AES effective clock period")
        values["perf_ns"] = period * values["avg_op_cycles"]
        for command in COMMAND_COUNTS:
            values[command + "_latency_ns"] = period * values[command + "_avg_cycles"]
    elif any(name in metrics for name in ("perf_ns", "init_latency_ns", "next_latency_ns")):
        raise ValueError("AES time metrics require the measured clock period")
    for name in DERIVED:
        if name not in values:
            continue
        expected = values[name]
        if not math.isfinite(expected) or expected <= 0:
            raise ValueError("invalid derived AES performance: " + name)
        if name in metrics:
            actual = metrics[name]
            if (type(actual) not in (int, float) or not math.isfinite(actual)
                    or not math.isclose(actual, expected, rel_tol=1e-6, abs_tol=1e-9)):
                raise ValueError("AES derived metric differs from counters: " + name)
    return values
