from public_sim import check

INPUTS = "rst_n addr:24 rd din:4"
OUTPUTS = "done line:128 ce_n sck"


def run(dut, **kwargs):
    dut.step(8, rst_n=0)
    dut.step(4, rst_n=1)
    for address, nibble, limit in ((0x012340, 0xa, 12000),(0xa98640, 0x5, 96)):
        check(dut.read("done")==0 and dut.read("ce_n")==1, "flash interface not idle")
        dut.step(addr=address, din=nibble, rd=1)
        start = dut.cycles
        dut.step(0, rd=0)
        dut.wait("done", 1, limit=limit)
        dut.wait("done", 0, limit=2)
        check(dut.cycles-start<=limit and dut.read("line")==int(f"{nibble:x}"*32,16),
              "QSPI fetch returned an incorrect line or exceeded its bound")
    dut.begin()
    for i in range(16):
        address=(0x80240+i*16 if i%4!=3 else 0x20000+(i*0x3240)%0x50000)
        data=bytes(((address+k)*0x4f ^ (address+k)>>8)&255 for k in range(16))
        nibbles=[v for b in data for v in (b>>4,b&15)]
        dut.step(rd=1,addr=address,din=0)
        periods=0
        done=0
        for tick in range(97):  # R081 includes the edge where done falls.
            if dut.read("done"):
                done+=1
                check(done<=2,"long QSPI done pulse")
            elif done:
                break
            check(tick<96,"QSPI done did not fall by edge 96")
            if dut.read("sck"):
                periods+=1
            value=nibbles[periods-13] if 13<=periods<=44 else 0
            dut.step(rd=0,din=value)
        check(done and periods==44 and dut.read("line")==int.from_bytes(data,"little"),"wrong line data")
        dut.step(1+i%3,rd=0)
