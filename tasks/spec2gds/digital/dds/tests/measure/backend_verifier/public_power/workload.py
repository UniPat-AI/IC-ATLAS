import math
from collections import deque

from public_sim import check

INPUTS = "rst input_phase_tdata:32 input_phase_tvalid input_phase_step_tdata:32 input_phase_step_tvalid output_sample_tready"
OUTPUTS = "input_phase_tready input_phase_step_tready output_sample_i_tdata:16 output_sample_q_tdata:16 output_sample_tvalid"


def run(dut, **kwargs):
    dut.step(4,rst=1)
    phase = increment = 0
    delay = deque()
    expected = previous = None

    def tick(**pins):
        nonlocal phase, increment, expected, previous
        dut.step(**pins)
        ready = dut.drive["output_sample_tready"]
        check(dut.read("output_sample_tvalid") and dut.read("input_phase_step_tready")
              and dut.read("input_phase_tready") == ready, "DDS handshake mismatch")
        if ready:
            # Beat n consumes PHI[n-1]. R030 specifies the output for PHI[n-6].
            delay.append(phase >> 14)
            if len(delay) == 6:
                angle = math.tau * (delay.popleft() - 128) / (1 << 18)
                expected = tuple(int(f(angle) * 32767) for f in (math.cos, math.sin))
            phase = (dut.drive["input_phase_tdata"] if dut.drive["input_phase_tvalid"]
                     else (phase + increment) & 0xffffffff)
        if dut.drive["input_phase_step_tvalid"]:
            increment = dut.drive["input_phase_step_tdata"]
        if expected is not None:
            for channel, target in zip("iq", expected):
                raw = dut.read(f"output_sample_{channel}_tdata")
                actual = raw - 65536 if raw >= 32768 else raw
                check(abs(actual - target) <= 2, f"DDS {channel} sample mismatch")
            pair = (dut.read("output_sample_i_tdata"), dut.read("output_sample_q_tdata"))
            if not ready:
                check(pair == previous, "DDS sample changed while stalled")
            previous = pair

    for _ in range(3):
        tick(rst=0, output_sample_tready=1)
    tick(input_phase_tvalid=1, input_phase_tdata=0x200000,
         input_phase_step_tvalid=1, input_phase_step_tdata=0x1000000)
    for _ in range(12):
        tick(input_phase_tvalid=0, input_phase_step_tvalid=0)
    dut.begin()
    for step in (0x1000000, 0x03288fed, 0x1999999a):
        tick(input_phase_step_tvalid=1, input_phase_step_tdata=step)
        for i in range(128):
            tick(input_phase_step_tvalid=0, output_sample_tready=int(i % 31 != 7))
