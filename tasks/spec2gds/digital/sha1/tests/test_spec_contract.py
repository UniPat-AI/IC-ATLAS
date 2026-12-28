import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

TASK = Path(__file__).resolve().parents[1]
MEASURE = TASK / "tests/measure"
PARSER = """
import json,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import verify,private_regression
policy=json.loads(Path(sys.argv[2]).read_text())
text=Path(sys.argv[3]).read_text()
result=(verify.functional_result(text,int(sys.argv[4]),policy) if sys.argv[5]=='reference'
        else private_regression.parse(text,int(sys.argv[4]),False,policy))
print(json.dumps(result))
"""


def replace_once(sources, filename, before, after):
    assert sources[filename].count(before) == 1, (filename, before)
    sources[filename] = sources[filename].replace(before, after)


class SpecContractTests(unittest.TestCase):
    maxDiff = None

    def simulate(self, suite, variant="baseline", mutate=None):
        with tempfile.TemporaryDirectory(prefix="spec_contract_") as temporary:
            directory = Path(temporary)
            sources = {path.name: path.read_text() for path in (TASK / "solution/reference_src").glob("*.v")}
            if mutate is not None:
                mutate(sources)
            for name, content in sources.items():
                (directory / name).write_text(content)
            source_paths = sorted(directory.glob("*.v"), key=lambda path: (path.name != "config.v", path.name))
            top = suite + "_tb"
            command = ["iverilog", "-g2012", "-s", top, "-o", str(directory / "sim.vvp")]
            command += list(map(str, source_paths)) + [str(MEASURE / (suite + "_tb.v"))]
            compile_result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(compile_result.returncode, 0, compile_result.stderr)
            result = subprocess.run(["vvp", str(directory / "sim.vvp")],
                                    capture_output=True, text=True, timeout=90)
            raw = directory / "simulation.stdout"
            raw.write_text(result.stdout)
            parse_result = subprocess.run(
                [sys.executable, "-B", "-c", PARSER, str(MEASURE / "backend_verifier"),
                 str(MEASURE / "grading_checks.json"), str(raw), str(result.returncode), suite],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(parse_result.returncode, 0, parse_result.stderr)
            record = dict(returncode=result.returncode, parsed=json.loads(parse_result.stdout),
                          metrics={name: int(value) for name, value in
                                   re.findall(r"IC_ATLAS_METRIC=(\w+)=(\d+)", result.stdout)},
                          testbench_sha256=hashlib.sha256((MEASURE / (suite + "_tb.v")).read_bytes()).hexdigest(),
                          sources={name: hashlib.sha256(content.encode()).hexdigest()
                                   for name, content in sources.items()})
            logs = os.environ.get("SPEC_CONTRACT_LOG_DIR")
            if logs:
                output = Path(logs) / TASK.name / (suite + "_" + variant)
                output.mkdir(parents=True, exist_ok=True)
                (output / "simulation.stdout").write_text(result.stdout)
                (output / "simulation.stderr").write_text(result.stderr)
                (output / "compile.stderr").write_text(compile_result.stderr)
                (output / "result.json").write_text(json.dumps(record, indent=2) + "\n")
                if mutate:
                    for name, content in sources.items():
                        (output / name).write_text(content)
            return record

    def assert_rejected(self, suite, variant, mutate):
        record = self.simulate(suite, variant, mutate)
        self.assertFalse(record["parsed"]["passed"], record)
        self.assertLess(record["metrics"]["pass_count"], record["metrics"]["total_count"])
        if suite == "reference":
            groups=record["parsed"].get("functional_groups", record["parsed"])["groups"]
            self.assertTrue(any(group["state"] == "FAIL" for group in groups), record)


    def test_power_rejects_stuck_ready(self):
        root = Path(__file__).resolve().parents[1]
        runner = root / "tests/measure/backend_verifier/public_power/run.py"
        rtl = "\n".join(p.read_text() for p in sorted((root / "solution/reference_src").glob("*.v")))
        mutant = rtl.replace("{30'h0, digest_valid_reg, ready_reg}", "{30'h0, digest_valid_reg, 1'b1}")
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
                    self.assertIn("missing SHA-1 busy phase", result.stderr)

    def test_digest_without_ready_transition_is_rejected(self):
        def stuck_ready(sources):
            replace_once(sources, "sha1.v", "{30'h0, digest_valid_reg, ready_reg}",
                         "{30'h0, digest_valid_reg, 1'b1}")
        for suite in ("reference", "smoke"):
            with self.subTest(suite=suite):
                self.assert_rejected(suite, "ready_high", stuck_ready)

    def test_baseline_and_performance_population(self):
        expected = {"reference": (8, 664), "smoke": (2, 166)}
        for suite, (operations, cycles) in expected.items():
            with self.subTest(suite=suite):
                record = self.simulate(suite)
                self.assertTrue(record["parsed"]["passed"], record)
                self.assertEqual(record["metrics"]["op_count"], operations)
                self.assertEqual(record["metrics"]["total_op_cycles"], cycles)

    def test_error_bus_mutants_score_as_failures(self):
        for literal in ("1'b0", "1'b1"):
            def mutate(sources):
                replace_once(sources, "sha1.v", "assign error     = tmp_error;",
                             "assign error     = " + literal + ";")
            for suite in ("reference", "smoke"):
                with self.subTest(literal=literal, suite=suite):
                    self.assert_rejected(suite, "error_" + literal[-1], mutate)


if __name__ == "__main__":
    unittest.main()

