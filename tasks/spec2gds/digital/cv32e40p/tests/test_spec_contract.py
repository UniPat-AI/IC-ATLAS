import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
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
    "reference_tb": (147, 1497, 787),
    "smoke_tb": (76, 177, 151)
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

    def test_first_fetch_address_and_unbounded_startup(self):
        # The test memory indexes only the low 16 bits. A wrong upper bit
        # must still fail the boot address check even with correct results.
        def wrong_address(tb):
            tb = replace_exact(tb, "wire [31:0] instr_addr;",
                               "wire [31:0] fetch_pc, instr_addr; assign instr_addr = fetch_pc ^ 32'h10000;")
            return replace_exact(tb, ".instr_addr_o        (instr_addr)", ".instr_addr_o        (fetch_pc)")

        for bench in EXPECTED:
            passed, *_ = self.simulate(bench, "alias", bench_transform=wrong_address)
            self.assertFalse(passed)

        def late_start(tb):
            return replace_exact(tb, ".fetch_enable_i      (fetch_enable)",
                                 ".fetch_enable_i      (fetch_enable && (op_count != 0 || cyc >= 400010))")
        passed, metrics, *_ = self.simulate("smoke_tb", "slow_boot", bench_transform=late_start)
        self.assertTrue(passed)
        self.assertGreater(metrics["total_op_cycles"], 400000)

    def test_baseline_and_preserved_performance(self):
        for bench, expected in EXPECTED.items():
            with self.subTest(bench=bench):
                passed, metrics, unused, records = self.simulate(bench)
                self.assertTrue(passed)
                self.assertEqual(metrics["pass_count"], expected[0])
                self.assertEqual(metrics["total_count"], expected[0])
                self.assertEqual((metrics["total_op_cycles"], metrics["op_count"]), expected[1:])


    def test_overflow_result_is_scored(self):
        old = "assign Res_DO = (ResInv_SP ? -$signed(OutMux_D) : OutMux_D);"
        new = ("assign Res_DO = (!RemSel_SP && !ResInv_SP && CompInv_SP && "
               "OutMux_D == 32'h80000000) ? 32'd0 : (ResInv_SP ? -$signed(OutMux_D) : OutMux_D);")
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                self.require_rejected(bench, "overflow_zero", "sv2v_out.v",
                                      lambda source: replace_exact(source, old, new),
                                      ("F05_multiply_divide", "mem:00001300"))

    def test_reserved_halfwords_trap_and_return_by_two_bytes(self):
        old = "3'b100, 3'b101, 3'b110, 3'b111: illegal_instr_o = 1'b1;"
        new = ("3'b100, 3'b101, 3'b110, 3'b111: begin "
               "illegal_instr_o = 1'b0; instr_o = 32'h00000013; end")
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                self.require_rejected(bench, "reserved_ca_legal", "sv2v_out.v",
                                      lambda source: replace_exact(source, old, new),
                                      ("F06_csr_and_traps", "mem:00001404"))


if __name__ == "__main__":
    unittest.main()
