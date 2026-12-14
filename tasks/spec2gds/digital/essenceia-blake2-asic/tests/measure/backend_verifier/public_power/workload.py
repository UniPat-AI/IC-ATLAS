import hashlib
from public_sim import check

INPUTS = "ui_in:8 uio_in:8 ena rst_n"
OUTPUTS = "uo_out:8 uio_out:8"


def run(dut, **kwargs):
    dut.step(4, rst_n=0, ena=1)
    dut.step(2, rst_n=1)
    dut.begin()
    message = bytes((i*37+57)%256 for i in range(100))
    length = 32
    start = dut.cycles
    for value in bytes([0,length])+len(message).to_bytes(8,"little"):
        dut.step(ui_in=value, uio_in=1)
    for i, value in enumerate(message.ljust(128, b"\0")):
        dut.step(0, uio_in=0)
        dut.wait("uio_out", 8, mask=8)
        cmd = 1 if i == 0 else 3 if i == len(message)-1 else 2
        dut.step(ui_in=value, uio_in=1|(cmd<<1))
    dut.step(0, uio_in=0)
    dut.wait("uio_out", 128, mask=128)
    for byte in hashlib.blake2s(message,digest_size=length).digest():
        dut.step()
        check(dut.read("uio_out",128) and dut.read("uo_out")==byte, "incorrect BLAKE2s digest stream")
    return dict(work_unit="message", total_op_cycles=dut.cycles-start+1, op_count=1)
