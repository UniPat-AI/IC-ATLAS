from public_sim import check

INPUTS = "rst s_axis_tdata:32 s_axis_tkeep:4 s_axis_tvalid:4 s_axis_tlast:4 s_axis_tid:32 s_axis_tdest:32 s_axis_tuser:4 m_axis_tready"
OUTPUTS = "s_axis_tready:4 m_axis_tdata:8 m_axis_tvalid m_axis_tlast m_axis_tuser"


def run(dut, **kwargs):
    dut.step(4,rst=1)
    dut.step(4,rst=0,m_axis_tready=1)
    # Four independent senders. A pending beat is held across backpressure.
    sizes=[[3,7,12,5],[5,11,9,6],[13,4,8,3],[8,2,15,9]]
    streams=[]
    for lane,frames in enumerate(sizes):
        streams.append([(lane*64+k,int(i==length-1),k%2)
                        for f,length in enumerate(frames) for i in range(length)
                        for k in [sum(frames[:f])+i]])
    sent=[0]*4
    rx=[0]*4
    dut.begin()
    for tick in range(600):
        ready=int(tick%13 not in (4,5) and tick%23!=0)
        data=valid=last=user=0
        for j,s in enumerate(streams):
            if sent[j]<len(s) and tick>=2*j:
                byte,end,u=s[sent[j]]
                data|=byte<<(8*j)
                valid|=1<<j
                last|=end<<j
                user|=u<<j
        dut.step(0,s_axis_tdata=data,s_axis_tvalid=valid,s_axis_tlast=last,s_axis_tuser=user,
                 s_axis_tkeep=valid,m_axis_tready=ready)
        for j in range(4):
            if valid&dut.read("s_axis_tready")&(1<<j):
                sent[j]+=1
        if ready and dut.read("m_axis_tvalid"):
            byte=dut.read("m_axis_tdata")
            j=byte>>6
            check(rx[j]<len(streams[j]) and streams[j][rx[j]]==
                  (byte,dut.read("m_axis_tlast"),dut.read("m_axis_tuser")),"stream corruption")
            rx[j]+=1
        dut.step()
        if rx==list(map(len,streams)):
            return
    check(False,"AXIS stream did not drain")
