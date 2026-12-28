import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from measure.backend_verifier import checkpoint_checks, private_regression, verify

PACKAGE = Path(__file__).resolve().parents[1]
MEASURE = PACKAGE / "tests/measure"


class SpecContractTests(unittest.TestCase):
    def simulate(self, bench, changes=None, extra=None):
        if not shutil.which("iverilog") or not shutil.which("vvp"):
            self.skipTest("host Icarus is required")
        with tempfile.TemporaryDirectory(prefix="bus-contract-") as directory:
            work = Path(directory)
            sources = []
            for source in sorted((PACKAGE / "solution/reference_src").glob("*.v")):
                text = source.read_text()
                for old, new in (changes or {}).get(source.name, []):
                    self.assertEqual(text.count(old), 1, (source.name, old))
                    text = text.replace(old, new)
                target = work / source.name
                target.write_text(text)
                sources.append(target)
            tops = ["-s", bench]
            for name, text in (extra or {}).items():
                target = work / (name + ".v")
                target.write_text(text)
                sources.append(target)
                tops += ["-s", name]
            binary = work / "test.vvp"
            command = ["iverilog", "-g2012", *tops, "-o", str(binary),
                       *map(str, sources), str(MEASURE / (bench + ".v"))]
            compiled = subprocess.run(command, text=True, capture_output=True, timeout=30)
            self.assertEqual(compiled.returncode, 0, compiled.stdout + compiled.stderr)
            process = subprocess.run(["vvp", str(binary)], text=True, capture_output=True, timeout=60)
            self.assertEqual(process.returncode, 0, process.stdout + process.stderr)
            output = process.stdout + process.stderr
            policy = checkpoint_checks.load_policy(MEASURE / "grading_checks.json")
            if bench == "reference_tb":
                result = verify.functional_result(output, process.returncode, private_regression.primary_policy(policy))
            else:
                result = private_regression.parse(output, process.returncode, False, policy)
            result["raw_metrics"] = dict(re.findall(r"IC_ATLAS_METRIC=(\w+)=([0-9]+)", output))
            result["output"] = output
            if os.environ.get("SPEC_CONTRACT_LOG_DIR"):
                log_root = Path(os.environ["SPEC_CONTRACT_LOG_DIR"]) / PACKAGE.name
                log_root.mkdir(parents=True, exist_ok=True)
                self._simulation_index = getattr(self, "_simulation_index", 0) + 1
                log = log_root / (self.id().split(".")[-1] + "_" + bench + "_" + str(self._simulation_index))
                log.with_suffix(".log").write_text(output)
                log.with_suffix(".json").write_text(json.dumps({key: value for key, value in result.items() if key != "output"}, indent=2))
            return result

    def require_pass(self, result, cycles=None, ops=None):
        self.assertTrue(result["passed"], result["output"])
        self.assertEqual(result["raw_metrics"]["pass_count"], result["raw_metrics"]["total_count"])
        if cycles is not None:
            self.assertEqual(int(result["raw_metrics"]["total_op_cycles"]), cycles)
            self.assertEqual(int(result["raw_metrics"]["op_count"]), ops)

    def require_failure(self, result, group=None):
        self.assertFalse(result["passed"], result["output"])
        self.assertLess(int(result["raw_metrics"]["pass_count"]), int(result["raw_metrics"]["total_count"]))
        if group:
            groups = result["functional_groups"]["groups"]
            self.assertEqual(next(row["state"] for row in groups if row["id"] == group), "FAIL")

    def test_power_rejects_wrong_write_payload(self):
        root = Path(__file__).resolve().parents[1]
        runner = root / "tests/measure/backend_verifier/public_power/run.py"
        rtl = "\n".join(p.read_text() for p in sorted((root / "solution/reference_src").glob("*.v")))
        mutant = rtl.replace("assign wbs_dat_o = data_reg;", "assign wbs_dat_o = 0;")
        mutant = mutant.replace("assign wbs_dat_o = wbs_dat_o_reg;", "assign wbs_dat_o = 0;")
        self.assertNotEqual(rtl, mutant)
        with tempfile.TemporaryDirectory() as name:
            work = Path(name)
            (work / "empty.v").touch()
            for tag, source in (("valid", rtl), ("invalid", mutant)):
                (work / "net.v").write_text(source)
                result = subprocess.run(
                    [sys.executable, "-IB", str(runner), "net.v", "--library", "empty.v",
                     "--out", tag + ".vcd"], cwd=work, capture_output=True, text=True, timeout=60)
                if tag == "valid":
                    self.assertEqual(result.returncode, 0, result.stderr)
                else:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("downstream transfer mismatch", result.stderr)

    def test_baseline_and_unchanged_performance(self):
        for bench, cycles, ops in (("reference_tb", 1308, 249), ("smoke_tb", 160, 34)):
            with self.subTest(bench=bench):
                self.require_pass(self.simulate(bench), cycles, ops)

    def test_low_address_bits_are_not_aliased(self):
        changes = {"wb_adapter.v": [("assign wbs_adr_o = adr_reg;", "assign wbs_adr_o = {adr_reg[ADDR_WIDTH-1:2], 2'b00};")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_failure(self.simulate(bench, changes), "F16_full_address" if bench == "reference_tb" else None)

    def test_high_address_bits_are_not_aliased(self):
        changes = {"wb_adapter.v": [("assign wbs_adr_o = adr_reg;", "assign wbs_adr_o = {{(ADDR_WIDTH-12){1'b0}}, adr_reg[11:0]};")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_failure(self.simulate(bench, changes), "F16_full_address" if bench == "reference_tb" else None)


if __name__ == "__main__":
    unittest.main()

