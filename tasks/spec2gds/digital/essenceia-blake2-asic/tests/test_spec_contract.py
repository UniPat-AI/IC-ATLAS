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
            sources = {path.name: path.read_text() for path in (TASK / "solution/selected_reference/src").glob("*.v")}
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


    def test_baseline_and_performance_population(self):
        expected = {"reference": (8, 3009), "smoke": (3, 800)}
        for suite, (operations, cycles) in expected.items():
            with self.subTest(suite=suite):
                record = self.simulate(suite)
                self.assertTrue(record["parsed"]["passed"], record)
                self.assertEqual(record["metrics"]["op_count"], operations)
                self.assertEqual(record["metrics"]["total_op_cycles"], cycles)

    def backpressure(self, corrupt=False):
        def mutate(sources):
            count = 0
            for name in list(sources):
                sources[name], replacements = re.subn(r"\bmodule\s+tt_um_essen\b",
                                                      "module tt_um_essen_inner", sources[name])
                count += replacements
            self.assertEqual(count, 1)
            sources["wrapper.v"] = """
module tt_um_essen(input wire [7:0] ui_in, output wire [7:0] uo_out,
 input wire [7:0] uio_in, output wire [7:0] uio_out, output wire [7:0] uio_oe,
 input wire ena, clk, rst_n);
 reg [5:0] phase;
 wire [7:0] inner_status, inner_data, inner_control;
 wire block_byte = (uio_in[2:1] != 0);
 always @(posedge clk) if (!rst_n) phase<=0; else phase<=phase+1'b1;
 assign uio_out={inner_status[7:4],inner_status[3] & (phase==0),inner_status[2:0]};
 assign inner_control={uio_in[7:1],uio_in[0] & (!block_byte || uio_out[3])};
 assign uo_out=inner_data ^ CORRUPT;
 tt_um_essen_inner core(.ui_in(ui_in),.uo_out(inner_data),.uio_in(inner_control),
 .uio_out(inner_status),.uio_oe(uio_oe),.ena(ena),.clk(clk),.rst_n(rst_n));
endmodule
""".replace("CORRUPT", "8'h01" if corrupt else "8'h00")
        return mutate

    def test_legal_per_byte_backpressure(self):
        for suite in ("reference", "smoke"):
            with self.subTest(suite=suite):
                record = self.simulate(suite, "legal_backpressure_64", self.backpressure())
                self.assertTrue(record["parsed"]["passed"], record)
                self.assertEqual(record["metrics"]["pass_count"], record["metrics"]["total_count"])

    def test_bad_digest_scores_as_failure(self):
        for suite in ("reference", "smoke"):
            self.assert_rejected(suite, "bad_digest", self.backpressure(corrupt=True))


if __name__ == "__main__":
    unittest.main()

