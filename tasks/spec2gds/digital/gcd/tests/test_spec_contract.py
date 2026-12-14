import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure.backend_verifier import checkpoint_checks, private_regression

PACKAGE = Path(__file__).resolve().parents[1]
PERFORMANCE = {"reference": (107, 80003), "smoke": (16, 4236)}
MODEL = r"""
`timescale 1ns/1ps
`ifndef GCD_LATENCY
`define GCD_LATENCY 1
`endif
module gcd(input clk, input reset, input [31:0] req_msg,
           input req_val, output req_rdy, output reg [15:0] resp_msg,
           input resp_rdy, output reg resp_val);
  reg occupied;
  integer remaining;
`ifdef GCD_BAD_READY
  assign req_rdy = 1'b1;
`else
  assign req_rdy = !occupied;
`endif
  function [15:0] compute_gcd(input [15:0] left, input [15:0] right);
    reg [15:0] dividend, divisor, remainder;
    integer iteration;
    begin
      dividend = left;
      divisor = right;
      for (iteration=0; iteration<32; iteration=iteration+1)
        if (divisor != 0) begin
          remainder = dividend % divisor;
          dividend = divisor;
          divisor = remainder;
        end
      compute_gcd = dividend;
    end
  endfunction
  always @(posedge clk) begin
    if (reset) begin
      occupied <= 0;
      resp_val <= 0;
      remaining <= 0;
    end else if (!occupied && req_val) begin
      occupied <= 1;
      resp_msg <= compute_gcd(req_msg[31:16], req_msg[15:0]);
      remaining <= `GCD_LATENCY-1;
      resp_val <= (`GCD_LATENCY == 1);
    end else if (occupied && !resp_val) begin
      remaining <= remaining-1;
      if (remaining == 1) resp_val <= 1;
    end else if (resp_val && resp_rdy) begin
      occupied <= 0;
      resp_val <= 0;
    end
  end
endmodule
"""


class SpecContractTests(unittest.TestCase):
    def simulate(self, suite, *, model=None, defines=(), wrap=False, tag=""):
        if not shutil.which("iverilog") or not shutil.which("vvp"):
            self.skipTest("host Icarus is required")
        with tempfile.TemporaryDirectory(prefix="spec-contract-") as directory:
            temporary = Path(directory)
            timescale = temporary / "timescale.v"
            timescale.write_text("`timescale 1ns/1ps\n")
            source_root = PACKAGE / "solution/reference_src"
            sources = sorted(source_root.glob("*.v")) if model is None or wrap else []
            if wrap:
                original = source_root / "jpeg_encoder.v"
                renamed = temporary / "jpeg_baseline.v"
                text = original.read_text()
                changed, count = re.subn(r"\bmodule jpeg_encoder\(", "module jpeg_baseline(", text)
                self.assertEqual(count, 1)
                renamed.write_text(changed)
                sources = [source for source in sources if source != original] + [renamed]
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

    def test_baseline_and_unchanged_performance(self):
        for suite in ("reference", "smoke"):
            with self.subTest(suite=suite):
                receipt = self.simulate(suite)
                self.assert_accepted(receipt)
                self.assertEqual((int(receipt["metrics"]["op_count"]), int(receipt["metrics"]["total_op_cycles"])),
                                 PERFORMANCE[suite])

    def test_busy_ready_rejected(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("GCD_BAD_READY",))
            self.assert_rejected(receipt, "F12_request_exclusion")

    def test_maximum_legal_latency_accepted(self):
        for suite, operations in (("reference", 107), ("smoke", 16)):
            receipt = self.simulate(suite, model=MODEL, defines=("GCD_LATENCY=131072",))
            self.assert_accepted(receipt)
            self.assertEqual(int(receipt["metrics"]["op_count"]), operations)
            self.assertEqual(int(receipt["metrics"]["total_op_cycles"]), operations * 131072)


if __name__ == "__main__":
    unittest.main()
