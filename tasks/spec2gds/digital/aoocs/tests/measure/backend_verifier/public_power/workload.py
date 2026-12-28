from public_sim import check

INPUTS = "reset_n master_DAT_I:32 ACK_I CYC_I STB_I WE_I ADR_I:7 SEL_I:4 slave_DAT_I:32 pulse_color line_start dma_con:11 adk_con:15"
OUTPUTS = ("CYC_O STB_O ADR_O:30 WE_O SEL_O:4 ACK_O audio_irq:4 "
           "volume0:6 volume1:6 volume2:6 volume3:6 sample0:8 sample1:8 sample2:8 sample3:8")


def run(dut, **kwargs):
    dut.step(5,reset_n=0)
    dut.step(reset_n=1)
    for c in range(4):
        for reg,val,sel in [(0,0x12000+0x400*c,15),(1,(32<<16)|(13+c*3),15),(2,(32+c*7)<<16,12)]:
            dut.step(CYC_I=1,STB_I=1,WE_I=1,ADR_I=40+4*c+reg,SEL_I=sel,slave_DAT_I=val)
            check(dut.read("ACK_O")==1,"register write not acknowledged")
            dut.step(CYC_I=0,STB_I=0,WE_I=0)
    # Four unmodulated DMA streams. Each scanline may replenish one
    # halfword per channel. The master grants the lowest pending channel.
    address = [0x12000 + 0x400*c for c in range(4)]
    available = [0]*4
    current = [0]*4
    queued = [0]*4
    sample = [0]*4
    remaining = [64]*4
    pending = set()
    active = False
    count=0
    wait=None
    for i in range(1728):
        if i==192:
            dut.begin()
            start=count
        request = dut.read("CYC_O")
        check(request == dut.read("STB_O") == active, "incorrect DMA request")
        grant = min(pending) if pending else None
        if request:
            check(dut.read("ADR_O") == address[grant] >> 2, "incorrect DMA address")
            check(dut.read("WE_O") == 0 and dut.read("SEL_O") == 15, "incorrect DMA controls")
        if request and wait is None:
            wait=count%3
        ack=int(request and wait==0)
        if ack:
            count+=1
            wait=None
        elif request:
            wait-=1
        word_addr = dut.read("ADR_O") if request else 0
        data = (word_addr*0x74590d2b + 0x3610b289) & 0xffffffff if request else 0
        line = i % 96 == 0 and not request
        dut.step(dma_con=0x20f, pulse_color=int(i%2==0), line_start=int(line),
                 ACK_I=ack, master_DAT_I=data)
        active = bool(pending) and not ack
        check(dut.read("audio_irq") == (15 if i == 0 else 0), "incorrect DMA interrupt")
        for c in range(4):
            before = available[c]
            if line and remaining[c] and before < 2:
                pending.add(c)
            # T4-T6 consume the pre-edge sample, even on a coincident fetch.
            expires = i > 0 and remaining[c] and i % (2*(13 + 3*c)) == 0
            consume = expires and remaining[c] % 2 and before
            if expires:
                sample[c] = current[c] & 255 if remaining[c] % 2 else current[c] >> 8
                remaining[c] -= 1
            if ack and grant == c:
                half = data & 0xffff if address[c] & 2 else data >> 16
                if before:
                    queued[c] = half
                else:
                    current[c] = half
                address[c] += 2
                available[c] += 1
                pending.remove(c)
            if consume:
                available[c] = before - 1
                if before == 2:
                    current[c] = queued[c]
            check(dut.read(f"sample{c}") == sample[c], f"channel {c} sample mismatch")
            check(dut.read(f"volume{c}") == 32 + 7*c, f"channel {c} volume mismatch")
    check(count-start>=8,"audio DMA traffic missing")
