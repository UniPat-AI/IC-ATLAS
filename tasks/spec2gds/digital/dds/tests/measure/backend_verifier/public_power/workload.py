from public_sim import check

INPUTS = "rst input_phase_tdata:32 input_phase_tvalid input_phase_step_tdata:32 input_phase_step_tvalid output_sample_tready"
OUTPUTS = "input_phase_tready input_phase_step_tready output_sample_i_tdata:16 output_sample_q_tdata:16 output_sample_tvalid"


def run(dut, **kwargs):
    dut.step(4,rst=1)
    dut.step(3,rst=0,output_sample_tready=1)
    dut.step(input_phase_tvalid=1,input_phase_tdata=0x200000,input_phase_step_tvalid=1,input_phase_step_tdata=0x1000000)
    dut.step(12,input_phase_tvalid=0,input_phase_step_tvalid=0)
    dut.begin()
    for step in (0x1000000,0x03288fed,0x1999999a):
        dut.step(input_phase_step_tvalid=1,input_phase_step_tdata=step)
        samples=set()
        for i in range(128):
            ready=int(i%31!=7)
            dut.step(input_phase_step_tvalid=0,output_sample_tready=ready)
            if ready and dut.read("output_sample_tvalid"):
                samples.add((dut.read("output_sample_i_tdata"),dut.read("output_sample_q_tdata")))
        check(len(samples)>8,"oscillator did not produce a changing tone")
