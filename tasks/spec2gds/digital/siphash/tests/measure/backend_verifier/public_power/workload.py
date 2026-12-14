from register_bus import Bus, OUTPUTS
INPUTS = "reset_n cs we addr:8 write_data:32"


def run(dut, **kwargs):
    dut.step(0,reset_n=1)
    bus=Bus(dut)
    bus.words(0x10,[0x03020100,0x07060504,0x0b0a0908,0x0f0e0d0c])
    def mac(long_mode,n,expected):
        bus.write(10,long_mode)
        bus.write(8,1)
        dut.step(3,cs=0,we=0)
        msg=bytes(range(n))+bytes(7-n%8)+bytes([n])
        for i in range(0,len(msg),8):
            bus.words(0x18,[int.from_bytes(msg[k:k+4],"little") for k in (i,i+4)])
            bus.command(2)
        bus.command(4,done=3)
        dut.step()
        bus.expect(0x20,[(expected>>(32*i))&0xffffffff for i in range(2+2*long_mode)])
    mac(1,0,0x930255c71472f66de6a825ba047f81a3)
    dut.begin()
    for n,expected in [(7,0xab0200f58b01d137),(8,0x93f5f5799a932462),(15,0xa129ca6149be45e5),
                       (16,0x3f2acc7f57c29bdb),(31,0x32d892fad841c342)]:
        mac(0,n,expected)
