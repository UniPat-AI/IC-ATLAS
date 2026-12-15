"""Pure aggregation of trusted, complete checkpoint evidence.

Callers authenticate the root ledger, frozen inputs and backend reports before
calling this module. It never invokes tools or accepts recorded agent quality.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import PurePosixPath
import re


# Task-specific grading values are part of this scoring-policy fingerprint.
TASK_SCORING_CONFIG = {'budget_n': 50,
 'work_budget_enabled': False,
 'work_slot_cpu_s': 0,
 'trajectory_axis': 'agent_cpu_end_v1',
 'scoring_policy': 'history-qualification-cpu-end-v4',
 'quality_policy': 'useful-work-energy-v2',
 'objective': {'name': 'workload_average_instruction_time_die_area_benchmark_energy_v2',
               'class': 'fixed_workload_energy_composite',
               'unit': '1/(um^2*ns*nJ)',
               'formula': '1 / (die_area_um2 * perf_ns * benchmark_energy_nj)',
               'performance_basis': 'operation_latency',
               'performance_label': 'Workload-average instruction time',
               'performance_semantics': 'workload_average_instruction_time',
               'work_unit': 'acknowledged_instruction_fetch_equivalent_to_retired_instruction',
               'performance_aggregation': 'total_measured_cycles / total_completed_work_units',
               'sum_abs_exponents': 3.0,
               'exponents': {'perf_ns': -1.0, 'die_area_um2': -1.0, 'benchmark_energy_nj': -1.0}},
 'anchors': {'oracle': {'source': 'audited selected routed ODB; qualification recorded in private '
                                  'admission records',
                        'perf_ns': 42.71973179091562,
                        'die_area_um2': 24711.84,
                        'area_um2': 12157.9104,
                        'core_area_um2': 19526.2272,
                        'power_mw': 2.093520248309,
                        'benchmark_energy_nj': 9.094251958654295},
             'baseline': {'source': 'audited selected routed ODB; qualification recorded in '
                                    'private admission records',
                          'perf_ns': 42.71973179091562,
                          'die_area_um2': 24711.84,
                          'area_um2': 12157.9104,
                          'core_area_um2': 19526.2272,
                          'power_mw': 2.093520248309,
                          'benchmark_energy_nj': 9.094251958654295}}}


SCORING_POLICY_VERSION = "history-qualification-cpu-end-v4"
QUALITY_POLICY_VERSION = "useful-work-energy-v2"
LEGACY_SCORING_POLICY_VERSION = "history-check-product-cpu-end-v3"
CPU_END_AXIS = "agent_cpu_end_v1"
CHECK_POLICY_VERSION = "history-check-groups-static-ir-v2"
STATES = frozenset(("PASS", "FAIL", "NOT_RUN", "ERROR"))
SHA256 = re.compile(r"^[0-9a-f]{64}$")
ALIASES = {"area_um2": "chip_area_um2", "chip_area_um2": "area_um2"}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def digest_json(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True).encode("utf-8")).hexdigest()


def evaluation_identity(odb_sha256, check_policy_sha256, fixed_inputs):
    """Identity excludes location/time and includes every evaluation input."""
    if not all(isinstance(v, str) and SHA256.fullmatch(v)
               for v in (odb_sha256, check_policy_sha256)):
        raise ValueError("invalid evaluation input digest")
    if not isinstance(fixed_inputs, dict) or not fixed_inputs:
        raise ValueError("fixed evaluation inputs are required")
    if any(not isinstance(k, str) or not k or
           (v is not None and (not isinstance(v, str) or not SHA256.fullmatch(v)))
           for k, v in fixed_inputs.items()):
        raise ValueError("fixed input roles must carry SHA-256 or explicit null")
    inputs = {"schema_version": 1, "input_odb_sha256": odb_sha256,
              "check_policy_sha256": check_policy_sha256,
              "fixed_inputs": fixed_inputs}
    return digest_json(inputs)


def admit_stamped_history(stamps, otq_cfg, *, check_policy_sha256, fixed_inputs,
                          stamp_archive_root="/logs/agent/checkpoint_inputs",
                          physical_archive_root=None, total_cpu_ns=None,
                          cpu_start_ns=0):
    """Apply published submission and CPU budgets before result inspection.

    This function is pure: physical_archive_root only transports archive paths.
    Callers must verify those bytes against input_odb_sha256 before measuring.
    Duplicate submissions consume a submission seat, then share one denominator.
    """
    limit = otq_cfg.get("budget_n")
    enabled = otq_cfg.get("work_budget_enabled", True)
    slot = otq_cfg.get("work_slot_cpu_s", 0)
    if type(limit) is not int or limit <= 0 or type(enabled) is not bool:
        raise ValueError("invalid submission budget")
    if not finite(slot) or slot < 0:
        raise ValueError("invalid CPU slot")
    if not isinstance(stamps, list):
        raise ValueError("trusted stamps must be a complete list")
    if total_cpu_ns is not None and (type(total_cpu_ns) is not int or total_cpu_ns < 0):
        raise ValueError("invalid final CPU clock")
    slot_ns = round(slot * 1e9)
    cpu_end_axis = otq_cfg.get("trajectory_axis") == CPU_END_AXIS
    if cpu_end_axis and (enabled or slot_ns):
        raise ValueError("CPU-end scoring cannot have a CPU admission budget")
    if type(cpu_start_ns) is not int or cpu_start_ns < 0:
        raise ValueError("invalid initial CPU clock")
    root = str(PurePosixPath(stamp_archive_root))
    physical = str(PurePosixPath(physical_archive_root or root))
    path_re = re.compile(re.escape(root) + r"/iter_([0-9]{3,})/out/6_final[.]odb\Z")
    valid, errors, excluded, typed = [], [], [], []
    sequences = set()
    for index, stamp in enumerate(stamps):
        if (not isinstance(stamp, dict) or type(stamp.get("seq")) is not int
                or stamp["seq"] <= 0 or type(stamp.get("cpu_ns")) is not int
                or stamp["cpu_ns"] < 0 or not isinstance(stamp.get("sha256"), str)
                or not SHA256.fullmatch(stamp["sha256"])):
            errors.append(f"invalid_root_stamp:{index}")
            continue
        if stamp["seq"] in sequences:
            errors.append(f"duplicate_root_stamp_sequence:{stamp['seq']}")
        sequences.add(stamp["seq"])
        typed.append(stamp)
        stamp_path = stamp.get("path")
        match = path_re.fullmatch(stamp_path) if isinstance(stamp_path, str) else None
        if match is None or f"iter_{int(match[1]):03d}" != "iter_" + match[1]:
            excluded.append({"stamp": stamp, "reason": "not_a_checkpoint_path"})
            continue
        valid.append((stamp, int(match[1])))
    valid.sort(key=lambda pair: pair[0]["seq"])
    typed.sort(key=lambda stamp: stamp["seq"])
    if any(after["cpu_ns"] < before["cpu_ns"]
           for before, after in zip(typed, typed[1:])):
        errors.append("root_cpu_clock_not_monotonic")
    if ((enabled or cpu_end_axis) and total_cpu_ns is not None
            and any(stamp["cpu_ns"] > cpu_start_ns + total_cpu_ns for stamp in typed)):
        errors.append("work_clock_inconsistent")
    if cpu_end_axis and any(stamp["cpu_ns"] < cpu_start_ns for stamp in typed):
        errors.append("checkpoint_before_agent_start")
    admitted, unique, by_id = [], [], {}
    for ordinal, (stamp, iteration) in enumerate(valid):
        bucket = stamp["cpu_ns"] // slot_ns if enabled and slot_ns else 0
        row = {"iter": iteration, "stamp_seq": stamp["seq"],
               "work_cpu_ns": stamp["cpu_ns"] - cpu_start_ns, "bucket": bucket,
               "input_odb_sha256": stamp["sha256"], "stamp": stamp,
               "archive_path": f"{physical}/iter_{iteration:03d}/out/6_final.odb"}
        if ordinal >= limit:
            excluded.append(dict(row, reason="submission_budget_exhausted"))
            continue
        if enabled and bucket >= limit:
            excluded.append(dict(row, reason="cpu_work_budget_exhausted"))
            continue
        identity = evaluation_identity(stamp["sha256"], check_policy_sha256, fixed_inputs)
        row["evaluation_id"] = identity
        admitted.append(row)
        if identity in by_id:
            by_id[identity]["archive_candidates"].append(row)
            row["duplicate_of"] = by_id[identity]["iter"]
            continue
        point = dict(row, archive_candidates=[dict(row)], checks=None)
        by_id[identity] = point
        unique.append(point)
    return {"history": unique, "admitted": admitted, "excluded": excluded,
            "admitted_history_count": len(admitted),
            "duplicate_count": len(admitted) - len(unique),
            "admission_errors": errors, "trusted_stamp_count": len(stamps)}


def metric(metrics, key):
    if (key in ("perf_ns", "avg_op_cycles")
            and metrics.get("performance_metrics_valid") is False):
        return None
    for name in (key, ALIASES.get(key)):
        value = metrics.get(name)
        if finite(value):
            return float(value)
    if key == "avg_op_cycles":
        total, count = metrics.get("total_op_cycles"), metrics.get("op_count")
        if finite(total) and finite(count) and total > 0 and count > 0:
            return total / count
    if key == "perf_ns":
        period = metric(metrics, "effcp_ns")
        cycles = metric(metrics, "avg_op_cycles")
        if period is not None and period > 0 and cycles is not None and cycles > 0:
            value = period * cycles
            return value if math.isfinite(value) else None
    return None


def performance_report(metrics, objective_cfg):
    """Describe the existing scored metric without changing its normalization."""
    metrics = metrics if isinstance(metrics, dict) else {}
    metadata = {key: objective_cfg[key] for key in (
        "performance_basis", "performance_label", "performance_semantics",
        "work_unit", "performance_aggregation") if key in objective_cfg}
    report = dict(metadata, metric="perf_ns", unit="ns", value_ns=metric(metrics, "perf_ns"))
    value = report["value_ns"]
    if value is None or value <= 0:
        return report
    semantics = objective_cfg.get("performance_semantics")
    if semantics == "workload_average_instruction_time":
        throughput = 1e9 / value
        report.update(average_instruction_time_ns=value,
                      workload_instructions_per_second=throughput if finite(throughput) else None)
    elif semantics == "montgomery_product_latency":
        report["average_montgomery_product_latency_ns"] = value
        period = metric(metrics, "effcp_ns")
        widths = []
        if period is not None and period > 0:
            for bits in range(32, 513, 32):
                total = metrics.get(f"montgomery_b{bits}_total_op_cycles")
                count = metrics.get(f"montgomery_b{bits}_op_count")
                if finite(total) and finite(count) and total > 0 and count > 0:
                    latency = period * total / count
                    widths.append(dict(operand_bits=bits, total_product_cycles=total,
                                       product_count=count, latency_ns=latency if finite(latency) else None))
        report["latency_by_operand_width"] = widths
    return report


def objective(otq_cfg):
    obj = otq_cfg["objective"]
    exponents = obj["exponents"]
    if not isinstance(exponents, dict) or not exponents:
        raise ValueError("objective exponents must be nonempty")
    for key, value in exponents.items():
        if not isinstance(key, str) or not finite(value) or value == 0:
            raise ValueError("invalid objective exponent")
        if key not in {"perf_ns", "effcp_ns", "avg_op_cycles", "area_um2",
                       "chip_area_um2", "die_area_um2", "core_area_um2", "benchmark_energy_nj",
                       "power_mw", "cell_count", "wns_ns"}:
            raise ValueError("unknown objective metric")
        if (value > 0) != (key == "wns_ns"):
            raise ValueError("objective exponent has the wrong direction")
    declared = obj.get("sum_abs_exponents")
    if not finite(declared) or abs(declared - sum(map(abs, exponents.values()))) > 1e-9:
        raise ValueError("objective exponent sum mismatch")
    if "quality_policy" in otq_cfg:
        if otq_cfg["quality_policy"] != QUALITY_POLICY_VERSION:
            raise ValueError("unsupported design quality policy")
        timing = {
            "operation_latency": {"perf_ns": -1.0},
            "protocol_period": {"effcp_ns": -1.0},
            "operation_cycles_times_period": {"avg_op_cycles": -1.0, "effcp_ns": -1.0},
        }.get(obj.get("performance_basis"))
        if timing is None or exponents != dict(timing, die_area_um2=-1.0, benchmark_energy_nj=-1.0):
            raise ValueError("quality policy requires die area, useful performance and workload energy")
    anchors = otq_cfg["anchors"]
    reference = anchors.get("optimum") or anchors.get("oracle")
    if not isinstance(reference, dict):
        raise ValueError("sealed reference missing")
    if any(metric(reference, key) is None or metric(reference, key) <= 0
           for key in exponents):
        raise ValueError("sealed scored reference must be finite and positive")
    return exponents, reference


def point_quality(metrics, exponents, reference):
    if not isinstance(metrics, dict):
        return None
    value = 0.0
    for key, exponent in exponents.items():
        measured, ref = metric(metrics, key), metric(reference, key)
        if measured is None or measured <= 0 or ref is None or ref <= 0:
            return None
        value += exponent * math.log(measured / ref)
    try:
        result = math.exp(value)
    except OverflowError:
        return None
    return result if math.isfinite(result) and result > 0 else None


def _registry(policy):
    if not isinstance(policy, dict):
        raise ValueError("check policy must be an object")
    version = policy.get("check_policy_version", policy.get("version"))
    if version != CHECK_POLICY_VERSION:
        raise ValueError("unsupported check policy version")
    groups = {}
    for family in ("functional", "physical"):
        entries = policy.get(family)
        if not isinstance(entries, list) or not entries:
            raise ValueError("each check family requires a fixed nonempty registry")
        ids = [entry.get("id") if isinstance(entry, dict) else None for entry in entries]
        if (any(not isinstance(key, str) or not key for key in ids)
                or len(set(ids)) != len(ids)):
            raise ValueError("duplicate or malformed policy group ID")
        groups[family] = ids
    return groups


def _empty_groups(registry, reason):
    return {family: [{"id": key, "state": "NOT_RUN", "reason": reason}
                     for key in ids] for family, ids in registry.items()}


def history_boundary_error(error):
    """Only these shell failures are confined to the history clock or archive."""
    return error in {
        "sealed_agent_clock_unavailable", "trusted_root_ledger_not_regular",
        "trusted_root_ledger_copy_failed", "trusted_root_empty_ledger_write_failed",
        "freeze:archive_mktemp_failed", "freeze:dropped:checkpoint_inputs:move_failed",
        "freeze:dropped:checkpoint_inputs:mkdir_failed", "freeze:dropped:checkpoints.jsonl:copy_failed",
        "freeze:chown_failed:checkpoint_inputs", "freeze:chmod_failed:checkpoint_inputs",
        "freeze:chown_failed:checkpoints.jsonl", "freeze:chmod_failed:checkpoints.jsonl",
    } or re.fullmatch(r"freeze:dropped:iter_[0-9]+:copy_failed", error) is not None


def _point(point, registry, policy_sha, exponents, reference):
    """Validate a caller-authenticated report without inventing missing passes."""
    if not isinstance(point, dict):
        raise ValueError("point must be an object")
    result = {key: point.get(key) for key in ("iter", "evaluation_id", "bucket")}
    errors = []
    report = point.get("checks")
    reason = point.get("archive_error")
    if report is None:
        result.update(_empty_groups(registry, reason or "report_unavailable"))
        result.update(qualified=False, g=None, metrics={}, verified=bool(reason))
        if not reason:
            errors.append("report_unavailable")
        return result, errors
    if not isinstance(report, dict):
        result.update(_empty_groups(registry, "invalid_checkpoint_report"))
        result.update(qualified=False, g=None, metrics={}, verified=False)
        return result, ["report_not_an_object"]
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        errors.append("report_schema_mismatch")
    if report.get("check_policy_version") != CHECK_POLICY_VERSION:
        errors.append("report_policy_version_mismatch")
    if report.get("check_policy_sha256") != policy_sha:
        errors.append("report_policy_digest_mismatch")
    if report.get("input_odb_sha256") != point.get("input_odb_sha256"):
        errors.append("report_odb_mismatch")
    if report.get("evaluation_inputs_sha256") != point.get("evaluation_id"):
        errors.append("report_evaluation_identity_mismatch")
    inputs = report.get("evaluation_inputs")
    if (not isinstance(inputs, dict) or digest_json(inputs) != point.get("evaluation_id")
            or inputs.get("input_odb_sha256") != point.get("input_odb_sha256")
            or inputs.get("check_policy_sha256") != policy_sha):
        errors.append("report_input_binding_mismatch")
    status = report.get("grading_status")
    if status not in ("complete", "infrastructure_error", "requires_functional_recheck", "evidence_error"):
        errors.append("report_status_invalid")
    if type(report.get("qualified")) is not bool:
        errors.append("report_qualification_not_boolean")
    if reason:
        errors.append("unverifiable_archive_has_report")
    for family, ids in registry.items():
        entries = report.get(family)
        actual = [entry.get("id") if isinstance(entry, dict) else None
                  for entry in entries] if isinstance(entries, list) else []
        if (len(actual) != len(ids) or any(not isinstance(key, str) for key in actual)
                or set(actual) != set(ids)
                or any(not isinstance(entry, dict) or not isinstance(entry.get("state"), str)
                       or entry["state"] not in STATES
                       for entry in entries)):
            errors.append(family + "_groups_mismatch")
        else:
            by_id = {entry["id"]: entry for entry in entries}
            result[family] = [by_id[key] for key in ids]
    if errors:
        result.update(_empty_groups(registry, "invalid_or_incomplete_evidence"))
        result.update(qualified=False, g=None, metrics={}, verified=False)
        return result, errors
    all_pass = all(entry["state"] == "PASS" for family in registry
                   for entry in result[family])
    if status != "complete":
        errors.append("report_" + status)
    for family in registry:
        if any(entry["state"] == "ERROR" for entry in result[family]):
            errors.append(family + "_infrastructure_error")
    if errors:
        result.update(qualified=False, g=None, metrics={}, verified=False, grading_status=status)
        return result, errors
    if report["qualified"] and not all_pass:
        errors.append("qualified_report_has_failed_required_group")
    metrics = report.get("metrics", {})
    quality = point_quality(metrics, exponents, reference)
    gate = point.get("qualification_gate", True)
    if type(gate) is not bool:
        errors.append("qualification_gate_not_boolean")
        gate = False
    qualified = report["qualified"] and all_pass and quality is not None and gate
    result.update(qualified=qualified, g=quality if qualified else None,
                  metrics=metrics, verified=not errors,
                  grading_status=status)
    return result, errors


def _envelope(points, budget_n):
    values = {}
    for point in points:
        if point["qualified"]:
            bucket = point["bucket"]
            values[bucket] = max(values.get(bucket, 0.0), point["g"])
    best = 0.0
    envelope = []
    for bucket in range(budget_n):
        best = max(best, values.get(bucket, 0.0))
        envelope.append(best)
    return envelope, sum(envelope) / budget_n


def _aggregate_slot_history(otq_cfg, check_policy, history, final, *,
                      check_policy_sha256, total_cpu_ns=None, failure_alpha=1.0,
                      task_passed_threshold=1.01, admission_errors=(),
                      admitted_history_count=None, duplicate_count=0):
    """Score all admitted unique snapshots, or mark incomplete grading.

    history items carry evaluation_id, input_odb_sha256, iter, bucket, checks.
    A known missing/corrupt archive uses checks=None and archive_error; missing
    evaluation evidence alone is an infrastructure error, never a tested FAIL.
    final has the same shape except its bucket is derived from total_cpu_ns.
    Numeric zero on grading_error is an explicitly unavailable Harbor value.
    """
    exponents, reference = objective(otq_cfg)
    registry = _registry(check_policy)
    if not isinstance(check_policy_sha256, str) or not SHA256.fullmatch(check_policy_sha256):
        raise ValueError("invalid check policy digest")
    if not finite(failure_alpha) or not 0 <= failure_alpha <= 1:
        raise ValueError("failure alpha must be finite in [0,1]")
    if not finite(task_passed_threshold) or task_passed_threshold < 0:
        raise ValueError("invalid task passing threshold")
    budget_n = otq_cfg.get("budget_n")
    enabled = otq_cfg.get("work_budget_enabled", True)
    if type(budget_n) is not int or budget_n <= 0 or type(enabled) is not bool:
        raise ValueError("invalid task work budget")
    slot_s = otq_cfg.get("work_slot_cpu_s", 0)
    if not finite(slot_s) or slot_s < 0:
        raise ValueError("invalid CPU work slot")
    slot_ns = round(slot_s * 1e9)
    if total_cpu_ns is not None and (type(total_cpu_ns) is not int or total_cpu_ns < 0):
        raise ValueError("invalid final CPU clock")
    if type(duplicate_count) is not int or duplicate_count < 0:
        raise ValueError("invalid duplicate count")
    errors = list(admission_errors)
    unique, seen = [], set()
    for point in history:
        identity = point.get("evaluation_id") if isinstance(point, dict) else None
        if not isinstance(identity, str) or not SHA256.fullmatch(identity):
            raise ValueError("history requires a complete evaluation identity")
        if identity in seen:
            duplicate_count += 1
            continue
        seen.add(identity)
        bucket = point.get("bucket") if enabled else 0
        if type(bucket) is not int or not 0 <= bucket < budget_n:
            raise ValueError("history point was not admitted into the task budget")
        point = dict(point, bucket=bucket)
        normalized, point_errors = _point(point, registry, check_policy_sha256,
                                          exponents, reference)
        errors.extend(f"history:{point.get('iter')}:{error}" for error in point_errors)
        normalized["errors"] = point_errors
        normalized["performance_report"] = performance_report(normalized["metrics"], otq_cfg["objective"])
        unique.append(normalized)
    if admitted_history_count is None:
        admitted_history_count = len(unique) + duplicate_count
    if (type(admitted_history_count) is not int
            or admitted_history_count != len(unique) + duplicate_count):
        raise ValueError("admitted history inventory is incomplete")
    history_envelope, history_score = _envelope(unique, budget_n)
    final = dict(final or {}, iter="final")
    final_point, final_errors = _point(final, registry, check_policy_sha256,
                                       exponents, reference)
    errors.extend("final:" + error for error in final_errors)
    final_point["performance_report"] = performance_report(final_point["metrics"], otq_cfg["objective"])
    final_excluded = None
    final_bucket = 0 if not enabled else (
        None if total_cpu_ns is None else total_cpu_ns // slot_ns if slot_ns else 0)
    if enabled and total_cpu_ns is None:
        final_excluded = "work_clock_unknown"
        errors.append(final_excluded)
    elif enabled and slot_ns <= 0:
        final_excluded = "work_clock_uncalibrated"
        errors.append(final_excluded)
    elif final_bucket >= budget_n:
        final_excluded = "over_budget"
    elif not final_point["qualified"]:
        final_excluded = "final_not_qualified"
    final_point["bucket"] = final_bucket
    included = final_excluded is None
    all_points = unique + ([final_point] if included else [])
    all_envelope, all_score = _envelope(all_points, budget_n)
    counts = {}
    for family in registry:
        passed = sum(entry["state"] == "PASS" for point in unique
                     for entry in point[family])
        required = len(unique) * len(registry[family])
        counts[family] = (passed, required, passed / required if required else None)
    qf, qp = counts["functional"][2], counts["physical"][2]
    qualified = final_point["qualified"] and not final_errors
    multiplier = 1.0 if qualified else (
        failure_alpha * qf * qp if qf is not None and qp is not None else 0.0)
    raw = all_score if qualified else multiplier * history_score
    complete = not errors
    total = round(raw, 4) if complete else 0.0
    result = {
        "scoring_policy_version": LEGACY_SCORING_POLICY_VERSION,
        "check_policy_version": CHECK_POLICY_VERSION,
        "check_policy_sha256": check_policy_sha256,
        "failure_alpha": float(failure_alpha),
        "final_qualified": qualified,
        "history_qualified_score": history_score,
        "trajectory_score_with_final": all_score,
        "history_envelope": history_envelope,
        "envelope": all_envelope,
        "final_point_included": included,
        "final_excluded_reason": final_excluded,
        "admitted_history_count": admitted_history_count,
        "unique_history_count": len(unique),
        "duplicate_count": duplicate_count,
        "verified_history_count": sum(point["verified"] for point in unique),
        "unresolved_history_count": sum(not point["verified"] for point in unique),
        "checkpoint_checks": unique,
        "final_checks": final_point,
        "failure_multiplier": multiplier,
        "total_score_raw": raw if complete else None,
        "total_score": total,
        "task_passed": complete and qualified and total >= task_passed_threshold,
        "task_passed_threshold": task_passed_threshold,
        "grading_status": "complete" if complete else "grading_error",
        "grading_errors": errors,
        "score_available": complete,
        "work_budget_enabled": enabled,
    }
    for family, (passed, required, ratio) in counts.items():
        result.update({f"history_{family}_passed": passed,
                       f"history_{family}_required": required,
                       f"history_{family}_pass_ratio": ratio})
    return result


def cpu_envelope(points, total_cpu_ns):
    """Exact hold-best integral; a point at the endpoint has zero width."""
    values = {}
    for point in points:
        if point["qualified"]:
            clock = point["work_cpu_ns"]
            values[clock] = max(values.get(clock, 0.0), point["g"])
    cursor, best, area = 0, 0.0, 0.0
    segments = []
    for clock in sorted(set(values) | {total_cpu_ns}):
        if clock > cursor:
            segments.append({"start_cpu_ns": cursor, "end_cpu_ns": clock,
                             "quality": best})
            area += best * ((clock - cursor) / total_cpu_ns)
        best = max(best, values.get(clock, 0.0))
        cursor = clock
    return segments, area


def aggregate_history(otq_cfg, check_policy, history, final, **kwargs):
    axis = otq_cfg.get("trajectory_axis")
    if axis is None:
        return _aggregate_slot_history(otq_cfg, check_policy, history, final, **kwargs)
    if axis != CPU_END_AXIS:
        raise ValueError("unsupported trajectory axis")
    if otq_cfg.get("scoring_policy", SCORING_POLICY_VERSION) != SCORING_POLICY_VERSION:
        raise ValueError("unsupported CPU-end scoring policy")
    if otq_cfg.get("work_budget_enabled") is not False or otq_cfg.get("work_slot_cpu_s") != 0:
        raise ValueError("CPU-end scoring requires disabled CPU admission")
                                                                              
                                                                                 
    result = _aggregate_slot_history(otq_cfg, check_policy, history, final, **kwargs)
    total = kwargs.get("total_cpu_ns")
    errors = result["grading_errors"]
    if type(total) is not int or total <= 0:
        errors.append("agent_cpu_interval_unavailable_or_empty")
    clocks = {}
    previous = -1
    for point in history:
        value = point.get("work_cpu_ns")
        if (type(value) is not int or value < 0 or value < previous
                or (type(total) is int and value > total)):
            errors.append("history_cpu_clock_invalid")
        else:
            previous = value
        clocks.setdefault(point["evaluation_id"], value)
    for point in result["checkpoint_checks"]:
        point["work_cpu_ns"] = clocks[point["evaluation_id"]]
        point["bucket"] = None
    result["final_checks"].update(work_cpu_ns=total, bucket=None)
    otq_available = all(error.startswith("final:") for error in errors)
    final_available = result["final_checks"]["verified"] and not any(
        error.startswith("final:") for error in errors)
    segments, auc = cpu_envelope(result["checkpoint_checks"], total) if otq_available else ([], None)
    complete = not errors
    count = result["unique_history_count"]
    qualified_count = sum(point["qualified"] for point in result["checkpoint_checks"]) if otq_available else None
    ratio = (qualified_count / count if count else 0.0) if otq_available else None
    raw = auc * ratio if otq_available else None
    score = round(raw, 4) if otq_available else 0.0
    qualified = result["final_qualified"]
    quality = result["final_checks"]["g"] if qualified else 0.0
    result.pop("failure_alpha")
    result.pop("failure_multiplier")
    result.update(
        scoring_policy_version=SCORING_POLICY_VERSION,
        quality_policy_version=otq_cfg.get("quality_policy"),
        objective_exponents=dict(otq_cfg["objective"]["exponents"]),
        qualified_history_count=qualified_count, history_qualification_ratio=ratio,
        trajectory_axis=axis, trajectory_horizon_cpu_ns=total,
        history_qualified_score=auc, trajectory_score_with_final=auc,
        history_envelope=[p["quality"] for p in segments],
        envelope=[p["quality"] for p in segments], cpu_envelope=segments,
        final_point_included=qualified and complete,
        final_excluded_reason=None if qualified and complete else
            "final_not_qualified" if complete else "agent_interval_or_evidence_invalid",
        final_point_interval_cpu_ns=0,
        final_quality_available=final_available, otq_available=otq_available,
        final_quality_score=quality if final_available else None,
        total_score_raw=raw, total_score=score, otq_score=score if otq_available else None,
        grading_status="complete" if complete else "grading_error", score_available=complete,
        task_passed=complete and qualified and score >= result["task_passed_threshold"],
    )
    return result
