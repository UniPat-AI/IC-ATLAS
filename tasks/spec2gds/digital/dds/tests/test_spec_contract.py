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
PERFORMANCE = {"reference": (256, 256), "smoke": (256, 256)}
MODEL = r"""
`timescale 1ns/1ps
module sine_dds(input clk, input rst, input [31:0] input_phase_tdata,
  input input_phase_tvalid, output input_phase_tready,
  input [31:0] input_phase_step_tdata, input input_phase_step_tvalid,
  output input_phase_step_tready, output [15:0] output_sample_i_tdata,
  output [15:0] output_sample_q_tdata, output output_sample_tvalid,
  input output_sample_tready);
  reg [31:0] phase, increment, history [0:5];
  reg [15:0] cosine_value, sine_value;
  wire [31:0] next_phase = input_phase_tvalid ? input_phase_tdata : phase+increment;
  integer beat_count, stage;
  real angle;
  assign input_phase_tready = output_sample_tready;
  assign input_phase_step_tready = 1;
  assign output_sample_tvalid = 1;
`ifdef DDS_STARTUP_COMB
  assign output_sample_i_tdata = (beat_count < 6) ?
      (cosine_value ^ input_phase_tdata[15:0]) : cosine_value;
`else
  assign output_sample_i_tdata = cosine_value;
`endif
  assign output_sample_q_tdata = sine_value;
  always @(posedge clk) begin
    if (rst) begin
      phase <= 0;
      increment <= 0;
      beat_count <= 0;
      cosine_value <= 0;
      sine_value <= 0;
      for (stage=0; stage<6; stage=stage+1) history[stage] <= 0;
    end else begin
      if (input_phase_step_tvalid) increment <= input_phase_step_tdata;
      if (output_sample_tready) begin
        angle = 6.283185307179586476925286766559 *
            ($signed({1'b0, history[5][31:14]})-128) / 262144.0;
        cosine_value <= $rtoi($cos(angle)*32767.0);
        sine_value <= $rtoi($sin(angle)*32767.0);
        beat_count <= beat_count+1;
        phase <= next_phase;
        history[0] <= next_phase;
        for (stage=1; stage<6; stage=stage+1) history[stage] <= history[stage-1];
      end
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

    def test_power_rejects_changing_but_incorrect_tone(self):
        root = Path(__file__).resolve().parents[1]
        runner = root / "tests/measure/backend_verifier/public_power/run.py"
        rtl = "\n".join(p.read_text() for p in sorted((root / "solution/reference_src").glob("*.v")))
        mutant = rtl.replace("assign output_sample_i_tdata = sample_i_reg;",
                             "assign output_sample_i_tdata = sample_i_reg ^ 16'h8000;")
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
                    self.assertIn("DDS i sample mismatch", result.stderr)

    def test_baseline_and_unchanged_performance(self):
        for suite in ("reference", "smoke"):
            with self.subTest(suite=suite):
                receipt = self.simulate(suite)
                self.assert_accepted(receipt)
                self.assertEqual((int(receipt["metrics"]["op_count"]), int(receipt["metrics"]["total_op_cycles"])),
                                 PERFORMANCE[suite])

    def test_startup_combinational_output_rejected(self):
        for suite in ("reference", "smoke"):
            receipt = self.simulate(suite, model=MODEL, defines=("DDS_STARTUP_COMB",))
            self.assert_rejected(receipt, "F03_rising_edge")

    def test_unconstrained_startup_values_accepted(self):
        for suite in ("reference", "smoke"):
            self.assert_accepted(self.simulate(suite, model=MODEL))


if __name__ == "__main__":
    unittest.main()
