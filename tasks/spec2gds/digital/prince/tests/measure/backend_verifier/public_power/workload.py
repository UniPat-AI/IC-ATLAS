from register_bus import Bus, INPUTS, OUTPUTS


def run(dut, **kwargs):
    bus=Bus(dut)
    dut.begin()
    for key,ct in [(0,0x818665aa0d02dfda),((1<<64)-1,0x78a54cbe737bb7ef),
                   (((1<<64)-1)<<64,0x9fb51935fc3df524)]:
        bus.words(0x10,[(key>>i)&0xffffffff for i in range(0,128,32)])
        cipher=[ct&0xffffffff,ct>>32]
        for mode,source,expected in [(1,[0,0],cipher),(0,cipher,[0,0])]:
            bus.write(0x0a,mode)
            bus.words(0x20,source)
            bus.command(1)
            bus.expect(0x30,expected)
