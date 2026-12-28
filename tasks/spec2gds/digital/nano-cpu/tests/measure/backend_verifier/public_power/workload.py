from public_sim import check

INPUTS = "reset run code:8 din:16 sin:16 io_i:8 int0 int1 int2"
OUTPUTS = "state:8 code_add:12 r_out:32"


def run(dut, **kwargs):
    program = bytearray([0x3b,0x2a,0xef])
    expected=0x2aef
    for i in range(12):
        b=(7919*i+47)%65536
        program.extend([0x3c,b>>8,b%256,(0x5e,0x5b,0x69)[i%3],0x24])
        a=expected%65536
        expected=(a*b,a+b,a^b)[i%3]
    program.append(0xff)
    dut.step(4, reset=1)
    dut.step(reset=0)
    dut.begin()
    dut.step(run=1, code=program[0])
    start = dut.cycles-1
    dut.step(0, run=0)
    # Startup consumes the same R024 budget as instruction execution.
    while dut.read("state") == 0:
        dut.step(code=program[0])
    while dut.read("state") != 0:
        pc = dut.read("code_add")
        dut.step(code=program[pc] if pc<len(program) else 0xff)
    check(dut.read("r_out")==expected, "incorrect result after STOP")
    return dict(work_unit="program", total_op_cycles=dut.cycles-start, op_count=1)
