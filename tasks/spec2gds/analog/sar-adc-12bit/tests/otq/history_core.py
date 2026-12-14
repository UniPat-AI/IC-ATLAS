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


SCORING_POLICY_VERSION = "history-check-product-cpu-end-v3"
CPU_END_AXIS = "agent_cpu_end_v1"
CHECK_POLICY_VERSION = "history-check-groups-v1"
STATES = frozenset(("PASS", "FAIL", "NOT_RUN", "ERROR"))
SHA256 = re.compile(r"^[0-9a-f]{64}$")
ALIASES = {"area_um2": "chip_area_um2", "chip_area_um2": "area_um2"}


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def digest_json(value):
    return hashlib.sha256(json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False,
        ensure_ascii=True).encode("utf-8")).hexdigest()


def evaluation_identity(artifact_sha256, check_policy_sha256, fixed_inputs):
    """Identity excludes location/time and includes every evaluation input."""
    if not all(isinstance(v, str) and SHA256.fullmatch(v)
               for v in (artifact_sha256, check_policy_sha256)):
        raise ValueError("invalid evaluation input digest")
    if not isinstance(fixed_inputs, dict) or not fixed_inputs:
        raise ValueError("fixed evaluation inputs are required")
    if any(not isinstance(k, str) or not k or
           (v is not None and (not isinstance(v, str) or not SHA256.fullmatch(v)))
           for k, v in fixed_inputs.items()):
        raise ValueError("fixed input roles must carry SHA-256 or explicit null")
    inputs = {"schema_version": 1, "input_artifact_sha256": artifact_sha256,
              "check_policy_sha256": check_policy_sha256,
              "fixed_inputs": fixed_inputs}
    return digest_json(inputs)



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


def objective(otq_cfg):
    obj = otq_cfg["objective"]
    exponents = obj["exponents"]
    if not isinstance(exponents, dict) or not exponents:
        raise ValueError("objective exponents must be nonempty")
    for key, value in exponents.items():
        if not isinstance(key, str) or not finite(value) or value == 0:
            raise ValueError("invalid objective exponent")
        if key not in {"perf_ns", "effcp_ns", "avg_op_cycles", "area_um2",
                       "chip_area_um2", "die_area_um2", "core_area_um2",
                       "power_mw", "cell_count", "wns_ns", "quality_ratio"}:
            raise ValueError("unknown objective metric")
        if (value > 0) != (key in {"wns_ns", "quality_ratio"}):
            raise ValueError("objective exponent has the wrong direction")
    declared = obj.get("sum_abs_exponents")
    if not finite(declared) or abs(declared - sum(map(abs, exponents.values()))) > 1e-9:
        raise ValueError("objective exponent sum mismatch")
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
        raise ValueError("checkpoint report must be an object")
    if type(report.get("schema_version")) is not int or report["schema_version"] != 1:
        errors.append("report_schema_mismatch")
    if report.get("check_policy_version") != CHECK_POLICY_VERSION:
        errors.append("report_policy_version_mismatch")
    if report.get("check_policy_sha256") != policy_sha:
        errors.append("report_policy_digest_mismatch")
    if report.get("input_artifact_sha256") != point.get("input_artifact_sha256"):
        errors.append("report_artifact_mismatch")
    if report.get("evaluation_inputs_sha256") != point.get("evaluation_id"):
        errors.append("report_evaluation_identity_mismatch")
    inputs = report.get("evaluation_inputs")
    if (not isinstance(inputs, dict) or digest_json(inputs) != point.get("evaluation_id")
            or inputs.get("input_artifact_sha256") != point.get("input_artifact_sha256")
            or inputs.get("check_policy_sha256") != policy_sha):
        errors.append("report_input_binding_mismatch")
    status = report.get("grading_status")
    if status != "complete":
        errors.append("report_" + str(status))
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
                or any(not isinstance(entry, dict) or entry.get("state") not in STATES
                       for entry in entries)):
            errors.append(family + "_groups_mismatch")
        else:
            by_id = {entry["id"]: entry for entry in entries}
            result[family] = [by_id[key] for key in ids]
            if any(entry["state"] == "ERROR" for entry in entries):
                errors.append(family + "_infrastructure_error")
    if errors:
        result.update(_empty_groups(registry, "invalid_or_incomplete_evidence"))
        result.update(qualified=False, g=None, metrics={}, verified=False)
        return result, errors
    all_pass = all(entry["state"] == "PASS" for family in registry
                   for entry in result[family])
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

    history items carry evaluation_id, input_artifact_sha256, iter, bucket, checks.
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
        "scoring_policy_version": SCORING_POLICY_VERSION,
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
    if otq_cfg.get("work_budget_enabled") is not False or otq_cfg.get("work_slot_cpu_s") != 0:
        raise ValueError("CPU-end scoring requires disabled CPU admission")
    # Keep the full existing report/identity/check-group validator and failure
    # factors. Only replace its old slot placement and integral.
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
    segments, auc = ([], 0.0) if errors else cpu_envelope(result["checkpoint_checks"], total)
    complete = not errors
    raw = auc * result["failure_multiplier"]
    score = round(raw, 4) if complete else 0.0
    qualified = result["final_qualified"]
    quality = result["final_checks"]["g"] if qualified else 0.0
    result.update(
        trajectory_axis=axis, trajectory_horizon_cpu_ns=total,
        history_qualified_score=auc, trajectory_score_with_final=auc,
        history_envelope=[p["quality"] for p in segments],
        envelope=[p["quality"] for p in segments], cpu_envelope=segments,
        final_point_included=qualified and complete,
        final_excluded_reason=None if qualified and complete else
            "final_not_qualified" if complete else "agent_interval_or_evidence_invalid",
        final_point_interval_cpu_ns=0,
        final_quality_score=quality if complete else None,
        total_score_raw=raw if complete else None, total_score=score,
        grading_status="complete" if complete else "grading_error", score_available=complete,
        task_passed=complete and qualified and score >= result["task_passed_threshold"],
    )
    return result
