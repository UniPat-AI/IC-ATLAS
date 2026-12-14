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
    "reference_tb": (2183, 2492, 28),
    "smoke_tb": (483, 356, 4)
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

    def test_baseline_and_preserved_performance(self):
        for bench, expected in EXPECTED.items():
            with self.subTest(bench=bench):
                passed, metrics, unused, records = self.simulate(bench)
                self.assertTrue(passed)
                self.assertEqual(metrics["pass_count"], expected[0])
                self.assertEqual(metrics["total_count"], expected[0])
                self.assertEqual((metrics["total_op_cycles"], metrics["op_count"]), expected[1:])


    def delayed_completion(self, source, cycles, busy_only):
        if busy_only:
            body = f"""reg active_request;
    reg busy_request;
    reg [{cycles - 1}:0] done_delay;
    reg previous_done;
    assign done = busy_request ? done_delay[{cycles - 1}] : rd_done;
    always @(posedge clk or negedge rst_n) begin
        if (!rst_n) begin
            active_request <= 0;
            busy_request <= 0;
            done_delay <= 0;
            previous_done <= 0;
        end else begin
            done_delay <= {{done_delay[{cycles - 2}:0], rd_done}};
            previous_done <= done;
            if (!active_request && rd) active_request <= 1;
            if (active_request && rd && !done) busy_request <= 1;
            if (previous_done && !done) begin
                active_request <= 0;
                busy_request <= 0;
            end
        end
    end"""
        else:
            body = f"""reg [{cycles - 1}:0] done_delay;
    assign done = done_delay[{cycles - 1}];
    always @(posedge clk or negedge rst_n)
        if (!rst_n) done_delay <= 0;
        else done_delay <= {{done_delay[{cycles - 2}:0], rd_done}};"""
        return replace_exact(source, "assign      done    = rd_done;", body)

    def test_busy_request_latency_violation_is_scored(self):
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                self.require_rejected(
                    bench, "busy_delay20", "EF_QSPI_XIP_CTRL_staged.v",
                    lambda source: self.delayed_completion(source, 20, True),
                    ("F06_latency", "busy_request_bound"))

    def test_exact_96_cycle_boundary_is_accepted(self):
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                passed, metrics, parsed, records = self.simulate(
                    bench, "legal_delay7", "EF_QSPI_XIP_CTRL_staged.v",
                    lambda source: self.delayed_completion(source, 7, False))
                self.assertTrue(passed, json.dumps(parsed))
                self.assertEqual(metrics["total_op_cycles"], 96 * metrics["op_count"])

    def test_one_cycle_done_is_accepted(self):
        def mutate(source):
            replacement = """reg previous_raw_done;
    always @(posedge clk or negedge rst_n)
        if (!rst_n) previous_raw_done <= 0;
        else previous_raw_done <= rd_done;
    assign done = rd_done && previous_raw_done;"""
            return replace_exact(source, "assign      done    = rd_done;", replacement)
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                passed, metrics, parsed, records = self.simulate(
                    bench, "legal_one_cycle_done", "EF_QSPI_XIP_CTRL_staged.v", mutate)
                self.assertTrue(passed, json.dumps(parsed))


if __name__ == "__main__":
    unittest.main()
