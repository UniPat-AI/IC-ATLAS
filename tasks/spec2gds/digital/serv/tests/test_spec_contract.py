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
    "reference_tb": (1087, 45005, 905),
    "smoke_tb": (363, 4926, 97)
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


    def bus_variant(self, source, signal, width, expression):
        declaration = ("localparam CSR_REGS = WITH_CSR*4;\n"
                       f"   wire {width} core_signal;\n"
                       f"   assign {signal} = {expression};")
        source = replace_exact(source, "localparam CSR_REGS = WITH_CSR*4;", declaration)
        spacing = {"o_dbus_adr": "   ", "o_dbus_dat": "   ", "o_dbus_sel": "   ",
                   "o_dbus_we": "    ", "o_ibus_adr": "   "}[signal]
        return replace_exact(source, f".{signal}{spacing}({signal})",
                             f".{signal}{spacing}(core_signal)")

    def test_all_request_fields_are_checked_at_ack(self):
        variants = [
            ("address", "o_dbus_adr", "[31:0]", "core_signal ^ (i_dbus_ack ? 32'd4 : 32'd0)",
             "F05_load_store", "data request held through ACK"),
            ("data", "o_dbus_dat", "[31:0]", "core_signal ^ (i_dbus_ack ? 32'd1 : 32'd0)",
             "F05_load_store", "data request held through ACK"),
            ("select", "o_dbus_sel", "[3:0]", "core_signal ^ (i_dbus_ack ? 4'd1 : 4'd0)",
             "F05_load_store", "data request held through ACK"),
            ("direction", "o_dbus_we", "", "core_signal | i_dbus_ack",
             "F05_load_store", "data request held through ACK"),
            ("instruction_address", "o_ibus_adr", "[31:0]", "core_signal ^ (i_ibus_ack ? 32'd4 : 32'd0)",
             "F04_control_flow", "instruction request held through ACK"),
        ]
        for name, signal, width, expression, group, member in variants:
            for bench in EXPECTED:
                with self.subTest(variant=name, bench=bench):
                    self.require_rejected(
                        bench, "ack_" + name, "serv_synth_wrapper.v",
                        lambda source: self.bus_variant(source, signal, width, expression), (group, member))

    def test_unselected_write_bytes_remain_free(self):
        expression = ("core_signal | ~{{8{o_dbus_sel[3]}}, {8{o_dbus_sel[2]}}, "
                      "{8{o_dbus_sel[1]}}, {8{o_dbus_sel[0]}}}")
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                passed, unused, parsed, records = self.simulate(
                    bench, "unselected_bytes_ones", "serv_synth_wrapper.v",
                    lambda source: self.bus_variant(source, "o_dbus_dat", "[31:0]", expression))
                self.assertTrue(passed, json.dumps(parsed))

    def test_memory_changes_at_ack_not_request_edge(self):
        observer = """
   integer audited_stores = 0;
   reg [31:0] audited_address, before_store, after_store, audited_data;
   reg [3:0] audited_select;
   integer audited_lane;
   always @(posedge clk) begin
      if (!i_rst && !frozen && dbus_go && o_dbus_we && !adr_arm && !adr_halt) begin
         audited_stores = audited_stores + 1;
         audited_address = o_dbus_adr;
         audited_data = o_dbus_dat;
         audited_select = o_dbus_sel;
         before_store = mem[audited_address[12:2]];
         after_store = before_store;
         for (audited_lane = 0; audited_lane < 4; audited_lane = audited_lane + 1)
            if (audited_select[audited_lane])
               after_store[8*audited_lane +: 8] = audited_data[8*audited_lane +: 8];
         #0.001;
         if (mem[audited_address[12:2]] !== before_store)
            $fatal(1, "memory committed before the ACK edge");
         @(posedge clk);
         if (i_dbus_ack !== 1'b1) $fatal(1, "missing ACK at the promised edge");
         #0.001;
         if (mem[audited_address[12:2]] !== after_store)
            $fatal(1, "memory did not commit exactly at ACK");
      end
   end
   final if (audited_stores == 0) $fatal(1, "commit observer was not exercised");
endmodule
"""
        for bench in EXPECTED:
            with self.subTest(bench=bench):
                passed, metrics, parsed, records = self.simulate(
                    bench, "commit_edge_observer",
                    bench_transform=lambda source: replace_exact(source, "endmodule", observer))
                self.assertTrue(passed, json.dumps(parsed))


if __name__ == "__main__":
    unittest.main()
