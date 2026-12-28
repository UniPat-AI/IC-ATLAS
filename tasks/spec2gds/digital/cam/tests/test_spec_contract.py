import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure.backend_verifier import checkpoint_checks, private_regression

PACKAGE = Path(__file__).resolve().parents[1]
PERFORMANCE = {"reference": (225, 225), "smoke": (32, 32)}
MODEL = r"""
`timescale 1ns/1ps
`ifndef CAM_BUSY
`define CAM_BUSY 0
`endif
`ifndef CAM_INIT
`define CAM_INIT 0
`endif
module cam(input clk, input rst, input [4:0] write_addr,
           input [63:0] write_data, input write_delete, input write_enable,
           output reg write_busy, input [63:0] compare_data,
           output [31:0] match_many, output [31:0] match_single,
           output [4:0] match_addr, output match);
  reg [63:0] values [0:31];
  reg [31:0] occupied;
  reg [31:0] selected_many, registered_many;
  reg [31:0] selected_single, registered_single;
  reg [4:0] selected_addr, registered_addr;
  integer row_index, remaining;
  reg initializing;
  always @* begin
    selected_many = 0;
    selected_single = 0;
    selected_addr = 0;
    for (integer scan=31; scan>=0; scan=scan-1)
      if (occupied[scan] && values[scan] == compare_data) begin
        selected_many[scan] = 1;
        selected_addr = scan;
        selected_single = 32'b1 << scan;
      end
  end
`ifdef CAM_COMB
  assign match_many = selected_many;
  assign match_single = selected_single;
  assign match_addr = selected_addr;
`else
  assign match_many = registered_many;
  assign match_single = registered_single;
  assign match_addr = registered_addr;
`endif
  assign match = |match_many;
  always @(posedge clk) begin
    registered_many <= selected_many;
    registered_single <= selected_single;
    registered_addr <= selected_addr;
    if (rst) begin
      occupied <= 0;
      write_busy <= 1;
      remaining <= `CAM_INIT;
      initializing <= 1;
    end else if (initializing) begin
      if (remaining == 0) begin
        initializing <= 0;
        write_busy <= 0;
      end else remaining <= remaining-1;
    end else if (write_busy) begin
      if (remaining == 1) write_busy <= 0;
      remaining <= remaining-1;
    end else if (write_enable) begin
      occupied[write_addr] <= !write_delete;
      values[write_addr] <= write_data;
      write_busy <= (`CAM_BUSY != 0);
      remaining <= `CAM_BUSY;
    end
  end
endmodule
"""


class SpecContractTests(unittest.TestCase):
    def simulate(self, suite, *, model=None, defines=(), tag=""):
        if not shutil.which("iverilog") or not shutil.which("vvp"):
            self.skipTest("host Icarus is required")
        with tempfile.TemporaryDirectory(prefix="spec-contract-") as directory:
            temporary = Path(directory)
            timescale = temporary / "timescale.v"
            timescale.write_text("`timescale 1ns/1ps\n")
            source_root = PACKAGE / "solution/reference_src"
            sources = sorted(source_root.glob("*.v")) if model is None else []
            if model is not None:
                candidate = temporary / "model.v"
                candidate.write_text(model)
                sources.append(candidate)
            image = temporary / "test.vvp"
            compile_argv = ["iverilog", "-g2012", "-I", str(temporary), "-I", str(source_root / "include"),
                            "-s", suite + "_tb", "-o", str(image), *("-D" + value for value in defines),
                            str(timescale), *map(str, sources), str(timescale),
                            str(PACKAGE / "tests/measure" / (suite + "_tb.v"))]
            compiled = subprocess.run(compile_argv, capture_output=True, text=True, timeout=60)
            self.assertEqual(compiled.returncode, 0, compiled.stderr)
            executed = subprocess.run(["vvp", str(image)], capture_output=True, text=True, timeout=240)
            policy = checkpoint_checks.load_policy(PACKAGE / "tests/measure/grading_checks.json")
            if suite == "reference":
                parsed = checkpoint_checks.parse_functional(executed.stdout, executed.returncode, policy, legacy=False)
                passed = parsed["complete"] and all(group["state"] == "PASS" for group in parsed["groups"])
            else:
                parsed = private_regression.parse(executed.stdout, executed.returncode, False, policy)
                passed = parsed["passed"]
            metrics = dict(line.removeprefix("IC_ATLAS_METRIC=").split("=", 1)
                           for line in executed.stdout.splitlines() if line.startswith("IC_ATLAS_METRIC="))
            receipt = dict(task=PACKAGE.name, suite=suite, argv=compile_argv, returncode=executed.returncode,
                           parsed=parsed, metrics=metrics, passed=passed)
            if os.environ.get("DATAPATH_LOG_DIR"):
                output = Path(os.environ["DATAPATH_LOG_DIR"]) / PACKAGE.name
                output.mkdir(parents=True, exist_ok=True)
                prefix = output / (self._testMethodName + "_" + suite + tag)
                prefix.with_suffix(".stdout").write_text(executed.stdout)
                prefix.with_suffix(".stderr").write_text(executed.stderr)
                prefix.with_suffix(".compile.stderr").write_text(compiled.stderr)
                prefix.with_suffix(".json").write_text(json.dumps(receipt, indent=2) + "\n")
            self.assertEqual(executed.returncode, 0, executed.stderr)
            return receipt

    def assert_accepted(self, receipt):
        self.assertTrue(receipt["passed"], receipt["parsed"])
        self.assertEqual(receipt["metrics"]["pass_count"], receipt["metrics"]["total_count"])

    def assert_rejected(self, receipt, group):
        self.assertFalse(receipt["passed"], receipt)
        self.assertLess(int(receipt["metrics"]["pass_count"]), int(receipt["metrics"]["total_count"]))
        if receipt["suite"] == "reference":
            self.assertTrue(receipt["parsed"]["complete"], receipt["parsed"])
            self.assertEqual(next(row["state"] for row in receipt["parsed"]["groups"] if row["id"] == group), "FAIL")

    def test_power_rejects_wrong_single_match(self):
        root = Path(__file__).resolve().parents[1]
        runner = root / "tests/measure/backend_verifier/public_power/run.py"
        rtl = "\n".join(p.read_text() for p in sorted((root / "solution/reference_src").glob("*.v")))
        mutant = rtl.replace(".match_single(match_single)", ".match_single()")
        mutant = mutant.replace("\ngenerate\n", "\nassign match_single = 0;\ngenerate\n", 1)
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
                    self.assertIn("wrong CAM single match", result.stderr)

    def test_baseline_and_unchanged_performance(self):
        for suite in ("reference", "smoke"):
            with self.subTest(suite=suite):
                receipt = self.simulate(suite)
                self.assert_accepted(receipt)
                self.assertEqual((int(receipt["metrics"]["op_count"]), int(receipt["metrics"]["total_op_cycles"])),
                                 PERFORMANCE[suite])

    def test_combinational_search_rejected(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("CAM_COMB",))
            self.assert_rejected(receipt, "F02_exact_equality")

    def test_busy_and_initialization_bounds_accepted(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("CAM_BUSY=64", "CAM_INIT=1024"))
            self.assert_accepted(receipt)


if __name__ == "__main__":
    unittest.main()
