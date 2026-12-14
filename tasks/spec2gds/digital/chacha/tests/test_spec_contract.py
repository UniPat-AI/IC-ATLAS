import importlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
MEASURE = ROOT / "tests" / "measure"
PACKAGE = "_spec_contract_" + ROOT.name.replace("-", "_")
if PACKAGE not in sys.modules:
    package = types.ModuleType(PACKAGE)
    package.__path__ = [str(MEASURE / "backend_verifier")]
    sys.modules[PACKAGE] = package
checks = importlib.import_module(PACKAGE + ".checkpoint_checks")
regression = importlib.import_module(PACKAGE + ".private_regression")
PERFORMANCE = [77,1347,3,33]
VARIANTS = json.loads("[[\"invalid_busy_valid\",false,\"chacha.v\",\"{30'h0, core_data_out_valid, core_ready}\",\"{30'h0, (core_data_out_valid | ~core_ready), core_ready}\"],[\"invalid_live_plaintext\",false,\"chacha_core.v\",\"data_out_reg <= data_out_reg ^ final_block;\",\"data_out_reg <= data_in ^ final_block;\"],[\"invalid_secret_latency\",false,\"chacha.v\",\"assign read_data     = tmp_read_data;\",\"reg previous_ready;\\n  always @(posedge clk)\\n    if (!reset_n) previous_ready <= 1'b1;\\n    else previous_ready <= core_ready;\\n  wire visible_ready = !key_reg[0][0] || previous_ready;\\n  assign read_data     = tmp_read_data;\",\"{30'h0, core_data_out_valid, core_ready}\",\"{30'h0, (core_data_out_valid & visible_ready), (core_ready & visible_ready)}\"]]")


class SpecContractTests(unittest.TestCase):
    def test_baseline_and_contract_variants(self):
        self.assertIsNotNone(shutil.which("iverilog"), "host Icarus required")
        self.assertIsNotNone(shutil.which("vvp"), "host vvp required")
        artifact_root = os.environ.get("SPEC_CONTRACT_ARTIFACTS")
        if artifact_root:
            Path(artifact_root).mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=ROOT.name + "_", dir=artifact_root) as temporary:
            output = Path(temporary)
            retained = Path(artifact_root) / ROOT.name if artifact_root else None
            if retained:
                retained.mkdir(parents=True, exist_ok=True)
            policy = checks.load_policy(MEASURE / "grading_checks.json")
            for variant in [["baseline", True, "", "", ""]] + VARIANTS:
                name, expected_pass, target, *replacements = variant
                directory = output / name
                directory.mkdir()
                sources = []
                replacements_seen = 0
                for original in sorted((ROOT / "solution" / "reference_src").glob("*.v")):
                    text = original.read_text()
                    if original.name == target or target == "*":
                        for offset in range(0, len(replacements), 2):
                            before, after = replacements[offset:offset + 2]
                            occurrences = text.count(before)
                            if target != "*":
                                self.assertEqual(occurrences, 1, (name, original.name, before))
                            replacements_seen += occurrences
                            text = text.replace(before, after)
                    destination = directory / original.name
                    destination.write_text(text)
                    sources.append(str(destination))
                if target:
                    self.assertGreater(replacements_seen, 0, name)
                for bench in ("reference_tb", "smoke_tb"):
                    with self.subTest(variant=name, bench=bench):
                        binary = directory / (bench + ".vvp")
                        argv = ["iverilog", "-g2012", "-DFUNCTIONAL", "-DUNIT_DELAY=#0",
                                "-s", bench, "-o", str(binary), *sources, str(MEASURE / (bench + ".v"))]
                        compiled = subprocess.run(argv, capture_output=True, text=True, timeout=60)
                        self.assertEqual(compiled.returncode, 0, compiled.stderr)
                        executed = subprocess.run(["vvp", str(binary)], capture_output=True, text=True, timeout=60)
                        text = executed.stdout
                        metrics = {key: int(value) for key, value in
                                   re.findall(r"^IC_ATLAS_METRIC=(\w+)=(\d+)$", text, re.M)}
                        if bench == "reference_tb":
                            parsed = checks.parse_functional(text, executed.returncode, policy, legacy=False)
                            passed = parsed["complete"] and all(row["state"] == "PASS" for row in parsed["groups"])
                            sections = [json.loads(line.split("=", 1)[1]) for line in text.splitlines()
                                        if line.startswith("IC_ATLAS_FUNCTIONAL_SECTION=")]
                            self.assertEqual(sum(row["assertion_count"] for row in sections), metrics["total_count"])
                            for row in sections:
                                expected_group = next(group for group in policy["functional"] if group["id"] == row["group_id"])
                                self.assertEqual(row["assertion_count"], expected_group["assertion_count"])
                            self.assertTrue(parsed["complete"], parsed)
                            if not expected_pass:
                                self.assertTrue(any(row["state"] == "FAIL" for row in parsed["groups"]), parsed)
                        else:
                            parsed = regression.parse(text, executed.returncode, False, policy)
                            passed = parsed["passed"]
                            self.assertTrue(parsed["complete"], parsed)
                        if retained:
                            prefix = retained / (name + "__" + bench)
                            prefix.with_suffix(".stdout").write_text(text)
                            prefix.with_suffix(".stderr").write_text(executed.stderr)
                            prefix.with_suffix(".json").write_text(json.dumps(
                                {"compile_argv": argv, "compile_rc": compiled.returncode,
                                 "run_rc": executed.returncode, "metrics": metrics, "parsed": parsed},
                                indent=2) + "\n")
                        self.assertEqual(passed, expected_pass, (name, bench, parsed))
                        self.assertEqual(metrics["pass_count"] == metrics["total_count"], expected_pass)
                        if expected_pass:
                            expected_metrics = PERFORMANCE[0:2] if bench == "reference_tb" else PERFORMANCE[2:4]
                            self.assertEqual([metrics["op_count"], metrics["total_op_cycles"]], expected_metrics)


if __name__ == "__main__":
    unittest.main()
