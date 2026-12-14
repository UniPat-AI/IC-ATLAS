#!/usr/bin/env python3
"""Expose one hardened ODB verification through the existing task rubric logs."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

if __package__:
    from . import verify
    from . import checkpoint_checks
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import verify
    import checkpoint_checks


def succeeded(stage):
    execution = stage.get("execution", {})
    return (stage.get("complete") is True and execution.get("returncode") == 0
            and execution.get("timed_out") is False and not execution.get("output_error"))


def metric_lines(metrics):
    return ["IC_ATLAS_METRIC=%s=%s" % (name, format(value, ".17g"))
            for name, value in metrics.items() if verify.finite(value)]


def interface_logs(report, output, process_returncode, checkpoint=None):
    checks, stages = report.get("checks", {}), report.get("stages", {})
    corners = report.get("effective_profile", {}).get("corners", [])
    if not corners:
        raise verify.VerificationError("verifier result has no timing corner")
    corner_names = [corner["name"] for corner in corners]
    backend_names = ["trusted_odb", "power", "geometry_export", "connectivity", "lvs"]
    backend_names += [prefix + name for name in corner_names for prefix in ("backend_", "metrics_")]
    check_names = ["trusted_library", "power_and_identity", "geometry_export", "metal_connectivity",
                   "device_lvs", "inputs_unchanged"]
    check_names += [prefix + name for name in corner_names for prefix in ("backend:", "timing_metrics:")]
    if report.get("effective_profile", {}).get("ir_drop_max_mv") is not None:
        backend_names.append("static_ir")
        check_names.append("static_ir")
    physical_groups = checkpoint.get("physical") if type(checkpoint) is dict else None
    physical_ok = (type(physical_groups) is list
                   and len(physical_groups) == len(checkpoint_checks.PHYSICAL_GROUPS)
                   and all(type(row) is dict and row.get("id") == group_id
                           and row.get("state") == "PASS"
                           for row, (group_id, _) in zip(physical_groups, checkpoint_checks.PHYSICAL_GROUPS))
                   and checkpoint.get("grading_status") == "complete")
    backend_ok = (process_returncode in (0, 1) and not report.get("errors")
                  and all(checks.get(name) is True for name in check_names)
                  and all(stages.get(name, {}).get("passed") is True
                          and stages[name].get("complete") is True for name in backend_names)
                  and physical_ok)
    backends = [stages.get("backend_" + name, {}) for name in corner_names]
    flow_ok = all(stage.get("complete") is True and stage.get("checks", {}).get("flow:completed") is True
                  for stage in backends)
    drc_ok = all(stage.get("complete") is True and stage.get("checks", {}).get("flow:drc_clean") is True
                 and stage.get("drc_report", {}).get("passed") is True for stage in backends)
    first = stages.get("metrics_" + corner_names[0], {})
    measured = first.get("metrics", {})
    positive = ("effcp_ns", "chip_area_um2", "die_area_um2", "core_area_um2", "cell_count", "grader_spef_bytes")
    numeric = positive + ("power_mw", "wns_ns", "drc_count", "parasitics_valid")
    ppa_valid = (checks.get("trusted_library") is True and checks.get("inputs_unchanged") is True
                 and succeeded(first) and all(verify.finite(measured.get(name)) for name in numeric)
                 and all(measured[name] > 0 for name in positive)
                 and float(measured["cell_count"]).is_integer() and measured["power_mw"] >= 0
                 and measured["drc_count"] >= 0 and float(measured["drc_count"]).is_integer()
                 and measured["parasitics_valid"] == 1)
    metrics = dict(measured) if ppa_valid else {}
    if checkpoint is not None:
        verified_metrics = checkpoint.get("metrics", {})
        measurement = [row for row in checkpoint.get("physical", []) if row.get("id") == "P09_measurement"]
        energy_names = checkpoint_checks.activity_evidence.NUMERIC_METRICS
        ppa_valid = (ppa_valid and len(measurement) == 1 and measurement[0].get("state") == "PASS"
                     and all(verify.finite(verified_metrics.get(name)) for name in energy_names)
                     and verified_metrics["benchmark_energy_nj"] > 0)
        if ppa_valid:
            metrics.update({name: verified_metrics[name] for name in energy_names})
        else:
            metrics = {}
    functional = stages.get("functional", {})
    counts = functional.get("metrics", {})
    pc, tc = counts.get("pass_count"), counts.get("total_count")
    counts_valid = (functional.get("complete") is True and verify.finite(pc) and verify.finite(tc)
                    and float(pc).is_integer() and float(tc).is_integer() and 0 <= pc <= tc and tc > 0)
    gl_metrics = {"pass_count": pc, "total_count": tc} if counts_valid else {}
    execution = functional.get("execution", {})
    performance_valid = True
    performance_names = ("total_op_cycles", "op_count", "avg_op_cycles", "total_cycles")
    if counts_valid and execution.get("log"):
        log = Path(execution["log"])
        if log.resolve().parent != output.resolve() or verify.sha256(log) != execution.get("log_sha256"):
            raise verify.VerificationError("functional log differs from verifier result")
        raw = verify.parse_markers(log.read_text(), "IC_ATLAS_METRIC=")
        for name in performance_names:
            if name in raw:
                try:
                    value = float(raw[name])
                except ValueError:
                    literal = raw[name].strip()
                    if literal and set(literal.lower()) <= {"x", "z"}:
                        performance_valid = False
                        continue
                    raise
                if (not verify.finite(value) or value < 0
                        or (name != "avg_op_cycles" and not value.is_integer())):
                    performance_valid = False
                    continue
                gl_metrics[name] = value
    if not performance_valid:
        gl_metrics = {name: value for name, value in gl_metrics.items() if name not in performance_names}
    cycles, operations = gl_metrics.get("total_op_cycles"), gl_metrics.get("op_count")
    if verify.finite(cycles) and verify.finite(operations) and operations > 0 and cycles > 0:
        gl_metrics.setdefault("avg_op_cycles", cycles / operations)
    functional_ok = (counts_valid and performance_valid
                     and succeeded(stages.get("functional_compile", {})) and succeeded(functional))
    if "private_regression" in report.get("checks", {}):
        functional_ok = functional_ok and report["checks"]["private_regression"] is True
    func_pass = functional_ok and checks.get("functional") is True
    qualified = (performance_valid and report.get("complete") is True
                 and report.get("passed") is True and process_returncode == 0
                 and physical_ok and checkpoint.get("qualified") is True)

    def marker(name, passed):
        return "IC_ATLAS_CHECK=%s:%s" % ("PASS" if passed else "FAIL", name)

    markers = [marker("flow:completed", flow_ok), marker("flow:drc_clean", drc_ok),
               marker("signoff:clean", backend_ok), marker("measure:func_pass", func_pass),
               marker("hardened:qualified", qualified)]
    drc = backends[0].get("metrics", {}).get("route_drc_count")
    route_metrics = metric_lines({"route_drc_count": drc})
    ppa_lines, gl_lines = metric_lines(metrics), metric_lines(gl_metrics)
    flags = sorted(set().union(*(stage.get("flags", {}) for stage in backends)))
    signoff_lines = ["IC_ATLAS_SIGNOFF=%s=%d" % (name, all(
        stage.get("complete") is True and stage.get("flags", {}).get(name) == "1"
        for stage in backends)) for name in flags]
    history = ppa_lines + gl_lines + route_metrics + signoff_lines + markers
    if ppa_valid and verify.finite(cycles) and verify.finite(operations) and operations > 0:
        history.append("IC_ATLAS_METRIC=perf_ns=%.6f" % (metrics["effcp_ns"] * cycles / operations))
    logs = {"gates.log": ppa_lines + gl_lines + route_metrics + markers,
            "metrics.log": ppa_lines, "history.log": history}
    return logs, (0 if functional_ok else 1), ppa_valid


def run(args):
    output = args.output.absolute()
    if output.exists() or output.is_symlink():
        raise verify.VerificationError("adapter output already exists: " + str(output))
    fixed = checkpoint_checks.parse_json(args.evaluation_inputs_file.read_bytes())["fixed_inputs"]
    command = [sys.executable, str(Path(verify.__file__).resolve()), "--odb", str(args.odb.absolute()),
               "--sdc", str(args.sdc.absolute()), "--top", args.top, "--output", str(output),
               "--profile", str(args.profile.absolute()), "--testbench", str(args.testbench.absolute()),
               "--glsim-lib", str(args.glsim_lib.absolute()), "--check-policy", str(args.check_policy.absolute())]
    if args.platform_dir:
        command += ["--platform-dir", str(args.platform_dir.absolute())]
    if getattr(args, "functional_config", None):
        command += ["--functional-config", str(args.functional_config.absolute())]
    process = subprocess.run(command, capture_output=True, text=True)
    output.mkdir(mode=0o700, parents=True, exist_ok=True)
    (output / "verifier.stdout.log").write_text(process.stdout)
    (output / "verifier.stderr.log").write_text(process.stderr)
    report = verify.read_json(output / "result.json")
    grouped = checkpoint_checks.build_checkpoint_checks(output / "result.json", args.check_policy,
        expected_result_sha256=verify.sha256(output / "result.json"),
        expected_odb_sha256=report["odb_sha256"], fixed_inputs=fixed)
    (output / "checkpoint_checks.json").write_text(json.dumps(grouped, indent=2, allow_nan=False) + "\n")
    logs, functional_exit, ppa_valid = interface_logs(report, output, process.returncode, grouped)
    for name, lines in logs.items():
        (output / name).write_text("\n".join(lines) + "\n")
    if not (output / "functional.log").exists():
        (output / "functional.log").write_text("")
    (output / "functional.exit").write_text(str(functional_exit) + "\n")
    print("\n".join(logs["history.log" if args.mode == "history" else "gates.log"]))
                                                                                 
    return 0 if args.mode == "final" or ppa_valid else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--odb", type=Path, required=True)
    parser.add_argument("--sdc", type=Path, required=True)
    parser.add_argument("--top", required=True)
    parser.add_argument("--testbench", type=Path, required=True)
    parser.add_argument("--glsim-lib", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--mode", choices=("final", "history"), required=True)
    parser.add_argument("--profile", type=Path, default=verify.HERE / "profiles/sky130hd.json")
    parser.add_argument("--platform-dir", type=Path)
    parser.add_argument("--check-policy", type=Path, default=verify.HERE.parent / "grading_checks.json")
    parser.add_argument("--evaluation-inputs-file", type=Path, required=True)
    parser.add_argument("--functional-config", type=Path)
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print("task adapter: " + str(error), file=sys.stderr)
        print("IC_ATLAS_CHECK=FAIL:signoff:clean")
        return 2


if __name__ == "__main__":
    sys.exit(main())
