from public_sim import check

INPUTS = "ui_in:8 uio_in:8 ena rst_n"
OUTPUTS = "uo_out:8 uio_out:8 uio_oe:8"


def run(dut, **kwargs):
    dut.step(4, rst_n=0, ena=1)
    dut.step(rst_n=1,ui_in=0,uio_in=0)
    dut.step(2)
    dut.begin()
    result = [[0]*3 for _ in range(15)]
    for group in range(30):
        codes = [(37*group+61*j+19)%243 for j in range(3)]
        acts = [(-110 + 73*j+19*group+128)%256-128 for j in range(3)]
        for code, a in zip(codes, acts):
            dut.step(rst_n=1, ui_in=code, uio_in=a%256)
        weights = [(0,1,-1)[c//(3**k)%3] for c in codes for k in (4,3,2,1,0)]
        for row, w in zip(result, weights):
            for j, a in enumerate(acts):
                row[j] += a*w
    dut.step(3, ui_in=0, uio_in=0)
    dut.step(ena=0)
    for row in result:
        for value in row:
            check(dut.read("uo_out") == (value>>8)%256 and dut.read("uio_out")==dut.read("uio_oe")==0,
                  "incorrect serialized matrix result or pad direction")
            dut.step(ena=1)
    return {}
