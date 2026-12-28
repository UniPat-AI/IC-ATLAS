import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from measure.backend_verifier import checkpoint_checks, private_regression


TASK_ROOT = Path(__file__).resolve().parents[1]
MEASURE = TASK_ROOT / "tests" / "measure"


def replace_exact(source, old, new, count=1):
    if source.count(old) != count:
        raise AssertionError("mutation anchor count differs: " + old)
    return source.replace(old, new)


EXPECTED = {
    "reference_tb": (13499, 622, 311),
    "smoke_tb": (223, 90, 45)
}


class SpecContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which("iverilog") or not shutil.which("vvp"):
            raise unittest.SkipTest("host Icarus is required")
        cls.temporary = tempfile.TemporaryDirectory(prefix=TASK_ROOT.name + "-contract-")
        cls.addClassCleanup(cls.temporary.cleanup)
        cls.output = Path(cls.temporary.name)
        cls.policy = checkpoint_checks.load_policy(MEASURE / "grading_checks.json")
        cls.sources = sorted((TASK_ROOT / "solution" / "reference_src").glob("*.v"))
        cls.original_hashes = {source: hashlib.sha256(source.read_bytes()).hexdigest() for source in cls.sources}

    @classmethod
    def tearDownClass(cls):
        for source, expected in cls.original_hashes.items():
            if hashlib.sha256(source.read_bytes()).hexdigest() != expected:
                raise AssertionError("baseline source changed: " + str(source))

    def simulate(self, bench, variant="baseline", basename=None, transform=None, bench_transform=None):
        directory = self.output / variant / bench
        directory.mkdir(parents=True, exist_ok=True)
        sources = []
        for source in self.sources:
            if source.name == basename:
                mutated = directory / source.name
                mutated.write_text(transform(source.read_text()))
                sources.append(mutated)
            else:
                sources.append(source)
        testbench = MEASURE / (bench + ".v")
        if bench_transform is not None:
            candidate_tb = directory / (bench + ".v")
            candidate_tb.write_text(bench_transform(testbench.read_text()))
            testbench = candidate_tb
        executable = directory / "simulation.vvp"
        argv = [shutil.which("iverilog"), "-g2012", "-s", bench, "-o", str(executable),
                *map(str, sources), str(testbench)]
        compile_result = subprocess.run(argv, cwd=directory, capture_output=True, text=True, timeout=60)
        self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
        execution_argv = [shutil.which("vvp"), str(executable)]
        result = subprocess.run(execution_argv, cwd=directory, capture_output=True, text=True, timeout=120)
        metrics = {}
        for line in result.stdout.splitlines():
            if line.startswith("IC_ATLAS_METRIC="):
                name, value = line.removeprefix("IC_ATLAS_METRIC=").split("=", 1)
                self.assertNotIn(name, metrics)
                metrics[name] = float(value)
        if bench == "reference_tb":
            parsed = checkpoint_checks.parse_functional(result.stdout, result.returncode, self.policy)
            passed = parsed["complete"] and all(group["state"] == "PASS" for group in parsed["groups"])
        else:
            parsed = private_regression.parse(result.stdout, result.returncode, False, self.policy)
            passed = parsed["passed"]
        self.assertTrue(parsed["complete"], json.dumps(parsed))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertGreater(metrics.get("total_count", 0), 0)
        records = [json.loads(line.split("=", 1)[1]) for line in result.stdout.splitlines()
                   if line.startswith("IC_ATLAS_FUNCTIONAL_CHECK=")]
        log_root = os.environ.get("SPEC_CONTRACT_LOG_DIR")
        if log_root:
            archive = Path(log_root) / TASK_ROOT.name / variant / bench
            archive.mkdir(parents=True, exist_ok=True)
            (archive / "compile.stdout").write_text(compile_result.stdout)
            (archive / "compile.stderr").write_text(compile_result.stderr)
            (archive / "execute.stdout").write_text(result.stdout)
            (archive / "execute.stderr").write_text(result.stderr)
            (archive / "receipt.json").write_text(json.dumps({
                "compile_argv": argv, "compile_rc": compile_result.returncode,
                "execute_argv": execution_argv, "execute_rc": result.returncode,
                "metrics": metrics, "parsed": parsed, "passed": passed,
                "testbench_sha256": hashlib.sha256(testbench.read_bytes()).hexdigest(),
                "policy_sha256": hashlib.sha256((MEASURE / "grading_checks.json").read_bytes()).hexdigest()
            }, indent=2) + "\n")
        return passed, metrics, parsed, records

    def require_rejected(self, bench, variant, basename, transform, member):
        passed, metrics, parsed, records = self.simulate(bench, variant, basename, transform)
        self.assertFalse(passed)
        self.assertLess(metrics["pass_count"], metrics["total_count"])
        if bench == "reference_tb":
            group_id, check_id = member
            self.assertTrue(any(record == {"group_id": group_id, "check_id": check_id, "passed": False}
                                for record in records), json.dumps(records))
            self.assertEqual(next(group["state"] for group in parsed["groups"] if group["id"] == group_id), "FAIL")

    def test_power_rejects_dma_address(self):
        root = Path(__file__).resolve().parents[1]
        runner = root / "tests/measure/backend_verifier/public_power/run.py"
        rtl = "\n".join(p.read_text() for p in sorted((root / "solution/reference_src").glob("*.v")))
        mutant = rtl.replace("assign ADR_O = selected_address[31:2];",
                             "assign ADR_O = selected_address[31:2] + 1;")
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
                    self.assertIn("incorrect DMA address", result.stderr)

    def test_baseline_and_preserved_performance(self):
        for bench, expected in EXPECTED.items():
            with self.subTest(bench=bench):
                passed, metrics, unused, records = self.simulate(bench)
                self.assertTrue(passed)
                self.assertEqual(metrics["pass_count"], expected[0])
                self.assertEqual(metrics["total_count"], expected[0])
                self.assertEqual((metrics["total_op_cycles"], metrics["op_count"]), expected[1:])


    def test_synchronous_reset_is_rejected(self):
        old = "always @(posedge CLK_I or negedge reset_n)"
        new = "always @(posedge CLK_I)"
        for variant, count in (("synchronous_reset", 2), ("top_only_sync", 1), ("channels_only_sync", 1)):
            def mutate(source):
                if variant == "synchronous_reset":
                    return replace_exact(source, old, new, 2)
                self.assertEqual(source.count(old), 2)
                before, middle, after = source.split(old)
                return before + (new if variant == "top_only_sync" else old) + middle + (old if variant == "top_only_sync" else new) + after
            for bench in EXPECTED:
                with self.subTest(variant=variant, bench=bench):
                    self.require_rejected(bench, variant, "ocs_audio_icarus.v", mutate,
                                          ("F10_async_reset", "offedge_assertion"))

    def test_reset_at_multiple_legal_clock_phases(self):
        old = "#1 reset_n = 1'b0;\n            #1;"
        for offset, settle in (("0.25", "0.25"), ("2", "1")):
            for bench in EXPECTED:
                with self.subTest(offset=offset, bench=bench):
                    passed, metrics, parsed, records = self.simulate(
                        bench, "reset_phase_" + offset,
                        bench_transform=lambda source: replace_exact(
                            source, old, f"#{offset} reset_n = 1'b0;\n            #{settle};"))
                    self.assertTrue(passed, json.dumps(parsed))
                    self.assertEqual((metrics["total_op_cycles"], metrics["op_count"]), EXPECTED[bench][1:])


if __name__ == "__main__":
    unittest.main()
