"""Grade an open-topology GDS against physical and electrical specifications.

Physical and functional qualification must both pass. Any explicit failure
earns zero; a qualified design earns the axis-ratio product.
"""
import os
import math
from pathlib import Path
import shutil
import tempfile

from continuous_score import AXIS_EXPONENTS, combine, normalized_axis
from physical_checks.gate import export_physical_audit, gds_geometry, run_physical_checks
import perf_lib

APP = "/app"
TOPCELL = "layout"
PDK = os.environ.get("PDKPATH", "/root/.volare/sky130A")
RCFILE = f"{PDK}/libs.tech/magic/sky130A.magicrc"
_REFGDS = "/tests/reference_layout.gds"

# Explicit verdicts for the current grade, including exception attribution.
PHYSICAL_STAGE = {"passed": None}
FUNCTIONAL_STAGE = {"passed": None}


def _declared_axes():
    axes = []
    for line in Path(__file__).with_name("perf_spec.txt").read_text().splitlines():
        fields = line.split("#", 1)[0].split()
        if fields and fields[0] == "metric":
            if len(fields) < 2:
                raise perf_lib.InvalidPerfError("Malformed declared metric axis")
            axes.append(fields[1])
    if not axes or len(axes) != len(set(axes)) or "area" in axes:
        raise perf_lib.InvalidPerfError("The fixed electrical axis set is empty or ambiguous")
    return set(axes)


def _area_score(gds):
    """Bounding-box area is the uncapped positive oracle/candidate area ratio."""
    try:
        candidate = gds_geometry(gds)
        oracle = gds_geometry(_REFGDS, top_name=None)
        score = normalized_axis(candidate, oracle, "lower", relative=0, absolute=0)
        return score, [f"axis area: bbox {candidate:.9g} um^2 vs oracle {oracle:.9g} um^2, score={score:.9g}"]
    except Exception as error:
        raise perf_lib.InvalidPerfError(f"Area measurement failed: {error}") from error


def grade(app_dir=APP, work_dir=None):
    """Consume only app_dir/layout.gds; optionally retain a fresh work directory."""
    report = []
    PHYSICAL_STAGE["passed"] = None
    FUNCTIONAL_STAGE["passed"] = None
    gds = Path(app_dir) / "layout.gds"
    if not gds.is_file() or gds.stat().st_size == 0:
        return False, 0.0, [f"no GDS at {gds} (export cell '{TOPCELL}' as /app/layout.gds)"]
    work = Path(tempfile.mkdtemp(prefix="gds-physical-")) if work_dir is None else Path(work_dir)
    if work_dir is not None:
        work.mkdir(parents=True, exist_ok=False)
    try:
        shutil.copyfile(gds, work / "layout.gds")
        legal, physical_report = run_physical_checks(work, RCFILE)
        report += physical_report
        if legal is False:
            return False, 0.0, report
        if legal is not True:
            raise perf_lib.InvalidPerfError("Physical qualification did not produce an explicit verdict")
        PHYSICAL_STAGE["passed"] = True
        # A broken private oracle remains a verifier error even when this
        # candidate later has a decidable functional failure.
        frozen_gds = work / "layout.gds"
        area, area_report = _area_score(str(frozen_gds))
        report += area_report
        available, qualified, dimensions, performance_report = perf_lib.score(str(frozen_gds))
        report += performance_report
        if available is not True:
            raise perf_lib.InvalidPerfError("Electrical qualification was unavailable")
        if qualified is False:
            FUNCTIONAL_STAGE["passed"] = False
            reward = 0.0
            report.append("FUNCTION FAIL: combined physical and functional qualification failed; reward = 0")
            return True, reward, report
        if qualified is not True:
            raise perf_lib.InvalidPerfError("Electrical qualification did not produce a functional verdict")
        FUNCTIONAL_STAGE["passed"] = True
        if not isinstance(dimensions, dict) or set(dimensions) != _declared_axes():
            raise perf_lib.InvalidPerfError("A functionally qualified design lacks its complete declared performance axes")
        if any(type(value) not in (int, float) or not math.isfinite(value) or value < 0
               for value in dimensions.values()):
            raise perf_lib.InvalidPerfError("Electrical axis ratios must be finite and nonnegative")
        scores = dict(dimensions, area=area)
        reward = combine(True, True, scores)
        report.append("axis scores: " + ", ".join(f"{key}={value:.9g}" for key, value in sorted(scores.items())))
        report.append("axis exponents: " + ", ".join(
            f"{key}={value:g}" for key, value in sorted(AXIS_EXPONENTS.items())))
        report.append(f"reward = product(axis ratio ** exponent) = {reward:.17g}")
        return True, reward, report
    finally:
        export_physical_audit(work, report)
        if work_dir is None:
            shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    passed, score, report = grade()
    print("\n".join(report))
    qualified = passed is True and FUNCTIONAL_STAGE["passed"] is True
    print("RESULT:", f"PASS (reward={score:.6f})" if qualified else "FAIL (reward=0)")
    raise SystemExit(0 if qualified else 1)
