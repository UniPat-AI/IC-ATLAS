from register_bus import Bus, OUTPUTS
INPUTS = "reset_n cs we addr:8 write_data:32"


def run(dut, **kwargs):
    bus=Bus(dut)
    mask=0xffffffff
    def swap(x):
        return int.from_bytes(x.to_bytes(4,"big"),"little")
    key=[(0x27242120+i*0x04040404)&mask for i in range(8)]
    iv=[0x179ce450,0x102080e0]
    dut.begin()
    bus.write(10,1)
    bus.write(11,20)
    bus.words(16,key)
    bus.words(32,iv)
    for i in range(3):
        src=[(0x41223756*(i*16+j+1))&mask for j in range(16)]
        bus.words(64,src)
        bus.command(1 if not i else 2,done=3)
        state=[0x61707865,0x3320646e,0x79622d32,0x6b206574,*map(swap,key),i,0,*map(swap,iv)]
        x=state.copy()
        for _ in range(10):
            for a,b,c,d in [(0,4,8,12),(1,5,9,13),(2,6,10,14),(3,7,11,15),
                            (0,5,10,15),(1,6,11,12),(2,7,8,13),(3,4,9,14)]:
                for u,v,w,k in [(a,b,d,16),(c,d,b,12),(a,b,d,8),(c,d,b,7)]:
                    x[u]=(x[u]+x[v])&mask
                    t=x[w]^x[u]
                    x[w]=((t<<k)|(t>>(32-k)))&mask
        bus.expect(128,[p^swap((r+s)&mask) for p,r,s in zip(src,x,state)])
