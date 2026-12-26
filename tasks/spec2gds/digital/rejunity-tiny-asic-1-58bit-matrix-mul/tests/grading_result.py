"""Publish Harbor's numeric value without hiding unavailable grading evidence."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from history_runtime import read_json, write_json
from history_scoring import SCORING_POLICY_VERSION, history_boundary_error


def valid_score(value):
    return type(value) in (int, float) and math.isfinite(value) and value >= 0


# Only the verifier-owned aggregate duplicates all per-point diagnostics.
# Keep individual reports and other JSON inputs at the original 16 MiB limit.
AGGREGATE_LIMIT = 128 << 20


def finalize(output_dir, *, runner_rc, grading_errors=()):
    output_dir = Path(output_dir)
    result_path = output_dir / "rubric_result.json"
    errors = []
    invalid_result = False
    try:
        result = read_json(result_path, limit_bytes=AGGREGATE_LIMIT)
        if not isinstance(result, dict):
            raise ValueError("rubric result must be an object")
    except (OSError, ValueError) as exc:
        invalid_result = True
        errors.append(f"rubric_result_unavailable:{type(exc).__name__}")
        try:
            result = read_json(output_dir / "history_coverage.json", limit_bytes=AGGREGATE_LIMIT)
            if not isinstance(result, dict):
                result = {}
        except (OSError, ValueError):
            result = {}
    if result.get("scoring_policy_version") != SCORING_POLICY_VERSION:
        errors.append("rubric_result_policy_mismatch")
    if runner_rc not in (0, 1):
        errors.append(f"runner_exit:{runner_rc}")
    previous = result.get("grading_errors", [])
    if not isinstance(previous, list) or any(not isinstance(item, str) for item in previous):
        errors.append("invalid_grading_errors")
        previous = []
    complete = result.get("grading_status") == "complete"
    final_ok = result.get("final_quality_available", complete)
    otq_ok = result.get("otq_available", complete)
    if (type(final_ok) is not bool or type(otq_ok) is not bool
            or result.get("score_available") is not (final_ok and otq_ok)
            or complete != (final_ok and otq_ok)
            or (complete and previous)
            or (not complete and (result.get("grading_status") != "grading_error" or not previous))):
        errors.append("invalid_score_availability")
    if type(result.get("task_passed")) is not bool or type(result.get("final_qualified")) is not bool:
        errors.append("invalid_qualification")
    if result.get("task_passed") and (not complete or not result.get("final_qualified")):
        errors.append("invalid_task_passed")
    if final_ok:
        checks = result.get("final_checks")
        value = result.get("final_quality_score")
        if (not isinstance(checks, dict) or checks.get("verified") is not True
                or checks.get("qualified") is not result.get("final_qualified")
                or not valid_score(value)
                or value != (checks.get("g") if result.get("final_qualified") else 0.0)
                or (result.get("final_qualified") and value <= 0)):
            errors.append("invalid_final_quality_score")
    if otq_ok:
        if (any(not valid_score(result.get(k)) for k in ("total_score", "total_score_raw", "otq_score"))
                or result["otq_score"] != result["total_score"]):
            errors.append("invalid_otq_score")
    if errors or any(not history_boundary_error(error) for error in grading_errors):
        final_ok = otq_ok = False
    elif grading_errors:
        otq_ok = False
    if not final_ok:
        result.update(final_quality_score=None, final_qualified=False)
    if not otq_ok:
        result.update(total_score_raw=None, total_score=0.0, otq_score=None)
    if not (final_ok and otq_ok):
        result.update(schema_version="ic_atlas-rubric-result/1.0",
                      scoring_policy_version=SCORING_POLICY_VERSION,
                      grading_status="grading_error", task_passed=False)
    result.update(final_quality_available=final_ok, otq_available=otq_ok,
                  score_available=final_ok and otq_ok,
                  grading_errors=list(dict.fromkeys(previous + list(grading_errors) + errors)))
    if invalid_result and result_path.is_file() and not result_path.is_symlink():
        original = output_dir / "rubric_result.invalid.json"
        if not original.exists():
            result_path.replace(original)
    reward = result["final_quality_score"] if final_ok else 0.0
    result.update(reward_metric="final_quality_score", reward_score=reward)
    write_json(result_path, result)
    (output_dir / "reward.txt").write_text(f"{reward:.4f}\n")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--runner-rc", type=int, required=True)
    parser.add_argument("--grading-error", action="append", default=[])
    args = parser.parse_args()
    result = finalize(args.output_dir, runner_rc=args.runner_rc,
                      grading_errors=args.grading_error)
    print("IC_ATLAS_GRADING_STATUS=" + result["grading_status"])


if __name__ == "__main__":
    main()
