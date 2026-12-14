#!/usr/bin/env python3
"""Run only trusted GL simulation against an authenticated derived netlist."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import sys

if __package__:
    from . import checkpoint_checks as checks, verify, private_regression
else:
    import checkpoint_checks as checks
    import verify
    import private_regression


def run(args):
    fixed = checks.parse_json(args.evaluation_inputs_file.read_bytes())["fixed_inputs"]
    policy = checks.load_policy(args.policy)
    kwargs = dict(expected_result_sha256=args.expected_result_sha256,
                  expected_odb_sha256=args.odb_sha256, fixed_inputs=fixed,
                  archive_manifest=args.archive_manifest,
                  expected_archive_manifest_sha256=args.expected_archive_manifest_sha256)
    baseline = checks.build_checkpoint_checks(args.backend_result, args.policy, **kwargs)
    if baseline["physical"][0]["state"] != "PASS":
        raise checks.EvidenceError("trusted library and design identity required for GL recheck")
    reader = checks.EvidenceReader(args.backend_result, args.expected_result_sha256,
                                   archive_manifest=args.archive_manifest,
                                   expected_archive_manifest_sha256=args.expected_archive_manifest_sha256)
    corner = reader.report["effective_profile"]["corners"][0]["name"]
    netlist_relative = "corner_" + corner + "/6_final.v"
    netlist = reader.read(netlist_relative)
    if not netlist:
        raise checks.EvidenceError("empty trusted derived netlist")
    if reader.records is None:
        record = reader.report.get("artifacts", {}).get(netlist_relative, {})
        if record.get("sha256") != checks.digest(netlist):
            raise checks.EvidenceError("derived netlist lacks an authenticated artifact hash")
    output = args.output.absolute()
    output.mkdir(parents=True, exist_ok=False, mode=0o700)
    inputs = output / "inputs"
    inputs.mkdir(mode=0o700)
    receipt = {key: baseline[key] for key in ("input_odb_sha256", "check_policy_sha256",
               "evaluation_inputs_sha256", "evaluation_inputs", "source_binding")}
    receipt.update(schema_version=1, kind="ic_atlas-functional-recheck", inputs={}, tools={},
                   netlist={"source_artifact": netlist_relative, "sha256": checks.digest(netlist)})

    def snapshot(role, name, raw):
        expected = checks.digest(netlist) if role == "netlist" else fixed[role]
        if checks.digest(raw) != expected:
            raise checks.EvidenceError("fixed GL input differs: " + role)
        destination = inputs / name
        with destination.open("xb") as stream:
            stream.write(raw)
        destination.chmod(0o400)
        receipt["inputs"][role] = {"path": str(destination.relative_to(output)), "sha256": expected}
        return destination

    design = snapshot("netlist", "6_final.v", netlist)
    tb = snapshot("testbench", "reference_tb.v", args.testbench.read_bytes())
    library = snapshot("glsim_lib", "cells.v", args.glsim_lib.read_bytes())
    regression_tb = private_regression.fixture(policy, args.policy.parent)
    if regression_tb is not None:
        regression_tb = snapshot(private_regression.ROLE, "smoke_tb.v", regression_tb.read_bytes())
    defines = []
    if args.functional_config is not None:
        config_path = snapshot("functional_config", "backend_functional.json", args.functional_config.read_bytes())
        config = checks.parse_json(config_path.read_bytes())
        if type(config) is not dict or set(config) != {"defines", "benchmark_hex"}:
            raise checks.EvidenceError("invalid functional configuration")
        if type(config["defines"]) is not list or type(config["benchmark_hex"]) is not bool:
            raise checks.EvidenceError("invalid functional configuration types")
        names = set()
        for value in config["defines"]:
            if type(value) is not str or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:=[A-Za-z0-9_'\".+-]+)?", value):
                raise checks.EvidenceError("invalid functional define")
            name = value.split("=", 1)[0]
            if name in names or name in ("FUNCTIONAL", "UNIT_DELAY", "IC_ATLAS_HEX"):
                raise checks.EvidenceError("duplicate or reserved functional define")
            names.add(name)
            defines.append("-D" + value)
        if config["benchmark_hex"]:
            benchmark = snapshot("benchmark_hex", "benchmark.hex", (args.functional_config.parent / "benchmark.hex").read_bytes())
            defines.append('-DIC_ATLAS_HEX="' + str(benchmark) + '"')
    elif fixed["functional_config"] is not None or fixed["benchmark_hex"] is not None:
        raise checks.EvidenceError("required functional configuration missing")
    tools = {}
    for name in ("iverilog", "vvp"):
        tool = shutil.which(name)
        if tool is None or checks.file_sha256(Path(tool).resolve()) != fixed["tool." + name]:
            raise checks.EvidenceError("fixed GL tool differs: " + name)
        tools[name] = tool
        receipt["tools"][name] = fixed["tool." + name]
    env = {key: value for key, value in os.environ.items() if key in ("PATH", "LD_LIBRARY_PATH", "LANG", "LC_ALL", "TMPDIR")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    timeout = reader.report["effective_profile"]["timeouts"]["functional"]
    compiled = output / "functional.vvp"
    command = [tools["iverilog"], "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0", *defines,
               "-o", compiled, design, tb, library]

    def execute(name, argv):
        execution, text = verify.run_command(argv, output, env, timeout, output / (name + ".log"))
        execution["log"] = Path(execution["log"]).name
        return execution, text

    receipt["compile"], _ = execute("functional_compile", command)
    if receipt["compile"]["returncode"] != 0 or receipt["compile"]["timed_out"]:
        functional = {"groups": checks.group_rows(private_regression.primary_policy(policy), "functional", "FAIL", "trusted GL compile failed"),
                      "complete": False, "requires_functional_recheck": False, "metrics": {}}
    else:
        receipt["execution"], text = execute("functional", [tools["vvp"], compiled])
        functional = checks.parse_functional(text, receipt["execution"]["returncode"], policy,
                                              timed_out=receipt["execution"]["timed_out"], legacy=False)
    if regression_tb is not None:
        secondary = private_regression.execute(policy, regression_tb, design, library, output, verify.run_command, env, tools)
        for name in ("compile", "execution"):
            if name in secondary:
                secondary[name]["log"] = Path(secondary[name]["log"]).name
        receipt["private_regression"] = secondary
        functional = private_regression.combine(functional, secondary["parsed"], policy)
    receipt["functional"] = functional
    for row in receipt["inputs"].values():
        if checks.file_sha256(output / row["path"]) != row["sha256"]:
            raise checks.EvidenceError("GL input changed during execution")
    target = output / "functional_checks.json"
    with target.open("x") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    combined = checks.build_checkpoint_checks(args.backend_result, args.policy, **kwargs,
                 functional_override={"path": str(target), "sha256": checks.file_sha256(target)})
    with (output / "checkpoint_checks.json").open("x") as stream:
        json.dump(combined, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps({"functional_receipt": str(target), "sha256": checks.file_sha256(target),
                      "grading_status": combined["grading_status"], "qualified": combined["qualified"]}))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend-result", type=Path, required=True)
    parser.add_argument("--expected-result-sha256", required=True)
    parser.add_argument("--archive-manifest", type=Path)
    parser.add_argument("--expected-archive-manifest-sha256")
    parser.add_argument("--odb-sha256", required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--testbench", type=Path, required=True)
    parser.add_argument("--glsim-lib", type=Path, required=True)
    parser.add_argument("--functional-config", type=Path)
    parser.add_argument("--evaluation-inputs-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        return run(args)
    except (OSError, ValueError, TypeError, KeyError) as error:
        print("functional recheck: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
