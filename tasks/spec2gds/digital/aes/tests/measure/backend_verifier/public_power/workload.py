from register_bus import Bus, INPUTS, OUTPUTS


def run(dut, **kwargs):
    bus=Bus(dut)
    def words(h):
        return [int(h[i:i+8],16) for i in range(0,len(h),8)]
    plain=words("00112233445566778899aabbccddeeff")
    key=words(bytes(range(32)).hex())
    dut.begin()
    for mode,c in enumerate(["69c4e0d86a7b0430d8cdb78070b4c55a","8ea2b7ca516745bfeafc49904b496089"]):
        bus.words(0x10,key[:4 if not mode else 8])
        cipher=words(c)
        bus.write(0x0a,mode*2+1)
        for direction,src,dst in [(1,plain,cipher),(0,cipher,plain)]:
            bus.write(0x0a,mode*2+direction)
            bus.command(1)
            bus.words(0x20,src)
            bus.command(2,done=3)
            bus.expect(0x30,dst)
