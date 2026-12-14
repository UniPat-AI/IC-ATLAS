from register_bus import Bus, INPUTS, OUTPUTS


def encrypt(a, b, key):
    mask = 0xffffffff
    s = 0
    for _ in range(32):
        a = (a + ((((b << 4 ^ b >> 5) + b) ^ (s + key[s & 3])))) & mask
        s = (s + 0x9e3779b9) & mask
        b = (b + ((((a << 4 ^ a >> 5) + a) ^ (s + key[s >> 11 & 3])))) & mask
    return [a, b]


def run(dut, **kwargs):
    bus=Bus(dut)
    key=[0x12345678,0x1234567,0x9abcdef0,0xc001face]
    dut.begin()
    bus.words(0x10,key)
    for plain in ([0x3412cdef,0xafef2417],[0,0],[0xfaf7510e,0xf0d2572a],[0xfffe9911,0]):
        cipher=encrypt(*plain,key)
        for mode,source,expected in [(1,plain,cipher),(0,cipher,plain)]:
            bus.write(0x0a,mode)
            bus.words(0x20,source)
            bus.command(2)
            bus.expect(0x30,expected)
