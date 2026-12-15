from public_sim import check
import json
from pathlib import Path
INPUTS="rst ena dstrb din:8 qnt_val:8"
OUTPUTS="qnt_cnt:6 size:4 rlen:4 amp:12 douten"


def run(dut, **kwargs):
    corpus=json.loads((Path(__file__).parent/'blocks.json').read_text())
    table=corpus['table']
    dut.step(5,rst=0,ena=1,qnt_val=table[0])
    dut.step(4,rst=1)
    divisor=table[0]
    expected=[]
    deadlines=[]
    tick=0
    def cycle(strobe=0,pixel=0,stall=False):
        nonlocal tick,divisor
        if stall:
            dut.step(ena=0)
        dut.step(0,ena=1,dstrb=strobe,din=pixel%256,qnt_val=divisor)
        previous=dut.values["qnt_cnt"]
        dut.step()
        divisor=table[int(previous,2)] if set(previous)<={"0","1"} else table[0]
        tick+=1
        if dut.read("douten"):
            actual=[dut.read(n) for n in ('rlen','size','amp')]
            check(expected and actual==expected.pop(0),"unexpected JPEG symbol")
            deadlines.pop(0)
        check(not deadlines or tick < deadlines[0], "JPEG symbol past enabled cycle 240")
    def send(block):
        expected.extend(block['symbols'])
        deadlines.extend([tick+1+240] * len(block['symbols']))
        cycle(1)
        for pixel in block['pixels']:
            cycle(pixel=pixel,stall=(tick%47==13))
    def drain():
        while expected:
            cycle()
    for block in corpus['warmup']:
        send(block)
    drain()
    dut.begin()
    for j,block in enumerate(corpus['measured']):
        send(block)
        if j in (3,7):
            for _ in range(12):
                cycle()
    drain()
