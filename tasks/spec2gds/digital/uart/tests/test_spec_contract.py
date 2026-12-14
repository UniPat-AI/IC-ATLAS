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

    def test_baseline_and_unchanged_performance(self):
        for bench, cycles, ops in (("reference_tb", 1288, 8), ("smoke_tb", 644, 4)):
            with self.subTest(bench=bench):
                self.require_pass(self.simulate(bench), cycles, ops)

    def test_continuously_ready_sink_receives_every_byte(self):
        changes = {"uart_rx.v": [("m_axis_tvalid_reg <= 1;", "m_axis_tvalid_reg <= !m_axis_tready;")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_failure(self.simulate(bench, changes), "F07_receive_back_to_back" if bench == "reference_tb" else None)

    def test_prescale_setup_on_both_serial_directions(self):
        observer = """module prescale_probe;
          time changed = 0;
          integer bad = 0;
          always @(reference_tb.prescale) begin
            if ($time > 0 && (reference_tb.tx_busy || reference_tb.rx_busy)) bad = bad + 1;
            changed = $time;
          end
          always @(negedge reference_tb.txd or negedge reference_tb.rxd) begin
            if (!reference_tb.rst && $time-changed < 80*reference_tb.prescale) bad = bad + 1;
          end
          final $display("PRESCALE_SETUP_BAD=%0d", bad);
        endmodule"""
        result = self.simulate("reference_tb", extra={"prescale_probe": observer})
        self.require_pass(result, 1288, 8)
        self.assertIn("PRESCALE_SETUP_BAD=0", result["output"])


if __name__ == "__main__":
    unittest.main()

