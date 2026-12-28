from public_sim import check

INPUTS = "rst write_addr:5 write_data:64 write_delete write_enable compare_data:64"
OUTPUTS = "write_busy match_many:32 match_single:32 match_addr:5 match"


def run(dut, **kwargs):
    dut.step(4,rst=1)
    dut.step(rst=0)
    dut.wait("write_busy",0,limit=1024)  # R-4
    def write(i,key,delete=0):
        dut.step(write_addr=i,write_data=key,write_enable=1,write_delete=delete)
        dut.step(0,write_enable=0)
        dut.wait("write_busy",0,limit=64)  # W-5: discover the completion cycle m.
        dut.step()  # W-8: hold address, data and delete through edge m+1.
    table={i: ((i+1)*0x987ac3117650f20b)%2**64 for i in range(32)}
    for i,k in table.items():
        write(i,k)
    dut.begin()
    for j in range(128):
        i=(11*j+7)%32
        if j%16==15:
            write(i,table[i],1)
            table[i]^=0x8a4725b3b08166ef
            write(i,table[i])
        hit=j%4!=0
        dut.step(compare_data=table[i] if hit else table[i]^0xf1220000)
        check(dut.read("match")==int(hit),"wrong CAM result")
        check(dut.read("match_many") == (1 << i if hit else 0), "wrong CAM match mask")
        if hit:
            check(dut.read("match_single") == 1 << i, "wrong CAM single match")
            check(dut.read("match_addr") == i, "wrong CAM address")
