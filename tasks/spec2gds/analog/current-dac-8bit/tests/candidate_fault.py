"""Score a grading exception after the one and only grade.

A design flaw must end in a low score, and only a failure of the verifier, its
tools or the live oracle may end a grade without a reward. measure_pair takes the
oracle leg first, so a candidate-leg error means that the oracle, measured
concurrently in this job with the same code, completed normally.
"""
import re

# Verifier code or machine failures, whichever leg they appear in.
VERIFIER_FAILURES = (ImportError, NameError, AttributeError, TypeError, SyntaxError, OSError, MemoryError)


def verifier_failure(error):
    """True when the error comes from the oracle leg, the harness or the verifier itself."""
    if isinstance(error, VERIFIER_FAILURES):
        return True
    first = str(error).split("\n", 1)[0]
    if first.startswith("pex:"):
        return False
    return first.startswith("bench:") or re.search(r"oracle|harness|evidence", first, re.I) is not None


def grade_with_attribution(legal_fault_score):
    """Return (physical_passed, score, report, attribution or None).

    legal_fault_score is the score of a physically legal layout whose functional
    measurement cannot complete: the same score as a functional failure.
    Raises the original exception when the verifier failed.
    """
    import verify_lib
    try:
        passed, score, report = verify_lib.grade()
        return passed, score, report, None
    except Exception as error:
        if verifier_failure(error):
            raise
        verify_lib.FUNCTIONAL_STAGE["passed"] = False
        legal = verify_lib.PHYSICAL_STAGE["passed"] is True
        score = legal_fault_score if legal else 0.0
        report = [f"CANDIDATE FAULT: {error}",
                  f"FUNCTION FAIL: the legal layout could not be measured; reward = {score:g}" if legal
                  else "PHYSICAL FAIL: physical qualification could not complete on the submission; reward = 0"]
        return legal, score, report, {"kind": "candidate_fault", "error": str(error), "physical_passed": legal}
