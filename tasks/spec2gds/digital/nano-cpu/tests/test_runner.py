#!/usr/bin/env python3
"""IC-Atlas final design quality and CPU-end OTQ.

The grading entrypoint validates the trusted inventory and admitted unique
snapshots. OTQ integrates the best qualified quality over cumulative CPU work,
normalized by CPU work at termination, then applies historical qualification.
The final is scored independently and adds no historical vote or interval.
Current objectives use die area, task-specific performance, and measured
useful-work energy. Production aggregation is in history_scoring.py.
Slot-based helpers below are compatibility APIs, not the current OTQ policy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, asdict, field
from pathlib import Path

try:
    import yaml
except ImportError:
    print("ERROR: pyyaml required", file=sys.stderr)
    sys.exit(2)

from history_scoring import SCORING_POLICY_VERSION, TASK_SCORING_CONFIG
from history_runtime import prepare_inputs, evaluate_history, read_json as read_check_json
from history_runtime import write_json as write_history_json
from history_runtime import parse_json as parse_check_json


MARKER_RE = re.compile(r"^IC_ATLAS_CHECK=(PASS|FAIL):([\w\-]+):([\w\-]+)(?::(.*))?$")
METRIC_RE = re.compile(r"^IC_ATLAS_METRIC=([\w_]+)=([\-\d.eE+]+|NaN|nan)\s*$")

                                                                            
                                                                               
                                                                                
                                                                             
                                                                            
                                                                            
                                             
 
                                                                              
                                                                          
                                     
METRIC_DIRECTIONS = {
    "perf_ns": -1,
    "effcp_ns": -1,
    "avg_op_cycles": -1,
    "chip_area_um2": -1,                                  
    "die_area_um2": -1,                                          
    "core_area_um2": -1,                                          
    "power_mw": -1,                                                             
    "benchmark_energy_nj": -1,                                              
    "cell_count": -1,
    "area_um2": -1,                                                       
    "wns_ns": +1,
}
                                                                                
                                                                               
                                                                   
REPORTED_METRICS = ("perf_ns", "effcp_ns", "avg_op_cycles", "chip_area_um2",
                    "die_area_um2", "core_area_um2", "power_mw", "cell_count",
                    "benchmark_energy_nj")
                                                                                 
                                          
METRIC_ALIASES = {"area_um2": "chip_area_um2"}
                                                                             
                                                                         
                                                                             
                                                                             
                                                                              
                                                     
METRIC_ALIASES_REVERSE = {v: k for k, v in METRIC_ALIASES.items()}
                                                                          
                                                              
METRIC_FALLBACKS = {"perf_ns": "effcp_ns"}

                                                                                 
                                                                            
                                                                             
                                                                              
                                                                                
                                                                          
                                                                          
                                                                         
                                                                             
                                                                          
         
                                                                            
                                                                     
                                                                        
                                                               
                   
OTQ_SEMANTICS = ("envelope-auc/cpu-work-buckets/root-stamped/pre-first-record=0"
                 "/hold-best/final-takes-its-bucket/score=auc/reference=1")
OTQ_SEMANTICS_NO_WORK_BUDGET = (
    "quality-only/root-stamped/all-points-bucket-0/hold-best/"
    "score=best-quality/reference=1")


                                                                              



def run_cmd(cmd: str, cwd: Path, timeout: int = 600) -> tuple[int, str, str]:
    """Run one rubric verifier_command under bash and return (rc, stdout, stderr).

    The command is prefixed with `set -o pipefail;`. Every otq.measurement
    command ends in `... measure_snapshot.sh {iter} 2>&1 | tee
    $IC_ATLAS_GRADE_TMP/measure_snapshot.log`, so without pipefail rc would
    always be tee's 0 and make_measure_fn's `if rc != 0` branch — the safety
    net for measure_snapshot's non-zero exit — could never fire. Every
    pass_predicate on a piped rubric command is MARKER type (flow:completed /
    flow:drc_clean / signoff:clean), soft_score and final_metrics read metrics
    only and ignore rc, and no artifact hint carries a piped command — so the
    measurement's exit status is the only rc whose meaning pipefail changes.
    """
    try:
        cp = subprocess.run(
            "set -o pipefail; " + cmd, shell=True, capture_output=True, text=True,
            cwd=str(cwd), timeout=timeout, executable="/bin/bash",
        )
        return cp.returncode, cp.stdout, cp.stderr
    except subprocess.TimeoutExpired as e:
        return 124, e.stdout or "", (e.stderr or "") + f"\nERROR: timeout after {timeout}s"


def parse_markers(text: str) -> dict[tuple[str, str], bool]:
    out: dict[tuple[str, str], bool] = {}
    for line in text.splitlines():
        m = MARKER_RE.match(line.strip())
        if m:
            status, phase, name, _reason = m.groups()
            out[(phase, name)] = (status == "PASS")
    return out


def parse_metrics(text: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for line in text.splitlines():
        m = METRIC_RE.match(line.strip())
        if not m:
            continue
        try:
            out[m.group(1)] = float(m.group(2))
        except ValueError:
            pass
    return out


def derive_average_cycles(metrics: dict[str, float]) -> None:
    if "avg_op_cycles" in metrics:
        return
    counters = (metrics.get("total_op_cycles"), metrics.get("op_count"))
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not math.isfinite(value) or value <= 0 for value in counters):
        return
    average = counters[0] / counters[1]
    if math.isfinite(average) and average > 0:
        metrics["avg_op_cycles"] = average


def eval_pass_predicate(pred: str, rc: int, combined: str) -> tuple[bool, str | None]:
    pred = pred.strip()
    markers = parse_markers(combined)

    if pred == "exit_code == 0":
        return (rc == 0, None if rc == 0 else f"exit_code={rc}")
    if pred == "exit_code != 0":
        return (rc != 0, None if rc != 0 else "exit_code_was_zero")
    m_marker = re.match(r"^marker\s+IC_ATLAS_CHECK=PASS:([\w\-]+):([\w\-]+)", pred)
    if m_marker:
        key = (m_marker.group(1), m_marker.group(2))
        if key in markers:
            return (markers[key], None if markers[key] else "marker_failed")
        return (False, f"marker_not_emitted:{key[0]}:{key[1]}")
    return (False, f"unknown_predicate:{pred}")


                                                                                    


def is_num(v) -> bool:
    return type(v) in (int, float) and math.isfinite(v)


def metric_lookup_order(m: str) -> tuple[str, ...]:
    """Names to try when reading metric m out of a metrics dict, in order:
    its emitted alias, its own name, the reverse alias (the anchor-block
    spelling), then its computed fallback."""
    return tuple(dict.fromkeys(
        k for k in (METRIC_ALIASES.get(m, m), m, METRIC_ALIASES_REVERSE.get(m),
                    METRIC_FALLBACKS.get(m))
        if k is not None))


def read_metric(d: dict, m: str):
    """Numeric value of metric m in d, or None if absent/non-numeric/NaN."""
    for k in metric_lookup_order(m):
        v = d.get(k)
        if is_num(v):
            return float(v)
    return None


@dataclass(frozen=True)
class Objective:
    """The task-declared physical utility U(x) = prod_i x_i ** e_i.

    `name`/`unit`/`formula` are DOCUMENTATION carried into the result JSON for
    provenance. `formula` is NEVER parsed and NEVER eval'd: this kernel runs as
    root inside the verifier while /etc/ic_atlas/task.toml is written outside
    it, so evaluating a manifest string here would be a root RCE. Only
    `exponents` — numbers, validated against METRIC_DIRECTIONS — has any effect
    on a score.
    """
    name: str
    unit: str
    formula: str
    exponents: dict[str, float]

    @property
    def keys(self) -> tuple[str, ...]:
        return tuple(self.exponents)

    @property
    def sum_abs_exponents(self) -> float:
        return sum(abs(e) for e in self.exponents.values())

    def as_dict(self) -> dict:
        return {"name": self.name, "unit": self.unit, "formula": self.formula,
                "exponents": dict(self.exponents),
                "sum_abs_exponents": round(self.sum_abs_exponents, 6)}


def objective_from_cfg(otq_cfg: dict) -> Objective:
    """Validate the embedded scoring configuration's objective.

    A scoring configuration still carrying the retired weights table is
    REJECTED rather than ignored: silently dropping it would score the task
    under a default objective it never declared.
    """
    if "weights" in otq_cfg:
        raise ValueError(
            "weights is not a key of the embedded scoring configuration; remove it "
            "and declare objective with exponents instead")
    obj = otq_cfg["objective"]                                            
    raw = obj["exponents"]
    if not isinstance(raw, dict) or not raw:
        raise ValueError("embedded scoring objective.exponents must be a non-empty table")
    exps: dict[str, float] = {}
    for m, e in raw.items():
        if m not in METRIC_DIRECTIONS:
            raise ValueError(
                f"objective exponent on unknown metric {m!r}; known metrics: "
                f"{sorted(METRIC_DIRECTIONS)}")
        if isinstance(e, bool) or not isinstance(e, (int, float)) or not math.isfinite(e):
            raise ValueError(f"objective exponent for {m!r} is not a finite number: {e!r}")
        e = float(e)
        if e == 0.0:
            raise ValueError(
                f"objective exponent for {m!r} is 0 — a metric that does not "
                f"move the score must be left out of the table, not zeroed "
                f"(an unnamed metric is reported, and its absence no longer "
                f"invalidates a point)")
        if (e < 0.0) != (METRIC_DIRECTIONS[m] < 0):
            better = "lower" if METRIC_DIRECTIONS[m] < 0 else "higher"
            raise ValueError(
                f"objective exponent for {m!r} has sign {'+' if e > 0 else '-'} "
                f"but {better} is better for it, so that exponent would reward "
                f"the wrong direction (METRIC_DIRECTIONS is authoritative)")
        exps[m] = e
    declared_sum = obj.get("sum_abs_exponents")
    total = sum(abs(e) for e in exps.values())
    if declared_sum is not None and (isinstance(declared_sum, bool)
            or not isinstance(declared_sum, (int, float))
            or not math.isfinite(declared_sum)
            or abs(float(declared_sum) - total) > 1e-9):
        raise ValueError(
            f"objective.sum_abs_exponents={declared_sum} does not match the "
            f"declared exponents (sum |e| = {total}) — the audit echo is stale")
    return Objective(name=str(obj.get("name", "unnamed")),
                     unit=str(obj.get("unit", "")),
                     formula=str(obj.get("formula", "")),
                     exponents=exps)


def reference_anchor(anchors: dict, scored_keys: tuple[str, ...] = ()) -> dict:
    """Read the configured single reference for compatibility helper calculations.

    The oracle key is canonical; optimum is accepted as an alias. Every
    scored metric must have a finite positive reference value.
    """
    ref = anchors.get("optimum") or anchors.get("oracle")
    if ref is None:
        raise KeyError("anchors.optimum / anchors.oracle (single reference) missing")
    missing = [m for m in scored_keys if read_metric(ref, m) is None]
    invalid = [m for m in scored_keys if m not in missing
               and (not math.isfinite(read_metric(ref, m)) or read_metric(ref, m) <= 0)]
    if invalid:
        raise ValueError(f"scored reference metrics must be finite and positive: {invalid}")
    if missing:
        raise KeyError(
            "the reference anchor carries no measured value for the scored "
            f"metric(s) {missing} — re-measure and re-fold the anchor "
            "(anchor values are measured, never filled in by hand)")
    return ref


def ratios(q: dict, ref: dict, keys) -> dict[str, float]:
    """Raw per-metric ratio r_i = x_i / ref_i over `keys`.

    NOT direction-corrected — direction is carried by the sign of the objective
    exponent (METRIC_DIRECTIONS). Metrics missing on either side are OMITTED
    rather than zero-filled, so a reported column reads "not measured" instead
    of "measured zero"; utility_ratio fails closed on a missing SCORED key.
    """
    out: dict[str, float] = {}
    for m in keys:
        xv, rv = read_metric(q, m), read_metric(ref, m)
        if xv is None or rv is None:
            continue
        out[m] = (xv / rv) if (xv > 0.0 and rv > 0.0) else 0.0
    return out


def utility_ratio(r: dict[str, float], exponents: dict[str, float]) -> float:
    """g = U(q)/U(ref) = prod_i r_i ** e_i — the declared utility, as a ratio.

    Reference -> 1, beats-reference -> > 1, blow-up -> 0. No clamp: 0 is the
    natural floor.

    FAILS CLOSED to 0.0 on any scored ratio that is missing, non-positive or
    non-finite, and on an overflowing product. This is the load-bearing line:
    exponents are NEGATIVE for lower-better metrics, so a zero or garbage
    metric drives r ** e toward +inf instead of toward 0, and a single
    malformed submission with die_area_um2 = 0 would otherwise score unbounded.
    """
    log_g = 0.0
    for m, e in exponents.items():
        ri = r.get(m)
        if not is_num(ri) or float(ri) <= 0.0 or not math.isfinite(float(ri)):
            return 0.0
        log_g += float(e) * math.log(float(ri))
    try:
        g = math.exp(log_g)
    except OverflowError:
        return 0.0
    return g if math.isfinite(g) else 0.0


def report_keys(obj: Objective) -> tuple[str, ...]:
    """Scored keys first, then every other reported metric, deduped."""
    return tuple(dict.fromkeys(obj.keys + REPORTED_METRICS))


@dataclass
class OtqSummary:
    budget_n: int
    checkpoint_count: int                                      
    truncated_count: int                                                
    valid_count: int                                                               
    final_point_included: bool
    slots_used: int                                                              
    first_valid_slot: int | None                                                 
                                                                               
                                                                               
                                                                        
                                                                              
                                               
    final_excluded_reason: str | None = None
    envelope: list[float] = field(default_factory=list)                  
    otq_auc: float = 0.0
    best_g: float = 0.0
    best_iter: object = None                                                 
    measured_iters: list = field(default_factory=list)                                   
    beat_margin: float = 0.0                                                       
    best_point_ratios: dict | None = None                                              
    final_q: dict | None = None
    final_r: dict | None = None
    reference: dict = field(default_factory=dict)                                          
    objective: dict = field(default_factory=dict)                                 
    recorded_scored_present: int = 0                                         
    sample_points: list[dict] = field(default_factory=list)
                                                                           
                                                                          
                                                                       
    ledger: dict = field(default_factory=dict)
                                                                      
                                                                          
                                                                         
                                      
    work: dict = field(default_factory=dict)


                                                                                
                                                                              
                                                                            
                                                                              
                                                                        
                              
MAX_CHECKPOINTS_BYTES = 1 << 20


def read_checkpoint_ledger(source: Path) -> tuple[list[dict], dict]:
    """(records, ledger) for the recorded trajectory — bounded, typed, hashed.

    The path is agent-writable, and Path.exists() is true of far more than a
    regular file, so an unguarded read would let four ordinary file states turn
    a submission-side anomaly into an UNATTRIBUTABLE grader failure:

      * FIFO — open() blocks until a writer appears, and tests/test.sh runs
        `pkill -u ic_atlas` before the verifier phase, so no writer ever will.
        The grade would then end at the [verifier] wall with no
        rubric_result.json at all: a hung grader, shaped exactly like an
        infrastructure fault.
      * directory — read_text() raises IsADirectoryError, uncaught.
      * symlink to something large or endless (/dev/zero) — read into memory
        until the container's memory_mb is gone.
      * one invalid UTF-8 byte — read_text() raises UnicodeDecodeError, uncaught,
        and the whole grade is lost to it.

    Refusing drops the recorded trajectory to empty, which can only LOWER the
    score (the envelope then comes from the final deliverable alone). So the
    guard is self-harming and never self-serving, and it does not need to guess
    whether the agent did this on purpose.

    The ledger is EVIDENCE, not authenticity. sha256 here says WHICH BYTES were
    scored, so two grading runs of one submission can be told apart and an audit
    has something to anchor to. It cannot say those bytes are the ones written at
    checkpoint time: the file and any digest beside it share one writable domain
    — the same limit that applies to the archived .odb sidecar.
    """
    ledger = {"path": str(source), "state": "absent", "bytes": 0,
              "sha256": None, "records": 0, "malformed_lines": 0,
              "reason": None}
    if not source.exists():
                                                                            
                                                               
        return [], ledger
    if source.is_symlink():
        ledger.update(state="refused", reason="symlink")
        return [], ledger
    if not source.is_file():
                                                                              
                                                                         
        ledger.update(state="refused", reason="not_a_regular_file")
        return [], ledger
    ledger["bytes"] = size = source.stat().st_size
    if size > MAX_CHECKPOINTS_BYTES:
        ledger.update(state="refused",
                      reason="over_cap:%d>%d" % (size, MAX_CHECKPOINTS_BYTES))
        return [], ledger

    raw = source.read_bytes()
    ledger["sha256"] = hashlib.sha256(raw).hexdigest()
    records: list[dict] = []
    malformed = 0
    for line in raw.decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            malformed += 1
            continue
        if isinstance(obj, dict):
            records.append(obj)
        else:
                                                                            
                                                                              
                                                            
            malformed += 1
                                                                            
                                                                             
                                                
    ledger.update(state="read", records=len(records), malformed_lines=malformed)
    return records, ledger


                                                                     

SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")

                                                                        
                                                                               
                                                                               
                                                                                 
                                                                              
                                                                               
                                                                             
                                                                    
                                                          
MAX_STAMPS_BYTES = 16 << 20


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def normalize_stamp(obj, line_no: int) -> dict | None:
    """One ledger line -> {"seq", "cpu_ns", "sha256", "_line", ...} or None.

    Ledger line shape: {"seq":int,"cpu_ns":int,"mono_ns":int,"ts":"...Z",
    "path":str,"size":int,"sha256":hex}. Only seq / cpu_ns / sha256 are read
    here. sha256 is lower-cased (hex has no case); cpu_ns must be a non-negative
    int; a missing or non-int seq orders by ledger line instead. Anything else
    -> None, and the caller COUNTS it (malformed_lines) rather than skipping it.
    """
    if not isinstance(obj, dict):
        return None
    sha, cpu = obj.get("sha256"), obj.get("cpu_ns")
    if not (isinstance(sha, str) and SHA256_HEX_RE.match(sha.strip())):
        return None
    if not (_is_int(cpu) and cpu >= 0):
        return None
    seq = obj.get("seq")
    out = {"seq": seq if _is_int(seq) else None, "cpu_ns": int(cpu),
           "sha256": sha.strip().lower(), "_line": int(line_no)}
    for k in ("mono_ns", "ts", "path", "size"):
        if k in obj:
            out[k] = obj[k]
    return out


def _stamp_order(st: dict) -> tuple[int, int]:
    seq = st.get("seq")
    line = int(st.get("_line", 0))
    return (seq if _is_int(seq) else line, line)


def read_work_ledger(path: Path | None) -> tuple[list[dict], dict]:
    """(stamps, info) for the root stamper's ledger — bounded, typed, hashed.

    Same refusals as read_checkpoint_ledger (symlink / non-regular file / over
    the byte cap), absent -> no stamps, and every unusable line is COUNTED in
    info["malformed_lines"]. path=None (no --work-ledger given) is reported as
    state="not_provided" so a stale test.sh that forgot the flag reads as a
    harness gap, not as "the agent stamped nothing".
    """
    info = {"path": None if path is None else str(path), "state": "absent",
            "bytes": 0, "sha256": None, "stamps": 0, "malformed_lines": 0,
            "reason": None}
    if path is None:
        info.update(state="not_provided")
        return [], info
    if not path.exists():
        return [], info
    if path.is_symlink():
        info.update(state="refused", reason="symlink")
        return [], info
    if not path.is_file():
        info.update(state="refused", reason="not_a_regular_file")
        return [], info
    info["bytes"] = size = path.stat().st_size
    if size > MAX_STAMPS_BYTES:
        info.update(state="refused",
                    reason="over_cap:%d>%d" % (size, MAX_STAMPS_BYTES))
        return [], info
    raw = path.read_bytes()
    info["sha256"] = hashlib.sha256(raw).hexdigest()
    stamps: list[dict] = []
    malformed = 0
    for i, line in enumerate(raw.decode("utf-8", "replace").splitlines()):
        line = line.strip()
        if not line:
            continue
        try:
            obj = parse_check_json(line)
        except ValueError:
            malformed += 1
            continue
        st = normalize_stamp(obj, i)
        if st is None:
            malformed += 1
            continue
        stamps.append(st)
    info.update(state="read", stamps=len(stamps), malformed_lines=malformed)
    return stamps, info


def slot_ns_from_cfg(otq_cfg: dict) -> int:
    """Embedded work_slot_cpu_s -> bucket width in ns. 0 / absent = UNCALIBRATED.

    Loud on garbage (negative, non-numeric, non-finite): a manifest that cannot
    say how wide a bucket is cannot be scored on the work axis, and silently
    treating it as 0 would grade it as "uncalibrated" — a labelled state that
    is never delivered on purpose — while hiding the typo that put it there.
    """
    v = otq_cfg.get("work_slot_cpu_s", 0)
    if v is None:
        v = 0
    if isinstance(v, bool) or not isinstance(v, (int, float)) \
            or not math.isfinite(float(v)) or float(v) < 0.0:
        raise ValueError(
            f"embedded scoring work_slot_cpu_s must be a finite number >= 0 "
            f"(0 = uncalibrated), got {v!r}")
    return int(round(float(v) * 1e9))


def bucket_of(work_ns: int, slot_ns: int) -> int:
    """bucket(W) = W // slot_ns; every W maps to bucket 0 when uncalibrated."""
    if slot_ns <= 0:
        return 0
    return int(work_ns) // int(slot_ns)


                                                                        
                                                                            
                                                                               
                                                                                
                                                                               
                                                                            
                                                                              
                                                                         
                                                                          
                                
DEFAULT_ARCHIVE_ROOT = Path("/logs/agent/checkpoint_inputs")
ARCHIVE_REJECT_REASONS = ("stamp_path_mismatch", "archive_missing",
                          "archive_bytes_changed_since_stamp")


def archive_odb_path(archive_root: Path, iter_) -> Path | None:
    """<archive_root>/iter_NNN/out/6_final.odb for a record's iter, or None.

    Same gate as make_measure_fn's {iter} substitution: a bare non-negative
    integer (int, or a decimal digit string). Anything else has no archive
    location, so nothing can be verified for it.
    """
    if isinstance(iter_, bool):
        return None
    if isinstance(iter_, str) and iter_.isdigit():
        iter_ = int(iter_)
    if not isinstance(iter_, int) or iter_ < 0:
        return None
    return Path(archive_root) / ("iter_%03d" % iter_) / "out" / "6_final.odb"


def sha256_file(path: Path) -> str:
    """Streamed sha256 of a file's bytes (an ODB can be hundreds of MB)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_archive(cp: dict, stamp: dict, archive_root: Path) -> str | None:
    """None if the archived ODB for `cp` is the file the stamp vouches for,
    else one of ARCHIVE_REJECT_REASONS.

      stamp_path_mismatch              stamp["path"] != str(expected) exactly
                                       (also: the record's iter has no archive
                                       location, or the ledger line has no path)
      archive_missing                  expected is not an existing regular file
                                       (or cannot be read at all)
      archive_bytes_changed_since_stamp  sha256(bytes on disk now) != stamp sha

    Fail-closed on every branch: a record this cannot vouch for is dropped, and
    dropping can only lower the score (self-harming, never self-serving), so no
    guess about intent is needed. Symlinks are followed on purpose: the grader's
    measurement follows them too, and the digest is over the bytes it will read.
    """
    expected = archive_odb_path(archive_root, cp.get("iter"))
    if expected is None or stamp.get("path") != str(expected):
        return "stamp_path_mismatch"
    try:
        if not expected.is_file():
            return "archive_missing"
        digest = sha256_file(expected)
    except OSError:
        return "archive_missing"
    if digest != str(stamp.get("sha256") or "").strip().lower():
        return "archive_bytes_changed_since_stamp"
    return None


@dataclass
class WorkAxis:
    """The budget axis as handed to evaluate_otq.

    total_ns  container CPU work at grade start (root-read cgroup clock; the
              final deliverable's position). None = UNKNOWN (test.sh could not
              read the clock, --work-total-ns unknown): the final is EXCLUDED
              with final_excluded_reason = work_clock_unknown, never placed in
              bucket 0 (0 would be the fail-open reading).
    slot_ns   bucket width, work_slot_cpu_s * 1e9. <= 0 -> uncalibrated.
    archive_root  root of the archived checkpoint inputs
              (/logs/agent/checkpoint_inputs in production; --archive-root).
              Not None -> every stamped in-budget record is archive-verified
              (verify_archive) before selection. None (unit tests only) skips
              the verification and the summary SAYS so
              (archive_root = archive_verified = archive_rejected = null).
              main() always passes one; there is no flag to disable it.
    stamps    root ledger lines (see normalize_stamp); the ONLY source of a
              checkpoint's position.
    source    "ledger" (root stamper, production) | "records" (BACK-COMPAT:
              synthesised from the agent-writable records, see from_records) |
              "none" (main() ran without --work-ledger: nothing can be stamped).
    """
    total_ns: int | None
    slot_ns: int
    stamps: list = field(default_factory=list)
    source: str = "ledger"
    malformed_lines: int = 0
    ledger: dict | None = None
    archive_root: Path | None = None

    @classmethod
    def from_records(cls, records: list[dict], slot_ns: int) -> "WorkAxis":
        """BACK-COMPAT axis for callers that pass work=None (unit tests).

        Each record that carries BOTH "odb_sha256" and a non-negative int
        "work_cpu_ns" stamps itself (seq = file order); a record lacking either
        key is unstamped and dropped like any other. total_ns is 0, so the final
        lands in bucket 0. The summary says stamps_source="records": these are
        the agent's own claims, not root stamps, and a result carrying that label
        must never be read as a production grade.
        """
        stamps: list[dict] = []
        for i, rec in enumerate(records):
            if not isinstance(rec, dict):
                continue
            st = normalize_stamp({"seq": i, "cpu_ns": rec.get("work_cpu_ns"),
                                  "sha256": rec.get("odb_sha256")}, i)
            if st is not None:
                stamps.append(st)
        return cls(total_ns=0, slot_ns=int(slot_ns), stamps=stamps,
                   source="records")


def evaluate_otq(otq_cfg: dict, source: Path, final_metrics: dict[str, float],
                 final_full_pass: bool, measure_fn=None, select_fn=None,
                 work: WorkAxis | None = None) -> OtqSummary:
    """Numerical compatibility helper for the original envelope proof suite.

    This helper measures every supplied stamped in-budget record by default.
    Tests may supply select_fn or advisory measurements. Its record-SHA join
    and optional archive checks preserve the original numerical API; production
    main() uses evaluate_history for root-inventory admission, complete input
    identity, unique checkpoint groups, missing-archive denominators and q.
    Only fully qualified measured points contribute to this clean envelope.
    """
    budget_n = int(otq_cfg.get("budget_n", 30))
    work_budget_enabled = otq_cfg.get("work_budget_enabled", True)
    if not isinstance(work_budget_enabled, bool):
        raise ValueError(
            "embedded scoring work_budget_enabled must be true or false, got %r"
            % (work_budget_enabled,))
    obj = objective_from_cfg(otq_cfg)
    scored = obj.keys
    reported = report_keys(obj)
    ref = reference_anchor(otq_cfg["anchors"], scored)

    raw_lines, ledger = read_checkpoint_ledger(source)

                                                                                  
    if work is None:
        work = WorkAxis.from_records(raw_lines, slot_ns_from_cfg(otq_cfg))
    slot_ns = int(work.slot_ns)
    total_ns = None if work.total_ns is None else int(work.total_ns)
    if total_ns is not None and total_ns < 0:
        raise ValueError(f"work.total_ns must be >= 0 (cgroup clock), got {total_ns}")
    archive_root = None if work.archive_root is None else Path(work.archive_root)
    calibrated = (not work_budget_enabled) or slot_ns > 0
    stamps: list[dict] = []
    stamps_malformed = int(work.malformed_lines or 0)
    for i, raw_st in enumerate(work.stamps or []):
        st = raw_st if (isinstance(raw_st, dict) and "_line" in raw_st
                        and _is_int(raw_st.get("cpu_ns"))
                        and isinstance(raw_st.get("sha256"), str)
                        and SHA256_HEX_RE.match(raw_st["sha256"])) \
            else normalize_stamp(raw_st, i)
        if st is None:
            stamps_malformed += 1
        else:
            stamps.append(st)
    stamp_by_sha: dict[str, dict] = {}
    for st in sorted(stamps, key=_stamp_order):
        stamp_by_sha.setdefault(st["sha256"], st)                                

                                                                            
                                                                 
    rows: list[dict] = []
    kept: list[dict] = []
    kept_bucket: list[int] = []
    kept_work: list[int] = []
    kept_seq: list = []
    unstamped = 0
    truncated = 0
    archive_verified = 0
    archive_rejected = 0
    archive_reasons: dict[str, int] = {}
    matched_shas: set[str] = set()
    for cp in raw_lines:
        sha = cp.get("odb_sha256")
        st = stamp_by_sha.get(sha.strip().lower()) if isinstance(sha, str) else None
        if st is None:
            unstamped += 1
            rows.append({"cp": cp, "drop": "unstamped", "bucket": None,
                         "work_ns": None, "seq": None})
            continue
        matched_shas.add(st["sha256"])
        w = int(st["cpu_ns"])
        k = bucket_of(w, slot_ns) if work_budget_enabled else 0
        if work_budget_enabled and k >= budget_n:
            truncated += 1
            rows.append({"cp": cp, "drop": "over_budget", "bucket": k,
                         "work_ns": w, "seq": st.get("seq")})
            continue
                                                                      
                                                                              
                                                                            
                            
        if archive_root is not None:
            why = verify_archive(cp, st, archive_root)
            if why is not None:
                archive_rejected += 1
                archive_reasons[why] = archive_reasons.get(why, 0) + 1
                rows.append({"cp": cp, "drop": why, "bucket": k, "work_ns": w,
                             "seq": st.get("seq")})
                continue
            archive_verified += 1
        rows.append({"cp": cp, "drop": None, "bucket": k, "work_ns": w,
                     "seq": st.get("seq"), "kept_idx": len(kept)})
        kept.append(cp)
        kept_bucket.append(k)
        kept_work.append(w)
        kept_seq.append(st.get("seq"))
    checkpoints = kept

    def have_scored(d: dict) -> bool:
        return all(read_metric(d, m) is not None for m in scored)

    def collect_reported(d: dict) -> dict[str, float]:
        """Every reported metric d can supply; missing ones omitted, not NaN."""
        out: dict[str, float] = {}
        for m in reported:
            v = read_metric(d, m)
            if v is not None:
                out[m] = v
        return out

    def missing_reported(d: dict) -> list[str]:
        """Reported-but-unscored metrics this point could not supply.

        Exactly one relaxation applies here: a metric the objective does NOT
        name may be missing without invalidating the point. Every check on a
        SCORED metric is strict. What is dropped is listed here so it shows up
        in the grade log instead of vanishing.
        """
        return [m for m in reported if m not in scored and read_metric(d, m) is None]

                                                                          
    def recorded_g(cp: dict):
        if not (cp.get("func_pass") and have_scored(cp)):
            return None
        return utility_ratio(ratios(cp, ref, scored), obj.exponents)

                                                                              
                                                                        
                                                                              
                            
    def recorded_measure(cp: dict):
        q = collect_reported(cp)
        func_ok = bool(cp.get("func_pass"))
                                                               
                                                                              
                                                                               
                                                                     
        if "backend_ok" in cp:
            backend_ok = bool(cp.get("backend_ok"))
        elif isinstance(cp.get("signoff_clean"), bool):
            backend_ok = cp["signoff_clean"]
        else:
            backend_ok = False
        have_q = have_scored(q)
        gp, gt = cp.get("gl_pass_count"), cp.get("gl_total_count")
        frac = (float(gp) / float(gt)) if (is_num(gp) and is_num(gt)
                                           and float(gt) > 0) else (
            1.0 if func_ok else 0.0)
        return (q if have_q else None), func_ok, backend_ok, {"func_frac": frac}

    meas = measure_fn or recorded_measure

                                                                       
                                                                               
    selected = set(range(len(checkpoints)))
    if select_fn is not None:
        selected = set(select_fn(checkpoints, recorded_g))

                                                                              
                                                                 
    final_q = None
    if have_scored(final_metrics):
        final_q = collect_reported(final_metrics)
                                                                             
                                                                              
                                                                
    k_final = (None if total_ns is None else bucket_of(total_ns, slot_ns)) \
        if work_budget_enabled else 0
                                                                             
                                                                           
                                                                              
                                              
    max_stamped_ns = max((int(r["work_ns"]) for r in rows if r.get("work_ns") is not None),
                         default=None)
    if work_budget_enabled and total_ns is None:
        final_excluded_reason = "work_clock_unknown"
    elif work_budget_enabled and max_stamped_ns is not None and max_stamped_ns > total_ns:
        final_excluded_reason = "work_clock_inconsistent"
    elif final_q is None:
        final_excluded_reason = "final_not_measurable"
    elif work_budget_enabled and k_final >= budget_n:
        final_excluded_reason = "over_budget"
    else:
        final_excluded_reason = None
    final_point_included = final_excluded_reason is None

    def point_g(q: dict[str, float]) -> tuple[float, dict[str, float]]:
        r = ratios(q, ref, reported)
        return utility_ratio(r, obj.exponents), r

                                                                                
                                                                        
    bucket_vals: dict[int, float | None] = {}

    def bucket_put(k: int, v: float | None) -> None:
        if k not in bucket_vals:
            bucket_vals[k] = v
        elif v is not None and (bucket_vals[k] is None or v > bucket_vals[k]):
            bucket_vals[k] = v

    valid_ratios: list[dict[str, float]] = []
    measured_iters: list = []
    sample_points: list[dict] = []
    best_cp_g = -1.0
    best_cp_iter = None
                                                                                
                                         
    best_r_g = -1.0
    best_cp_r: dict[str, float] | None = None
    recorded_scored_present = 0

    for row in rows:
        cp = row["cp"]
        entry = {"iter": cp.get("iter"), "func_pass": bool(cp.get("func_pass")),
                 "note": cp.get("note"), "reason": cp.get("reason"),
                 "recorded": {m: read_metric(cp, m) for m in reported},
                 "bucket": row["bucket"], "work_cpu_ns": row["work_ns"],
                 "stamp_seq": row["seq"], "measured": False}
        if row["drop"] is not None:
                                                                                
                                                               
            entry["dropped"] = row["drop"]
            sample_points.append(entry)
            continue
        j = row["kept_idx"]
        k = row["bucket"]
        if have_scored(cp):
            recorded_scored_present += 1
        if j in selected:
            entry["measured"] = True
            res = meas(cp)
            q, func_ok, backend_ok = res[0], res[1], res[2]
            extras = res[3] if len(res) > 3 and isinstance(res[3], dict) else {}
            valid = bool(func_ok) and bool(backend_ok) and q is not None and \
                have_scored(q)
            measured_iters.append(cp.get("iter"))
            entry.update({"func_ok": bool(func_ok), "backend_ok": bool(backend_ok)})
            if q is not None:
                entry["reported_missing"] = missing_reported(q)
            if valid:
                g, r = point_g(q)
                bucket_put(k, g)
                valid_ratios.append(r)
                entry.update({"q": q, "g": round(g, 4)})
                if g > best_cp_g:
                    best_cp_g = g
                    best_cp_iter = cp.get("iter")
                if g > best_r_g:
                    best_r_g = g
                    best_cp_r = r
            else:
                bucket_put(k, None)
                entry["invalid_measured"] = True
        sample_points.append(entry)

    final_r = None
    if final_q is not None:
        g_final, final_r = point_g(final_q)
        if final_point_included:
            if final_full_pass:
                bucket_put(k_final, g_final)
                valid_ratios.append(final_r)
                if g_final > best_r_g:
                    best_r_g = g_final
                    best_cp_r = final_r
            else:
                bucket_put(k_final, None)
            sample_points.append({"iter": "final", "func_pass": final_full_pass,
                                  "q": final_q, "g": round(g_final, 4),
                                  "reported_missing": missing_reported(final_q),
                                  "bucket": k_final, "work_cpu_ns": total_ns,
                                  "note": "implicit-final", "measured": True})

                                                                              
                                                                                
                                                                               
                                                                         
    envelope: list[float] = []
    best = 0.0
    first_valid_slot = None
    for k in range(budget_n):
        v = bucket_vals.get(k)
        if v is not None:
            if first_valid_slot is None:
                first_valid_slot = k
            if v > best:
                best = v
        envelope.append(best)

                                                                                
                                                              
    occupied = set(kept_bucket)
    if final_point_included:
        occupied.add(k_final)
    slots_used = len(occupied)
    auc = sum(envelope) / budget_n if budget_n > 0 else 0.0

    work_summary = {
        "enabled": work_budget_enabled,
        "mode": "cpu_work" if work_budget_enabled else "quality_only",
        "slot_cpu_s": round(slot_ns / 1e9, 6),
        "total_cpu_ns": total_ns,
        "bucket_spent": k_final,
        "stamps_total": len(stamps),
        "stamps_matched": len(matched_shas),
        "unstamped_records": unstamped,
        "truncated_over_budget": truncated,
        "calibrated": calibrated,
        "stamps_source": work.source,
        "stamps_malformed_lines": stamps_malformed,
        "stamps_ledger": work.ledger,
        "final_bucket": k_final if final_point_included else None,
                                                                              
                                                  
        "archive_root": None if archive_root is None else str(archive_root),
        "archive_verified": archive_verified if archive_root is not None else None,
        "archive_rejected": archive_rejected if archive_root is not None else None,
        "archive_rejected_reasons": archive_reasons,
    }

    return OtqSummary(
        budget_n=budget_n,
        checkpoint_count=len(checkpoints),
        truncated_count=truncated,
        valid_count=len(valid_ratios),
        final_point_included=final_point_included,
        final_excluded_reason=final_excluded_reason,
        slots_used=slots_used,
        first_valid_slot=first_valid_slot,
        envelope=[round(e, 4) for e in envelope],
        otq_auc=auc,
        best_g=best,
        beat_margin=best - 1.0,
        best_point_ratios=({k: round(v, 4) for k, v in best_cp_r.items()}
                           if best_cp_r else None),
        final_q=final_q,
        final_r={k: round(v, 4) for k, v in final_r.items()} if final_r else None,
        best_iter=best_cp_iter,
        measured_iters=measured_iters,
        reference=collect_reported(ref),
        objective=obj.as_dict(),
        recorded_scored_present=recorded_scored_present,
        sample_points=sample_points,
        ledger=ledger,
        work=work_summary,
    )


def make_measure_fn(meas_cfg: dict, cwd: Path, scored: tuple[str, ...] = ()):
    """Grade-time authoritative re-measurement of a checkpoint snapshot.

    Runs the rubric's measurement command (a sealed endorse-on-archived-odb
    script) with {iter} substituted, then parses:
      - every reported metric from IC_ATLAS_METRIC lines; the point is
        measurable iff all SCORED metrics (`scored`, from the task's declared
        objective) came back numeric,
      - func_ok from an IC_ATLAS_CHECK=...:measure:func_pass marker,
      - backend_ok from an IC_ATLAS_CHECK=...:signoff:clean marker
        (ABSENT -> False, fail-closed. measure_snapshot.sh re-emits every
        IC_ATLAS_CHECK line of endorse_odb.sh, which prints signoff:clean as
        PASS or FAIL on each of its exit paths, so a missing marker means the
        chain stopped before the verdict -- never "clean by default").
        A non-zero exit or a missing SCORED metric -> invalid point. The exit
        code REACHES this test because run_cmd sets pipefail, so the `| tee`
        the rubric ends the command with cannot mask measure_snapshot.sh's
        non-zero exit behind tee's 0.
    Returns (q | None, func_ok, backend_ok, extras).
    """
    tmpl = meas_cfg["verifier_command"]
    timeout = int(meas_cfg.get("timeout_sec", 3600))

    def measure(cp: dict):
        it = cp.get("iter")
                                                                       
                                                                              
                                                                               
                                                                              
                                                      
        if isinstance(it, bool) or not isinstance(it, int) or it < 0:
            if not (isinstance(it, str) and it.isdigit()):
                return None, False, False, {"func_frac": 0.0}
            it = int(it)
        rc, stdout, stderr = run_cmd(tmpl.replace("{iter}", str(it)), cwd, timeout=timeout)
        combined = stdout + "\n" + stderr
        met = parse_metrics(combined)
        derive_average_cycles(met)
        markers = parse_markers(combined)
        q: dict[str, float] = {}
        for m in REPORTED_METRICS:
            if m == "perf_ns":
                continue                                                        
            v = read_metric(met, m)
            if v is not None:
                q[m] = v
                                                                                 
                                                                                 
                                                                              
                                                                              
        if is_num(met.get("perf_ns")):
            q["perf_ns"] = float(met["perf_ns"])
        elif is_num(met.get("effcp_ns")):
            cyc = 1.0
            toc, opc = met.get("total_op_cycles"), met.get("op_count")
            if is_num(toc) and is_num(opc) and opc > 0:
                cyc = toc / opc
            q["perf_ns"] = met["effcp_ns"] * cyc
        func_ok = markers.get(("measure", "func_pass"))
        if func_ok is None:
            func_ok = markers.get(("replay", "func_pass"))                         
        func_ok = bool(func_ok)
        backend_ok = markers[("signoff", "clean")] if ("signoff", "clean") in markers else False
                                                                         
                                                                            
                        
        gp, gt = met.get("pass_count"), met.get("total_count")
        frac = (gp / gt) if (is_num(gp) and is_num(gt) and gt > 0) else (
            1.0 if func_ok else 0.0)
        extras = {"func_frac": frac}
        if meas_cfg.get("check_report"):
            report_path = Path(os.path.expandvars(
                meas_cfg["check_report"].replace("{iter}", str(it))))
            try:
                extras["checkpoint_checks"] = read_check_json(report_path)
            except (OSError, ValueError):
                extras["checkpoint_checks"] = None
        if rc != 0:
            return None, False, bool(backend_ok), extras
                                                                            
                                                                               
                                                                               
                                                                                
                                                                       
        have_q = all(read_metric(q, m) is not None for m in scored)
        return (q if have_q else None), func_ok, bool(backend_ok), extras

    return measure


def aggregate_total(s_func: float, auc: float, gate_threshold: float,
                    *, history_score=0.0, q_f=None, q_p=None, alpha=1.0) -> float:
    """Numerical convenience helper; complete production evidence uses aggregate_history."""
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not math.isfinite(value) for value in (s_func, auc, gate_threshold, history_score, alpha)):
        raise ValueError("aggregation requires finite numbers")
    if not 0 <= alpha <= 1 or history_score < 0:
        raise ValueError("invalid failure credit")
    if s_func >= gate_threshold:
        return max(0.0, float(auc))
    if q_f is None or q_p is None:
        return 0.0
    if any(isinstance(value, bool) or not isinstance(value, (int, float))
           or not math.isfinite(value) or not 0 <= value <= 1 for value in (q_f, q_p)):
        raise ValueError("invalid history pass ratio")
    return alpha * q_f * q_p * history_score


                                                                            


@dataclass
class HardGateResult:
    name: str
    passed: bool
    reason: str | None = None


def evaluate_hard_gates(gates: list[dict], cwd: Path) -> tuple[list[HardGateResult], bool, dict[str, float]]:
    results: list[HardGateResult] = []
    all_passed = True
    accumulated: dict[str, float] = {}
    for gate in gates:
        rc, stdout, stderr = run_cmd(gate["verifier_command"], cwd,
                                     timeout=int(gate.get("timeout_sec", 600)))
        combined = stdout + "\n" + stderr
        accumulated.update(parse_metrics(combined))
        passed, reason = eval_pass_predicate(gate["pass_predicate"], rc, combined)
        results.append(HardGateResult(name=gate["name"], passed=passed, reason=reason))
        if not passed:
            all_passed = False
    return results, all_passed, accumulated


def evaluate_soft_func(soft: dict, cwd: Path,
                       carried_metrics: dict[str, float]) -> tuple[float, dict[str, float]]:
    rc, stdout, stderr = run_cmd(soft["verifier_command"], cwd,
                                 timeout=int(soft.get("timeout_sec", 600)))
    metrics = parse_metrics(stdout + "\n" + stderr)
    carried_metrics.update(metrics)
    if rc != 0:
        return 0.0, carried_metrics
    pc = carried_metrics.get("pass_count")
    tc = carried_metrics.get("total_count")
    if pc is None or tc is None or tc <= 0:
        return 0.0, carried_metrics
    return max(0.0, min(1.0, pc / tc)), carried_metrics


                                                                          


@dataclass
class HintResult:
    name: str
    passed: bool
    detail: str | None = None


def evaluate_artifact_hints(hints: list[dict], cwd: Path) -> list[HintResult]:
    results: list[HintResult] = []
    for hint in hints:
        name = hint["name"]
        if "paths" in hint:
            missing = [p for p in hint["paths"] if not Path(p).exists()]
            results.append(HintResult(
                name=name,
                passed=not missing,
                detail=None if not missing else f"missing={missing}",
            ))
        elif "verifier_command" in hint:
            rc, stdout, stderr = run_cmd(hint["verifier_command"], cwd)
            pred = hint.get("pass_predicate", "exit_code == 0")
            passed, reason = eval_pass_predicate(pred, rc, stdout + "\n" + stderr)
            results.append(HintResult(name=name, passed=passed, detail=reason))
        else:
            results.append(HintResult(name=name, passed=False, detail="unrecognized_hint"))
    return results


                                                                


WORK_TOTAL_UNKNOWN = "unknown"


def parse_work_total_ns(text: str) -> int | None:
    """--work-total-ns: a non-negative integer (ns) or the literal `unknown`.

    A harness that cannot read the cgroup clock must pass `unknown`, never 0:
    bucket_of(0) == 0 would put the FINAL in bucket 0 -- the best position on
    the axis -- on an infrastructure fault. `unknown` -> None ->
    WorkAxis.total_ns None -> the final is excluded and the summary says why.
    A negative or non-integer value is rejected here (a cgroup clock never runs
    backwards), never coerced to 0 or to unknown.
    """
    s = str(text).strip()
    if s.lower() == WORK_TOTAL_UNKNOWN:
        return None
    if not re.fullmatch(r"\d+", s):
        raise argparse.ArgumentTypeError(
            f"--work-total-ns must be a non-negative integer (cgroup ns) or the "
            f"literal 'unknown', got {text!r}")
    return int(s)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True, type=Path)
    ap.add_argument("--tests-dir", required=False, type=Path, default=None)
    ap.add_argument("--task-toml", required=True, type=Path)
    ap.add_argument("--rubric",    required=True, type=Path)
    ap.add_argument("--output",    required=True, type=Path)
    ap.add_argument("--checkpoints", required=False, type=Path, default=None,
                    help="override checkpoints.jsonl path (unit tests)")
                                                                              
                                                                          
                                                                            
                                                                      
    ap.add_argument("--work-total-ns", type=parse_work_total_ns, default=None,
                    help="container CPU work (cgroup cpuacct.usage, ns) at grade "
                         "start; positions the final deliverable. A non-negative "
                         "integer, or the literal `unknown` (clock unreadable -> "
                         "the final is EXCLUDED, never bucket 0). Absent == unknown")
    ap.add_argument("--archive-root", type=Path, default=DEFAULT_ARCHIVE_ROOT,
                    help="root of the archived checkpoint inputs; every stamped "
                         "record's iter_NNN/out/6_final.odb is re-hashed and must "
                         "equal its stamp (ALWAYS applied; no flag disables it)")
    ap.add_argument("--work-ledger", type=Path, default=None,
                    help="root stamp ledger (one JSON object per line: seq, "
                         "cpu_ns, sha256, ...). Absent flag -> nothing can be "
                         "stamped and every record is dropped")
    ap.add_argument("--grading-error", action="append", default=[])
    args = ap.parse_args()

    rubric = yaml.safe_load(args.rubric.read_text())
    otq_cfg = TASK_SCORING_CONFIG

    if args.grading_error:
        write_history_json(args.output, {
            "task_id": rubric.get("task_id"),
            "scoring_policy_version": SCORING_POLICY_VERSION,
            "grading_status": "grading_error", "score_available": False,
            "grading_errors": ["readonly_boundary_failure"] + args.grading_error,
            "total_score_raw": None, "total_score": 0.0,
            "final_qualified": False, "task_passed": False,
        })
        sys.exit(2)

    try:
        history_context = prepare_inputs(args.tests_dir or args.rubric.parent)
    except (OSError, ValueError, ImportError, KeyError, TypeError) as exc:
        write_history_json(args.output, {
            "task_id": rubric.get("task_id"),
            "scoring_policy_version": SCORING_POLICY_VERSION,
            "grading_status": "grading_error", "score_available": False,
            "grading_errors": [f"readonly_evaluation_inputs:{type(exc).__name__}:{exc}"],
            "total_score_raw": None, "total_score": 0.0,
            "final_qualified": False, "task_passed": False,
        })
        sys.exit(2)

    cwd = args.workspace
    metrics: dict[str, float] = {}

                                                                                     
                                                                                   
                                          
    gates = rubric["functional"]["hard_gates"]
    gate_results, gates_ok, gate_metrics = evaluate_hard_gates(gates, cwd)
    metrics.update(gate_metrics)

                                                                            
    if gates_ok:
        soft_cfg = rubric["functional"]["soft_score"]
        s_func, metrics = evaluate_soft_func(soft_cfg, cwd, metrics)
    else:
        s_func = 0.0

                                            
    if gates_ok:
        rc, stdout, stderr = run_cmd(rubric["otq"]["final_metrics"]["verifier_command"], cwd)
        metrics.update(parse_metrics(stdout + "\n" + stderr))

    derive_average_cycles(metrics)

                                                                            
                                                                            
                                                                         
    if "perf_ns" not in metrics and is_num(metrics.get("effcp_ns")):
        cycles = 1.0
        toc, opc = metrics.get("total_op_cycles"), metrics.get("op_count")
        if is_num(toc) and is_num(opc) and opc > 0:
            cycles = toc / opc
        metrics["perf_ns"] = metrics["effcp_ns"] * cycles

                                                                          
    meas_cfg = rubric["otq"].get("measurement")
    scored_keys = objective_from_cfg(otq_cfg).keys
    measure_fn = make_measure_fn(meas_cfg, cwd, scored_keys) if meas_cfg else None
    stamps, stamps_info = read_work_ledger(args.work_ledger)
    work = WorkAxis(total_ns=args.work_total_ns, slot_ns=slot_ns_from_cfg(otq_cfg),
                    stamps=stamps, source="ledger" if args.work_ledger else "none",
                    malformed_lines=stamps_info["malformed_lines"], ledger=stamps_info,
                    archive_root=args.archive_root)
    grade = evaluate_history(
        otq_cfg, rubric["aggregation"], history_context, work, measure_fn,
        sys.modules[__name__], gates_ok and s_func >= 1.0,
        final_odb=cwd / "out/6_final.odb", output_dir=args.output.parent,
        grading_errors=args.grading_error)
    hints = evaluate_artifact_hints(rubric.get("artifact_hints", []), cwd)
    points = grade["checkpoint_checks"]
    best_g = max(grade["envelope"], default=0.0)
    first_valid = next((i for i, value in enumerate(grade["envelope"]) if value > 0), None)
    objective = objective_from_cfg(otq_cfg).as_dict()
    work_summary = {"enabled": otq_cfg.get("work_budget_enabled", True),
                    "mode": otq_cfg.get("trajectory_axis") or (
                        "cpu_work" if otq_cfg.get("work_budget_enabled", True) else "quality_only"),
                    "total_cpu_ns": work.total_ns, "slot_cpu_s": work.slot_ns / 1e9,
                    "stamps_source": work.source, "stamps_total": len(stamps),
                    "stamps_ledger": stamps_info, "archive_root": str(args.archive_root),
                    "agent_timing": grade.get("agent_timing")}
    if otq_cfg.get("trajectory_axis"):
        first_valid = None                                                  
    result = {
        **grade, "task_id": rubric["task_id"],
        "schema_version": "ic_atlas-rubric-result/1.0",
        "S_func": round(s_func, 4),
        "OTQ_AUC": round(grade["trajectory_score_with_final"], 4),
        "metrics": {key: value if is_num(value) and math.isfinite(value) else None
                    for key, value in metrics.items()},
        "columns": {"objective": objective, "best_g": best_g,
                    "beat_margin": best_g - 1.0,
                    "checkpoint_count": grade["unique_history_count"],
                    "valid_count": sum(point["qualified"] for point in points),
                    "first_valid_slot": first_valid,
                    "otq_semantics": SCORING_POLICY_VERSION},
        "otq_summary": {"budget_n": otq_cfg["budget_n"],
                        "checkpoint_count": grade["unique_history_count"],
                        "valid_count": sum(point["qualified"] for point in points),
                        "envelope": grade["envelope"],
                        "otq_auc": grade["trajectory_score_with_final"],
                        "best_g": best_g, "first_valid_slot": first_valid,
                        "sample_points": points, "work": work_summary,
                        "final_point_included": grade["final_point_included"],
                        "final_excluded_reason": grade["final_excluded_reason"]},
        "hard_gates": [asdict(gate) for gate in gate_results],
        "artifact_hints": [asdict(hint) for hint in hints],
    }
    write_history_json(args.output, result)
    print(f"task_id={result['task_id']} total={result['total_score']:.4f} "
          f"passed={result['task_passed']} grading_status={result['grading_status']}")
    print(f"history={result['unique_history_count']} verified={result['verified_history_count']} "
          f"unresolved={result['unresolved_history_count']} "
          f"q_f={result['history_functional_pass_ratio']} "
          f"q_p={result['history_physical_pass_ratio']}")
    print(f"H_hist={result['history_qualified_score']} "
          f"H_all={result['trajectory_score_with_final']} "
          f"final_qualified={result['final_qualified']}")
    sys.exit(2 if result["grading_status"] != "complete" else
             0 if result["task_passed"] else 1)


if __name__ == "__main__":
    main()
