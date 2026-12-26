"""Root-only transport between the existing verifier and pure history scoring."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import time

from history_scoring import CPU_END_AXIS, aggregate_history, admit_stamped_history, evaluation_identity


def parse_json(text):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("duplicate JSON key: " + key)
            result[key] = value
        return result

    def invalid(value):
        raise ValueError("nonfinite JSON value: " + value)

    return json.loads(text, object_pairs_hook=pairs, parse_constant=invalid)


def read_json(path, *, limit_bytes=16 << 20):
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > limit_bytes:
        raise ValueError(f"not a bounded regular report: {path}")
    return parse_json(path.read_text())


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name("." + path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    temporary.replace(path)


def prepare_inputs(tests_dir):
    """Bind the same readonly inputs for every checkpoint and final report."""
    tests = Path(tests_dir)
    measure = tests / "measure"
    bundle = measure / "backend_verifier"
    sys.path.insert(0, str(bundle))
    from checkpoint_checks import collect_fixed_inputs

    policy_path = measure / "grading_checks.json"
    policy = read_json(policy_path)
    policy_sha = hashlib.sha256(policy_path.read_bytes()).hexdigest()
    functional = measure / "backend_functional.json"
    fixed = collect_fixed_inputs(
        policy_path, sdc=measure / "measure.sdc", testbench=measure / "reference_tb.v",
        glsim_lib=Path(os.environ.get("IC_ATLAS_GLSIM_LIB",
                      "/opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v")),
        profile=measure / "backend_profile.json", task_config=tests / "task.toml",
        scoring_policy=tests / "history_scoring.py",
        functional_config=functional if functional.exists() else None,
        backend_manifest=bundle / "MANIFEST.json",
        platform_dir=Path(os.environ.get("PLATFORM_DIR",
                          "/OpenROAD-flow-scripts/flow/platforms/sky130hd")))
    path = Path(os.environ["IC_ATLAS_GRADE_TMP"]) / "evaluation_inputs.json"
    write_json(path, {"fixed_inputs": fixed})
    os.environ["IC_ATLAS_EVALUATION_INPUTS_FILE"] = str(path)
    return {"policy": policy, "policy_sha256": policy_sha, "fixed_inputs": fixed}


def _load_checks(path, errors, label):
    try:
        return read_json(path)
    except (OSError, ValueError) as exc:
        errors.append(f"{label}:report_unavailable:{type(exc).__name__}")
        return None


def read_agent_interval(root=Path('/var/lib/ic_atlas/agent_session')):
    root = Path(root)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
        raise ValueError('untrusted agent interval directory')
    records = []
    for name in ('start.json', 'end.json'):
        path = root / name
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('untrusted agent interval file')
        records.append(read_json(path))
    start, end = records
    if (not isinstance(start, dict) or not isinstance(end, dict)
            or end.get('schema_version') != 1 or end.get('state') != 'complete'
            or not isinstance(end.get('trial_id'), str) or not end['trial_id']
            or type(end.get('allocated_cpus')) is not int or end['allocated_cpus'] <= 0
            or end.get('reason') not in ('finished', 'failed', 'cancelled')
            or {k: v for k, v in end.items() if k not in ('end', 'reason', 'state')} != start):
        raise ValueError('incomplete or inconsistent agent interval')
    for boundary in ('start', 'end'):
        clock = end.get(boundary)
        if not isinstance(clock, dict) or any(type(clock.get(k)) is not int or clock[k] < 0
                                              for k in ('cpu_ns', 'mono_ns')):
            raise ValueError('invalid agent boundary clock')
    cpu = end['end']['cpu_ns'] - end['start']['cpu_ns']
    wall = end['end']['mono_ns'] - end['start']['mono_ns']
    if cpu <= 0 or wall <= 0:
        raise ValueError('empty or reversed agent interval')
    return dict(end, total_cpu_ns=cpu, wall_elapsed_ns=wall,
                allocated_core_time_ns=wall * end['allocated_cpus'])


def evaluate_history(otq_cfg, aggregation, context, work, measure_fn, kernel,
                     final_full_pass, *, final_odb, output_dir, grading_errors=()):
    """Measure every admitted unique snapshot; missing evidence is not a FAIL."""
    expected_discount = dict(
        check_policy="/tests/measure/grading_checks.json",
        quality_history_policy="qualified_only",
        ratio_scope="all_admitted_history_checkpoints",
        include_implicit_final_in_ratios=False,
        checkpoint_identity_policy="unique_evaluation_inputs",
        qualification_ratio="fully_qualified_over_admitted_unique_checkpoints",
        applies_to_final_states="all")
    if (aggregation.get("formula") != "qualified_trajectory_times_history_qualification_v4"
            or aggregation.get("history_discount") != expected_discount
            or otq_cfg.get("scoring_policy") != "history-qualification-cpu-end-v4"):
        raise ValueError("inconsistent historical qualification scoring policy")
    output_dir = Path(output_dir)
    temporary = Path(os.environ["IC_ATLAS_GRADE_TMP"])
    errors = list(grading_errors)
    interval, cpu_start_ns = None, 0
    if otq_cfg.get('trajectory_axis') == CPU_END_AXIS:
        try:
            interval = read_agent_interval()
            cpu_start_ns = interval['start']['cpu_ns']
            work.total_ns = interval['total_cpu_ns']
        except (OSError, ValueError, TypeError, KeyError):
            errors.append('sealed_agent_interval_unavailable')
            work.total_ns = None
    if work.source != "ledger" or not work.ledger or work.ledger.get("state") != "read":
        errors.append("trusted_root_ledger_unavailable")
    if work.malformed_lines:
        errors.append("trusted_root_ledger_malformed")
    admission = admit_stamped_history(
        work.stamps, otq_cfg, check_policy_sha256=context["policy_sha256"],
        fixed_inputs=context["fixed_inputs"], stamp_archive_root=str(work.archive_root),
        total_cpu_ns=work.total_ns, cpu_start_ns=cpu_start_ns)
    errors.extend(admission["admission_errors"])
    history = admission["history"]
    write_json(output_dir / "history_inventory.json", admission)
    final_path = Path(final_odb)
    final = {"iter": "final", "checks": None}
    if final_path.is_file() and not final_path.is_symlink():
        final["input_odb_sha256"] = kernel.sha256_file(final_path)
        final["evaluation_id"] = evaluation_identity(
            final["input_odb_sha256"], context["policy_sha256"], context["fixed_inputs"])
        final["checks"] = _load_checks(temporary / "backend_final/checkpoint_checks.json",
                                       errors, "final")
        final["qualification_gate"] = final_full_pass
    else:
        final["archive_error"] = "final_missing_or_not_regular"
    threshold = aggregation["task_passed_threshold"]

    def aggregate():
        return aggregate_history(
            otq_cfg, context["policy"], history, final,
            check_policy_sha256=context["policy_sha256"], total_cpu_ns=work.total_ns,
            task_passed_threshold=threshold,
            admitted_history_count=admission["admitted_history_count"],
            duplicate_count=admission["duplicate_count"], admission_errors=errors)

                                                                                
    write_json(output_dir / "history_coverage.json", aggregate())
    started = time.monotonic()
    for index, point in enumerate(history):
        chosen = None
        rejections = []
        for candidate in point["archive_candidates"]:
            reason = kernel.verify_archive(candidate, candidate["stamp"], work.archive_root)
            if reason is None:
                chosen = candidate
                break
            rejections.append(reason)
        if chosen is None:
            point["archive_error"] = ",".join(sorted(set(rejections))) or "archive_missing"
        elif measure_fn is None:
            errors.append(f"history:{point['iter']}:measurement_unavailable")
        else:
            cp = {"iter": chosen["iter"], "odb_sha256": chosen["input_odb_sha256"]}
            try:
                response = measure_fn(cp)
                extra = response[3] if len(response) > 3 else {}
                point["checks"] = extra.get("checkpoint_checks")
                point["measured_iter"] = chosen["iter"]
                if point["checks"] is None:
                    errors.append(f"history:{point['iter']}:measurement_report_missing")
                if kernel.verify_archive(chosen, chosen["stamp"], work.archive_root) is not None:
                    errors.append(f"history:{point['iter']}:archive_changed_during_verification")
                    point["checks"] = None
            except Exception as exc:
                errors.append(f"history:{point['iter']}:measurement_error:{type(exc).__name__}")
            if point["checks"] is not None:
                write_json(output_dir / "history_checks" / f"point_{index:04d}.json",
                           point["checks"])
        write_json(output_dir / "history_coverage.json", aggregate())
    result = aggregate()
    result['agent_timing'] = interval
    result["history_evaluation_wall_seconds"] = time.monotonic() - started
    result["history_inventory"] = admission
    result["excluded_history_count"] = len(admission["excluded"])
    result["measured_history_count"] = sum("measured_iter" in point for point in history)
    write_json(output_dir / "history_coverage.json", result)
    if final.get("checks") is not None:
        write_json(output_dir / "final_checks.json", final["checks"])
    return result
