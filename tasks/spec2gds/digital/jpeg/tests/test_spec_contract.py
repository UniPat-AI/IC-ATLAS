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
PERFORMANCE = {"reference": (41, 6396), "smoke": (12, 1872)}
MODEL = r"""
`timescale 1ns/1ps
`ifndef JPEG_DELAY
`define JPEG_DELAY 0
`endif
module jpeg_encoder(input clk, ena, rst, dstrb, input [7:0] din, qnt_val,
                    output [5:0] qnt_cnt, output [3:0] size, rlen,
                    output [11:0] amp, output douten);
  wire [20:0] original;
  jpeg_baseline core(.clk(clk),.ena(ena),.rst(rst),.dstrb(dstrb),.din(din),
    .qnt_val(qnt_val),.qnt_cnt(qnt_cnt),.size(original[15:12]),
    .rlen(original[19:16]),.amp(original[11:0]),.douten(original[20]));
  generate if (`JPEG_DELAY==0) begin
    assign {douten,rlen,size,amp}=original;
  end else begin
    reg [20:0] delayed[0:`JPEG_DELAY-1];
    integer stage;
    always @(posedge clk or negedge rst) begin
      if (!rst) begin
        for (stage=0; stage<`JPEG_DELAY; stage=stage+1) delayed[stage]<=0;
      end else if (ena) begin
        delayed[0]<=original;
        for (stage=1; stage<`JPEG_DELAY; stage=stage+1) delayed[stage]<=delayed[stage-1];
      end
    end
    assign {douten,rlen,size,amp}=delayed[`JPEG_DELAY-1];
  end endgenerate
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

    def test_exact_latency_ceiling_accepted(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("JPEG_DELAY=84",), wrap=True)
            self.assert_accepted(receipt)
            self.assertEqual(int(receipt["metrics"]["total_op_cycles"]),
                             int(receipt["metrics"]["op_count"]) * 240)

    def test_overdue_blocks_rejected(self):
        for delay in (85, 100):
            for suite in ("reference", "smoke"):
                receipt = self.simulate(suite, model=MODEL, defines=("JPEG_DELAY=" + str(delay),),
                                        wrap=True, tag="_delay" + str(delay))
                self.assert_rejected(receipt, "F12_block_latency")


if __name__ == "__main__":
    unittest.main()
