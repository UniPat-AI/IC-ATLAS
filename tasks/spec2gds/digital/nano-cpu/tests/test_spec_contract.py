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
            top = "tb"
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


    def test_stop_at_and_after_deadline(self):
        # Keep the real computation and hold the visible non-STOP state
        # until the last legal edge, then for one extra cycle.
        def delayed_stop(limit):
            def mutate(sources):
                replace_once(sources, "Nano_cpu4Mc_120.v", "assign state = state_reg;", """
   integer age;
   always @(posedge clk)
     if (reset) age <= 0;
     else if (run) age <= 1;
     else if (age != 0) age <= age + 1;
   assign state = (age > 0 && age < %d && state_reg == 0) ? 8'h01 : state_reg;
""" % limit)
            return mutate
        result = self.simulate("smoke", "deadline", delayed_stop(6400))
        self.assertTrue(result["parsed"]["passed"], result)
        self.assertEqual(result["metrics"]["total_op_cycles"], 6400)
        self.assert_rejected("smoke", "late", delayed_stop(6401))
        for suite in ("reference", "smoke"):
            def never_started(sources):
                replace_once(sources, "Nano_cpu4Mc_120.v", "assign state = state_reg;", "assign state = 0;")
            self.assert_rejected(suite, "never_started", never_started)

    def test_baseline_and_performance_population(self):
        for suite, operations, cycles in (("reference", 4, 78), ("smoke", 1, 17)):
            record = self.simulate(suite)
            self.assertTrue(record["parsed"]["passed"], record)
            self.assertEqual(record["metrics"]["op_count"], operations)
            self.assertEqual(record["metrics"]["total_op_cycles"], cycles)

    def test_control_and_interrupt_mutants(self):
        filename = "Nano_cpu4Mc_120.v"
        for variant in ("no_interrupts", "no_call", "bad_reti_result", "bad_flags", "no_jz16"):
            def mutate(sources):
                if variant == "no_interrupts":
                    self.assertEqual(sources[filename].count("(int0 | int1 | int2)"), 2)
                    sources[filename] = sources[filename].replace("(int0 | int1 | int2)", "(1'b0)")
                elif variant == "no_call":
                    sources[filename], count = re.subn(r"(call_code\s*=\s*)8'h12",
                                                       r"\g<1>8'hfe", sources[filename])
                    self.assertEqual(count, 1)
                elif variant == "bad_reti_result":
                    sources[filename], count = re.subn(r"R_next\s*=\s*\{H_reg, L_reg, sin\};",
                                                       "R_next = 0;", sources[filename])
                    self.assertEqual(count, 1)
                elif variant == "bad_flags":
                    replace_once(sources, filename, "assign flags = F_reg;", "assign flags = 0;")
                else:
                    sources[filename], count = re.subn(r"(jz16_code\s*=\s*)8'h02",
                                                       r"\g<1>8'hfe", sources[filename])
                    self.assertEqual(count, 1)
            with self.subTest(variant=variant):
                self.assert_rejected("reference", variant, mutate)

    def test_legal_multicycle_instruction_implementation(self):
        def mutate(sources):
            filename = "Nano_cpu4Mc_120.v"
            source = sources[filename]
            source, declarations = re.subn(r"(?m)^(\s*)localparam\b", r"\g<1>reg [5:0] spec_delay_count;\n\g<1>localparam",source,count=1)
            self.assertEqual(declarations,1)
            source, replacements = re.subn(r"state_next\s*=\s*fetch_decode;", "state_next = 8'hf0;", source)
            self.assertGreater(replacements, 20)
            source = source.replace("case (state_reg)", """case (state_reg)
              8'hf0: if (spec_delay_count==63) state_next=fetch_decode;
                     else state_next=8'hf0;""", 1)
            source = source.replace("endmodule", """
always @(posedge clk or posedge reset)
  if (reset) spec_delay_count<=0;
  else if (state_reg==8'hf0) spec_delay_count<=spec_delay_count+1'b1;
  else spec_delay_count<=0;
endmodule""", 1)
            sources[filename]=source
        for suite in ("reference", "smoke"):
            record=self.simulate(suite,"legal_multicycle_64",mutate)
            self.assertTrue(record["parsed"]["passed"],record)
            self.assertGreater(record["metrics"]["total_op_cycles"],200)


if __name__ == "__main__":
    unittest.main()

