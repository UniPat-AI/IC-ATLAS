import math
from public_sim import check

INPUTS = "reset req_msg:32 req_val resp_rdy"
OUTPUTS = "req_rdy resp_msg:16 resp_val"
def run(dut, **kwargs):
    dut.step(2, reset=1, resp_rdy=1)
    total = 0
    dut.step(reset=0)
    # Warm up one hardware transaction, then mix related ratios, coprimes and 16-bit pairs.
    pairs = [(144,89),(1080,1920),(1280,720),(44100,48000),(60000,1001),
             (252,105),(462,1071),(54000,36000),(376,0),(17,13),(65535,21845),
             (4181,6765),(46368,28657),(49151,65533),(54121,21881),
             (28114,9172),(13541,18944),(64881,12345),(679,8371),(43791,13827),
             (61440,53248),(512,1024),(42,42),(15360,65535),(2880,3840)]
    for j,(a,b) in enumerate(pairs):
        if j == 1:
            dut.begin()
        dut.step(0, reset=0, req_val=1, req_msg=(a << 16) | b)
        check(dut.read("req_rdy") == 1 and dut.read("resp_val") == 0, "request not accepted")
        dut.step()
        start = dut.cycles
        while not dut.read("resp_val"):
            check(not dut.read("req_rdy") and dut.cycles - start + 1 < 131072, "invalid busy interval")
            dut.step()
        check(not dut.read("req_rdy") and dut.read("resp_msg") == math.gcd(a,b), "incorrect response")
        dut.step()
        if j:
            total += dut.cycles - start
    check(dut.read("req_rdy") == 1 and dut.read("resp_val") == 0, "last response not retired")
    return dict(work_unit="gcd_transaction", op_count=len(pairs)-1, total_op_cycles=total)
