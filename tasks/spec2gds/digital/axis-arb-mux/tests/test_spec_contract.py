import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from measure.backend_verifier import checkpoint_checks, private_regression, verify

PACKAGE = Path(__file__).resolve().parents[1]
MEASURE = PACKAGE / "tests/measure"

BUFFERED_WRAPPER = r"""
module axis_arb_mux #(
    parameter S_COUNT=4, DATA_WIDTH=8, KEEP_ENABLE=(DATA_WIDTH>8),
    KEEP_WIDTH=((DATA_WIDTH+7)/8), ID_ENABLE=0, S_ID_WIDTH=8,
    M_ID_WIDTH=S_ID_WIDTH+$clog2(S_COUNT), DEST_ENABLE=0, DEST_WIDTH=8,
    USER_ENABLE=1, USER_WIDTH=1, LAST_ENABLE=1, UPDATE_TID=0,
    ARB_TYPE_ROUND_ROBIN=0, ARB_LSB_HIGH_PRIORITY=1
)(
    input wire clk, rst,
    input wire [S_COUNT*DATA_WIDTH-1:0] s_axis_tdata,
    input wire [S_COUNT*KEEP_WIDTH-1:0] s_axis_tkeep,
    input wire [S_COUNT-1:0] s_axis_tvalid,
    output wire [S_COUNT-1:0] s_axis_tready,
    input wire [S_COUNT-1:0] s_axis_tlast,
    input wire [S_COUNT*S_ID_WIDTH-1:0] s_axis_tid,
    input wire [S_COUNT*DEST_WIDTH-1:0] s_axis_tdest,
    input wire [S_COUNT*USER_WIDTH-1:0] s_axis_tuser,
    output wire [DATA_WIDTH-1:0] m_axis_tdata,
    output wire [KEEP_WIDTH-1:0] m_axis_tkeep,
    output wire m_axis_tvalid,
    input wire m_axis_tready,
    output wire m_axis_tlast,
    output wire [M_ID_WIDTH-1:0] m_axis_tid,
    output wire [DEST_WIDTH-1:0] m_axis_tdest,
    output wire [USER_WIDTH-1:0] m_axis_tuser
);
    wire [S_COUNT*DATA_WIDTH-1:0] queued_data;
    wire [S_COUNT*USER_WIDTH-1:0] queued_user;
    wire [S_COUNT-1:0] queued_valid, queued_ready, queued_last;
    genvar port_index;
    generate for (port_index=0; port_index<S_COUNT; port_index=port_index+1) begin : queues
        reg [DATA_WIDTH+USER_WIDTH:0] payload [0:31];
        reg [4:0] read_pointer, write_pointer;
        reg [5:0] occupancy;
        wire push = s_axis_tvalid[port_index] && s_axis_tready[port_index];
        wire pop = queued_valid[port_index] && queued_ready[port_index];
        assign s_axis_tready[port_index] = occupancy < 32;
        assign queued_valid[port_index] = occupancy != 0;
        assign {queued_last[port_index], queued_user[port_index*USER_WIDTH +: USER_WIDTH],
                queued_data[port_index*DATA_WIDTH +: DATA_WIDTH]} = payload[read_pointer];
        always @(posedge clk) begin
            if (rst) begin
                read_pointer <= 0;
                write_pointer <= 0;
                occupancy <= 0;
            end else begin
                if (push) begin
                    payload[write_pointer] <= {s_axis_tlast[port_index],
                        s_axis_tuser[port_index*USER_WIDTH +: USER_WIDTH],
                        s_axis_tdata[port_index*DATA_WIDTH +: DATA_WIDTH]};
                    write_pointer <= write_pointer + 1'b1;
                end
                if (pop) read_pointer <= read_pointer + 1'b1;
                case ({push,pop})
                    2'b10: occupancy <= occupancy + 1'b1;
                    2'b01: occupancy <= occupancy - 1'b1;
                    default: occupancy <= occupancy;
                endcase
            end
        end
    end endgenerate
    axis_buffered_core core (
        .clk(clk), .rst(rst),
        .s_axis_tdata(queued_data), .s_axis_tkeep({S_COUNT{1'b1}}),
        .s_axis_tvalid(queued_valid), .s_axis_tready(queued_ready),
        .s_axis_tlast(queued_last), .s_axis_tuser(queued_user),
        .s_axis_tid({S_COUNT*S_ID_WIDTH{1'b0}}), .s_axis_tdest({S_COUNT*DEST_WIDTH{1'b0}}),
        .m_axis_tdata(m_axis_tdata), .m_axis_tkeep(m_axis_tkeep),
        .m_axis_tvalid(m_axis_tvalid), .m_axis_tready(m_axis_tready),
        .m_axis_tlast(m_axis_tlast), .m_axis_tuser(m_axis_tuser),
        .m_axis_tid(m_axis_tid), .m_axis_tdest(m_axis_tdest)
    );
endmodule
"""


BYPASS_WRAPPER = BUFFERED_WRAPPER.split("    wire [S_COUNT*DATA_WIDTH-1:0] queued_data;")[0] + """
    assign s_axis_tready = {S_COUNT{m_axis_tready}};
    assign m_axis_tdata = s_axis_tdata[7:0];
    assign m_axis_tvalid = s_axis_tvalid[0];
    assign m_axis_tlast = s_axis_tlast[0];
    assign m_axis_tuser = s_axis_tuser[0];
    assign m_axis_tkeep = 1;
    assign m_axis_tid = 0;
    assign m_axis_tdest = 0;
endmodule
"""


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
                if name != "axis_buffer_wrapper":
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

    def test_power_rejects_combinational_output(self):
        root = Path(__file__).resolve().parents[1]
        runner = root / "tests/measure/backend_verifier/public_power/run.py"
        rtl = "\n".join(p.read_text() for p in sorted((root / "solution/reference_src").glob("*.v")))
        mutant = BYPASS_WRAPPER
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
                    self.assertIn("output beat precedes input acceptance", result.stderr)

    def test_same_cycle_forwarding_breaks_rl2(self):
        # A purely combinational lane has no previously accepted output beat.
        changes = {"axis_arb_mux.v": [("module axis_arb_mux #", "module axis_buffered_core #")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                result = self.simulate(bench, changes, {"axis_buffer_wrapper": BYPASS_WRAPPER})
                self.require_failure(result)
                self.assertIn("R-L2: first beat", result["output"])
                self.assertIn("R-L2: payload beat", result["output"])

    def test_baseline_and_unchanged_performance(self):
        for bench, cycles, ops in (("reference_tb", 170, 25), ("smoke_tb", 90, 17)):
            with self.subTest(bench=bench):
                self.require_pass(self.simulate(bench), cycles, ops)

    def test_keep_is_stable_until_delivery(self):
        changes = {"axis_arb_mux.v": [("assign m_axis_tkeep  = KEEP_ENABLE ? m_axis_tkeep_reg : {KEEP_WIDTH{1'b1}};",
                                      "assign m_axis_tkeep = KEEP_ENABLE ? m_axis_tkeep_reg : {KEEP_WIDTH{m_axis_tready}};")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_failure(self.simulate(bench, changes), "F10_idle_protocol" if bench == "reference_tb" else None)

    def test_wrong_priority_is_not_a_legal_permutation(self):
        changes = {"axis_arb_mux.v": [(".ARB_TYPE_ROUND_ROBIN(ARB_TYPE_ROUND_ROBIN)", ".ARB_TYPE_ROUND_ROBIN(1)")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                self.require_failure(self.simulate(bench, changes), "F07_priority" if bench == "reference_tb" else None)

    def test_timed_frame_cannot_bubble(self):
        # Withhold the next valid beat and backpressure the upstream core
        # for exactly one edge. The payload sequence itself stays intact.
        changes = {"axis_arb_mux.v": [
            ("assign m_axis_tvalid = m_axis_tvalid_reg;", """
reg bubble;
always @(posedge clk)
    if (rst) bubble <= 0;
    else bubble <= m_axis_tvalid && m_axis_tready && !m_axis_tlast;
wire accept_output = m_axis_tready && !bubble;
assign m_axis_tvalid = m_axis_tvalid_reg && !bubble;"""),
            ("= m_axis_tready ||", "= accept_output ||"),
            ("temp_m_axis_tvalid_reg && m_axis_tready;", "temp_m_axis_tvalid_reg && accept_output;"),
            ("m_axis_tvalid_reg && !m_axis_tready)", "m_axis_tvalid_reg && !accept_output)"),
            ("temp_m_axis_tvalid_reg <= !m_axis_tready &&", "temp_m_axis_tvalid_reg <= !accept_output &&")]}
        for bench in ("reference_tb", "smoke_tb"):
            with self.subTest(bench=bench):
                result = self.simulate(bench, changes)
                self.require_failure(result)
                self.assertIn("R-L3: bubble", result["output"])

    def test_buffered_inputs_obey_actual_handover_windows(self):
        changes = {"axis_arb_mux.v": [("module axis_arb_mux #", "module axis_buffered_core #")]}
        wrapper = BUFFERED_WRAPPER
        for bench, cycles, ops in (("reference_tb", 195, 25), ("smoke_tb", 107, 17)):
            with self.subTest(bench=bench):
                self.require_pass(self.simulate(bench, changes, {"axis_buffer_wrapper": wrapper}), cycles, ops)


if __name__ == "__main__":
    unittest.main()

