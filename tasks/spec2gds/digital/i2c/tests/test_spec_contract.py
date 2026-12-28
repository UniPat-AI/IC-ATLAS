import json
import os
from pathlib import Path
import re
import shutil
import subprocess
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

    def fifo_depth(self, depth=None):
        changes = []
        if depth:
            changes += [(".DEPTH(CMD_FIFO_DEPTH)", ".DEPTH(" + depth + ")"),
                        (".DEPTH(WRITE_FIFO_DEPTH)", ".DEPTH(" + depth + ")")]
        return {"i2c_master_axil.v": changes}

    def test_acquisition_delay_and_active_busy(self):
        delay = {"i2c_master_axil.v": [
            ("wire cmd_ready_int;", """wire cmd_ready_int, core_ready;
reg [12:0] startup;
always @(posedge clk)
    if (rst) startup <= 4096;
    else if (startup != 0 && cmd_valid_int) startup <= startup - 1;
assign cmd_ready_int = core_ready && startup == 0;"""),
            (".s_axis_cmd_valid(cmd_valid_int)", ".s_axis_cmd_valid(cmd_valid_int && startup == 0)"),
            (".s_axis_cmd_ready(cmd_ready_int)", ".s_axis_cmd_ready(core_ready)")]}
        missing_busy = {"i2c_master_axil.v": [
            ("s_axil_rdata_next[0]  = busy_int;", "s_axil_rdata_next[0]  = 0;")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_pass(self.simulate(bench, delay))
        self.require_failure(self.simulate("smoke_tb", missing_busy))

    def test_baseline_contract_and_unchanged_performance(self):
        for bench, cycles, ops in (("reference_tb", 3560, 11), ("smoke_tb", 1764, 5)):
            with self.subTest(bench=bench):
                self.require_pass(self.simulate(bench), cycles, ops)

    def test_corrected_admission_accepts_32_64_and_larger_queues(self):
        for depth in ("32", "64", "128"):
            for bench, cycles, ops in (("reference_tb", 3560, 11), ("smoke_tb", 1764, 5)):
                with self.subTest(depth=depth, bench=bench):
                    self.require_pass(self.simulate(bench, self.fifo_depth(depth)), cycles, ops)

    def test_original_overflow_bug_is_rejected_by_real_functional_group(self):
        for depth in (None, "64"):
            with self.subTest(depth=depth):
                changes = self.fifo_depth(depth)
                changes["i2c_master_axil.v"] += [
                    ("                    cmd_valid_next = cmd_valid_next && cmd_ready;\n", ""),
                    ("data_in_valid_next = data_in_ready;", "data_in_valid_next = 1'b1;"),
                ]
                result = self.simulate("reference_tb", changes)
                self.require_failure(result, "F12_queue_overflow")
                self.assertTrue(result["complete"])
                group = next(row for row in result["functional_groups"]["groups"]
                             if row["id"] == "F12_queue_overflow")
                failed = {row["check_id"] for row in group["evidence"] if not row["passed"]}
                self.assertEqual(failed, {"assertion_83", "assertion_86"})
                for name, expected in (("pass_count", 84), ("total_count", 86),
                                       ("total_op_cycles", 3560), ("op_count", 11)):
                    self.assertEqual(int(result["raw_metrics"][name]), expected)

    def test_less_than_32_entries_is_rejected(self):
        self.require_failure(self.simulate("reference_tb", self.fifo_depth("16")), "F12_queue_overflow")

    def test_ready_zero_is_rejected_by_real_functional_group(self):
        changes = self.fifo_depth()
        changes["i2c_master_axil.v"] += [
            ("assign s_axil_awready = s_axil_awready_reg;", "assign s_axil_awready = 1'b0;"),
            ("assign s_axil_wready = s_axil_wready_reg;", "assign s_axil_wready = 1'b0;"),
            ("assign s_axil_arready = s_axil_arready_reg;", "assign s_axil_arready = 1'b0;"),
        ]
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_failure(self.simulate(bench, changes), "F02_host_responses" if bench == "reference_tb" else None)

    def test_one_cycle_width_fails_the_actual_scored_assertion(self):
        probe = """module width_probe;
          initial begin
            wait (reference_tb.mon_en === 1'b1);
            force reference_tb.mon_hi_min = 1;
            force reference_tb.mon_lo_min = 1;
          end
        endmodule"""
        result = self.simulate("reference_tb", self.fifo_depth(), {"width_probe": probe})
        self.require_failure(result, "F06_bus_timing")


if __name__ == "__main__":
    unittest.main()
