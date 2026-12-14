from public_sim import check

INPUTS = "rst s_axis_tdata:8 s_axis_tvalid m_axis_tready rxd prescale:16"
OUTPUTS = "s_axis_tready m_axis_tvalid m_axis_tdata:8 rx_frame_error rx_overrun_error txd"


def run(dut, **kwargs):
    dut.step(5, rst=1, rxd=1, prescale=4)
    dut.step(8, rst=0)
    dut.begin()
    for value in (0xa6, 0x13,0x00,0xf9,0x55,0x43):
        # Independent serial source, 8N1. The receiver holds its result until consumed.
        for level in (0, *((value>>i)&1 for i in range(8)), 1):
            dut.step(32, rxd=level)
        dut.wait("m_axis_tvalid", 1, limit=40)
        check(dut.read("m_axis_tdata")==value, "incorrect UART receive byte")
        dut.step(m_axis_tready=1)
        dut.step(m_axis_tready=0)
    # Decode a separately transmitted frame at the midpoint of each bit.
    for value in (0xbd,0xa1,0x00,0x7a,0x55,0xff):
        dut.step(0, s_axis_tvalid=1, s_axis_tdata=value)
        dut.wait("s_axis_tready",1,limit=50)
        dut.step()
        dut.step(0, s_axis_tvalid=0)
        dut.wait("txd",0,limit=32)
        dut.step(16)
        for level in (0,*((value>>i)&1 for i in range(8)),1):
            check(dut.read("txd")==level, "incorrect UART transmit frame")
            dut.step(32)
