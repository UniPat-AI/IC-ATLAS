from public_sim import check

INPUTS = "reset_n master_DAT_I:32 ACK_I CYC_I STB_I WE_I ADR_I:7 SEL_I:4 slave_DAT_I:32 pulse_color line_start dma_con:11 adk_con:15"
OUTPUTS = "CYC_O STB_O ADR_O:30 ACK_O volume0:6 volume1:6 volume2:6 volume3:6"


def run(dut, **kwargs):
    dut.step(5,reset_n=0)
    dut.step(reset_n=1)
    for c in range(4):
        for reg,val,sel in [(0,0x12000+0x400*c,15),(1,(32<<16)|(13+c*3),15),(2,(32+c*7)<<16,12)]:
            dut.step(CYC_I=1,STB_I=1,WE_I=1,ADR_I=40+4*c+reg,SEL_I=sel,slave_DAT_I=val)
            check(dut.read("ACK_O")==1,"register write not acknowledged")
            dut.step(CYC_I=0,STB_I=0,WE_I=0)
    count=0
    wait=None
    for i in range(1728):
        if i==192:
            dut.begin()
            start=count
        request=dut.read("CYC_O") & dut.read("STB_O")
        if request and wait is None:
            wait=count%3
        ack=int(request and wait==0)
        if ack:
            count+=1
            wait=None
        elif request:
            wait-=1
        address=dut.read("ADR_O") if request else 0
        dut.step(dma_con=0x20f,pulse_color=int(i%2==0),line_start=int(i%96==0 and not request),
                 ACK_I=ack,master_DAT_I=(address*0x74590d2b+0x3610b289)&0xffffffff if request else 0)
    check(count-start>=8,"audio DMA traffic missing")
