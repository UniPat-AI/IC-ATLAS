"""Publish Harbor's numeric value without hiding unavailable grading evidence."""

from __future__ import annotations

import argparse
import math
from pathlib import Path

from history_runtime import read_json, write_json
from history_scoring import SCORING_POLICY_VERSION


def finalize(output_dir, *, runner_rc, grading_errors=()):
    output_dir = Path(output_dir)
    result_path = output_dir / "rubric_result.json"
    errors = list(grading_errors)
    invalid_result = False
    try:
        result = read_json(result_path)
        if not isinstance(result, dict):
            raise ValueError("rubric result must be an object")
    except (OSError, ValueError) as exc:
        invalid_result = True
        errors.append(f"rubric_result_unavailable:{type(exc).__name__}")
        try:
            result = read_json(output_dir / "history_coverage.json")
            if not isinstance(result, dict):
                result = {}
        except (OSError, ValueError):
            result = {}
    if result.get("scoring_policy_version") != SCORING_POLICY_VERSION:
        errors.append("rubric_result_policy_mismatch")
    if runner_rc not in (0, 1):
        errors.append(f"runner_exit:{runner_rc}")
    if result.get("grading_status") == "complete":
        for name in ("total_score", "total_score_raw", "final_quality_score"):
            value = result.get(name)
            if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
                errors.append("invalid_" + name)
        if result.get("score_available") is not True:
            errors.append("complete_score_unavailable")
        if type(result.get("task_passed")) is not bool:
            errors.append("invalid_task_passed")
        if type(result.get("final_qualified")) is not bool:
            errors.append("invalid_final_qualified")
        if result.get("task_passed") is True and result.get("final_qualified") is not True:
            errors.append("failed_final_marked_passed")
    else:
        errors.append("grading_incomplete")
    previous = result.get("grading_errors", [])
    if not isinstance(previous, list) or any(not isinstance(item, str) for item in previous):
        errors.append("invalid_grading_errors")
        previous = []
    errors = list(dict.fromkeys(previous + errors))
    if errors:
        result.update(
            schema_version="ic_atlas-rubric-result/1.0",
            scoring_policy_version=SCORING_POLICY_VERSION,
            grading_status="grading_error", score_available=False,
            grading_errors=errors, total_score_raw=None, total_score=0.0, otq_score=None,
            final_quality_score=None, task_passed=False,
        )
        result.setdefault("final_qualified", False)
    if invalid_result and result_path.is_file() and not result_path.is_symlink():
        original = output_dir / "rubric_result.invalid.json"
        if not original.exists():
            result_path.replace(original)
    reward = result["final_quality_score"] if not errors and result["final_qualified"] else 0.0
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
