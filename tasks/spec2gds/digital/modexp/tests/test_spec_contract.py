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
PERFORMANCE = {"reference": (28, 58992), "smoke": (5, 2397)}
MODEL = r"""
`timescale 1ns/1ps
`ifndef MONT_DELAY
`define MONT_DELAY 0
`endif
module montprod(input clk, input reset_n, input calculate, output ready,
  input [7:0] length, output reg [7:0] opa_addr, input [31:0] opa_data,
  output [7:0] opb_addr, input [31:0] opb_data,
  output [7:0] opm_addr, input [31:0] opm_data,
  output reg [7:0] result_addr, output reg [31:0] result_data,
  output reg result_we);
  reg ready_internal;
  reg [511:0] operand_a, operand_b, modulus, partial, width_mask;
  reg [511:0] next_partial;
  integer state, word_index, bit_index, age;
  assign opb_addr = opa_addr;
  assign opm_addr = opa_addr;
`ifdef MONT_ZERO_READY
  assign ready = ready_internal && length != 0;
`else
  assign ready = ready_internal;
`endif
  always @(posedge clk) begin
    if (!reset_n) begin
      state <= 0;
      ready_internal <= 0;
      result_we <= 0;
      opa_addr <= 0;
      result_addr <= 0;
      result_data <= 0;
      age <= 0;
    end else begin
      age <= age+1;
      case (state)
        0: begin
          ready_internal <= 1;
          if (calculate && ready_internal) begin
            ready_internal <= 0;
            state <= 1;
            age <= 0;
            word_index <= 0;
            opa_addr <= 0;
            operand_a <= 0;
            operand_b <= 0;
            modulus <= 0;
            partial <= 0;
            bit_index <= 0;
            width_mask <= {512{1'b1}} >> (512-32*length);
          end
        end
        1: state <= 2;
        2: begin
          operand_a <= (operand_a << 32) | opa_data;
          operand_b <= (operand_b << 32) | opb_data;
          modulus <= (modulus << 32) | opm_data;
          if (word_index == length-1) state <= 3;
          else begin
            word_index <= word_index+1;
            opa_addr <= opa_addr+1;
            state <= 1;
          end
        end
        3: begin
          next_partial = partial + (operand_b[bit_index] ? operand_a : 512'b0);
          if (next_partial[0]) next_partial = next_partial+modulus;
          partial <= (next_partial & width_mask) >> 1;
          if (bit_index == 32*length-1) begin
            state <= 4;
            word_index <= 0;
          end else bit_index <= bit_index+1;
        end
        4: if (age >= `MONT_DELAY) begin
          result_we <= 1;
          result_addr <= word_index;
          result_data <= partial[32*(length-1-word_index) +: 32];
          if (word_index == length-1) state <= 5;
          else word_index <= word_index+1;
        end
        5: begin
          result_we <= 0;
          ready_internal <= 1;
          state <= 0;
        end
      endcase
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

    def test_zero_length_behavior_is_not_constrained(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("MONT_ZERO_READY",))
            self.assert_accepted(receipt)

    def test_former_smoke_watchdog_false_rejection(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("MONT_DELAY=50000",))
            self.assert_accepted(receipt)

    def test_maximum_legal_latency_accepted(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("MONT_DELAY=1799983",))
            self.assert_accepted(receipt)
            self.assertEqual(int(receipt["metrics"]["op_count"]), 28 if suite == "reference" else 5)


if __name__ == "__main__":
    unittest.main()
