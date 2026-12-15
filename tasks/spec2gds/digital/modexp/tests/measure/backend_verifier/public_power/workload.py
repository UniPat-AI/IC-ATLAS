from public_sim import check

INPUTS = "reset_n calculate length:8 opa_data:32 opb_data:32 opm_data:32"
OUTPUTS = "ready opa_addr:8 opb_addr:8 opm_addr:8 result_we result_data:32 result_addr:8"


def run(dut, **kwargs):
    dut.step(4, reset_n=0)
    dut.step(reset_n=1)
    cases = [(1,9,7,19,1), (1,0x11112222,0x33334444,0xc0ffee01,0x0c8c43ba),
             (3,1,0x4000,(1<<89)-1,0x80)]
    elapsed = 0
    for n in [2,4]:
        m=(1<<(32*n-3))-17
        a,b=m//17+7,m//123+41
        cases.append((n,a,b,m,a*b*pow(1<<(32*n),-1,m)%m))
    dut.begin()
    for length,a,b,m,expected in cases:
        check(dut.read("ready"), "not ready for next product")
        # MSW at index zero. A sampled address supplies data in the following cycle.
        dut.step(0, length=length, calculate=1)
        writes = {}
        start = dut.cycles+1
        # i=0 drives the accepting edge. i=1 is the unconstrained
        # first falling edge. Observe through R046's last legal edge.
        for i in range(1_800_000 + 2):
            data = {}
            for port, operand in (("opa",a),("opb",b),("opm",m)):
                raw = dut.values[port+"_addr"].lower()
                addr = int(raw,2) if set(raw)<={"0","1"} else 255
                data[port+"_data"] = ((operand>>(32*(length-1-addr))) & 0xffffffff
                                     if addr<length else (0x76543210 ^ addr))
            if dut.read("result_we"):
                addr = dut.read("result_addr")
                check(addr<length, "out-of-range product write")
                writes[addr] = dut.read("result_data")
            if i >= 2 and dut.read("ready"):
                break
            check(i < 1_800_001, "Montgomery product exceeded R046")
            dut.step()
            dut.step(0, calculate=0, **data)
        check(dut.read("ready") and len(writes)==length, "missing Montgomery product")
        result = sum(writes[i] << (32*(length-1-i)) for i in range(length))
        check(result==expected, f"incorrect {length}-word Montgomery product")
        elapsed += dut.cycles-start
    return dict(work_unit="montgomery_product", total_op_cycles=elapsed, op_count=len(cases))
