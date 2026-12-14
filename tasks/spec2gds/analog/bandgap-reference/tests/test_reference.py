"""Persist an explicit grade result; only a verifier failure ends without a reward."""
import hashlib
import json
import math
from pathlib import Path
import sys
import traceback

sys.path.insert(0, "/tests")
OUTPUT = Path("/logs/verifier")


def _atomic(path, text):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(text)
    temporary.replace(path)


def test_layout_physical():
    try:
        from perf_lib import InvalidPEXError, InvalidPerfError
        import verify_lib
        from candidate_fault import grade_with_attribution
        passed, score, report, attribution = grade_with_attribution(legal_fault_score=0.0)
        if type(passed) is not bool or type(score) not in (int, float) or not math.isfinite(score):
            raise ValueError("The grader returned an invalid verdict or score")
        functional = verify_lib.FUNCTIONAL_STAGE["passed"]
        if passed and type(functional) is not bool:
            raise ValueError("The grader did not return an explicit functional verdict")
        if score < 0 or (score != 0 and (not passed or functional is not True)):
            raise ValueError("The grade does not obey the physical/functional score contract")
        text = "\n".join(report)
        print(text)
        OUTPUT.mkdir(parents=True, exist_ok=True)
        score_text = repr(float(score))
        _atomic(OUTPUT / "report.txt", text + f"\n\nreward = {score_text}\n")
        _atomic(OUTPUT / "score.txt", score_text)
        result = {"schema": "ams.spec-gds.grade-result.v3", "completed": True,
                  "scoring_policy": "direct-ratio-product-qualification-v3",
                  "physical_passed": passed, "score": score, "score_text": score_text,
                  "functional_passed": None if not passed else functional,
                  "qualification_passed": passed and functional is True,
                  "outcome": "physical_reject" if not passed else "function_fail" if functional is False else "scored",
                  "entry_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest()}
        if attribution:
            result["fault_attribution"] = attribution
        # Written last: report, score and verdict all completed.
        _atomic(OUTPUT / "grade_result.json", json.dumps(result, indent=2) + "\n")
    except Exception as error:
        OUTPUT.mkdir(parents=True, exist_ok=True)
        kind = ("invalid_pex" if isinstance(error, locals().get("InvalidPEXError", ())) else
                "invalid_simulation" if isinstance(error, locals().get("InvalidPerfError", ())) else
                "unexpected_exception")
        payload = {"schema": "ams.spec-gds.grading-error.v1", "type": kind,
                   "exception_class": type(error).__name__, "message": str(error),
                   "traceback": traceback.format_exc()}
        for name in ("score.txt", "reward.txt", "grade_result.json"):
            (OUTPUT / name).unlink(missing_ok=True)
        _atomic(OUTPUT / "grading_error.json", json.dumps(payload, indent=2) + "\n")
        _atomic(OUTPUT / "report.txt", "GRADING ERROR: " + str(error) + "\n")
        raise
    assert passed, "layout failed physical legality; see report above"
