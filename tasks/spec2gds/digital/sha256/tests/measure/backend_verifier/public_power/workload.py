import hashlib
from register_bus import Bus, INPUTS, OUTPUTS


def run(dut, **kwargs):
    bus=Bus(dut)
    dut.begin()
    for n in (32,56,128):
        msg=bytes((i*179+53*n+i*i)%256 for i in range(n))
        padded=msg+b"\x80"+bytes((55-n)%64)+(n*8).to_bytes(8,"big")
        for off in range(0,len(padded),64):
            bus.words(0x10,[int.from_bytes(padded[i:i+4],"big") for i in range(off,off+64,4)])
            bus.command(4+(1 if off==0 else 2),done=3,quiet=4)
        digest=hashlib.sha256(msg).digest()
        bus.expect(0x20,[int.from_bytes(digest[i:i+4],"big") for i in range(0,len(digest),4)])
