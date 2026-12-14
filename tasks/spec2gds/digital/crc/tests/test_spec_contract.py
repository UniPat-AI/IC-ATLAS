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
PERFORMANCE = {"reference": (16, 16), "smoke": (9, 9)}
MODEL = r"""
`timescale 1ns/1ps
module lfsr_crc(input clk, input rst, input [7:0] data_in,
                input data_in_valid, output [31:0] crc_out);
  reg [31:0] accumulator;
  reg warmed;
  function [31:0] advance_crc(input [31:0] previous, input [7:0] octet);
    reg [31:0] partial;
    integer bit_index;
    begin
      partial = previous ^ octet;
      for (bit_index=0; bit_index<8; bit_index=bit_index+1)
        partial = (partial >> 1) ^ (partial[0] ? 32'hedb88320 : 32'b0);
      advance_crc = partial;
    end
  endfunction
  assign crc_out = accumulator ^ 32'hffffffff;
`ifdef CRC_ASYNC
  always @(posedge clk or posedge rst) begin
`else
  always @(posedge clk) begin
`endif
    if (rst) begin
      accumulator <= 32'hffffffff;
      warmed <= 0;
    end else begin
      warmed <= 1;
`ifdef CRC_WARMUP
      if (data_in_valid && warmed) accumulator <= advance_crc(accumulator, data_in);
`else
      if (data_in_valid) accumulator <= advance_crc(accumulator, data_in);
`endif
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

    def test_first_accepting_edge_is_required(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("CRC_WARMUP",))
            self.assert_rejected(receipt, "F14_reset_edges")

    def test_asynchronous_reset_rejected(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("CRC_ASYNC",))
            self.assert_rejected(receipt, "F14_reset_edges")

    def test_registered_model_accepted(self):
        for suite in ("reference", "smoke"):
            self.assert_accepted(self.simulate(suite, model=MODEL))


if __name__ == "__main__":
    unittest.main()
