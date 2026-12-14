from public_sim import check

INPUTS = ("rst s_axil_awaddr:4 s_axil_awprot:3 s_axil_awvalid s_axil_wdata:32 s_axil_wstrb:4 s_axil_wvalid "
          "s_axil_bready s_axil_araddr:4 s_axil_arprot:3 s_axil_arvalid s_axil_rready i2c_scl_i i2c_sda_i")
OUTPUTS = ("s_axil_awready s_axil_wready s_axil_bvalid s_axil_bresp:2 s_axil_arready s_axil_rvalid "
           "s_axil_rresp:2 s_axil_rdata:32 i2c_scl_o i2c_sda_o i2c_scl_t i2c_sda_t")


class Slave:
    """No stretching. Supply an ACK or read-data bit on the preceding SCL falling edge."""
    def __init__(self, dut, period_ps, prescale):
        self.dut, self.period, self.prescale = dut, period_ps, prescale
        self.scl = self.sda = self.released = 1
        self.active = False
        self.starts, self.stops, self.frames = [], [], []
        self.bits = []
        self.rise = self.fall = None

    def tick(self, **pins):
        dut = self.dut
        dut.step(i2c_scl_i=self.scl, i2c_sda_i=self.sda, **pins)
        scl, master = dut.read("i2c_scl_o"), dut.read("i2c_sda_o")
        check((scl,master)==(dut.read("i2c_scl_t"),dut.read("i2c_sda_t")), "open-drain enables incorrect")
        t = dut.cycles
        if self.active and self.scl and not scl:
            if self.rise is not None:
                duration = t-self.rise
                check(duration>=2*self.prescale and duration*self.period>=40000, "short SCL high interval")
            self.fall = t
            frame, bit = divmod(len(self.bits), 9)
            is_read = len(self.starts)==2 and frame==1
            self.released = ((0xa7 >> (7-bit)) & 1 if is_read and bit<8 else
                             0 if bit==8 and not is_read else 1)
        sda = master & self.released
        if self.scl and scl and self.sda and not sda:
            check(not self.active, "unexpected repeated START")
            self.active = True
            self.starts.append(t)
            self.bits = []
            self.rise = self.fall = None
        elif self.scl and scl and not self.sda and sda:
            check(self.active, "STOP without START")
            self.active = False
            self.stops.append(t)
            # The final rising edge belongs to the STOP condition.
            data = self.bits[:-1]
            check(len(data)%9==0, "partial I2C frame")
            self.frames.append([(sum(data[i+j] << (7-j) for j in range(8)),data[i+8])
                                for i in range(0,len(data),9)])
            self.released = 1
        elif self.active and not self.scl and scl:
            duration = t-self.fall
            check(duration>=2*self.prescale and duration*self.period>=40000, "short SCL low interval")
            if self.rise is not None:
                check(t-self.rise<=4*self.prescale+32, "SCL slot exceeded no-wait upper bound")
            self.rise = t
            self.bits.append(sda)
        self.scl, self.sda = scl, sda

    def write(self, address, value):
        self.tick(s_axil_awvalid=1, s_axil_wvalid=1, s_axil_awaddr=address, s_axil_wdata=value,
                  s_axil_wstrb=15)
        check(self.dut.read("s_axil_bvalid") and self.dut.read("s_axil_awready")
              and self.dut.read("s_axil_wready") and self.dut.read("s_axil_bresp")==0, "AXI write failed")
        self.tick(s_axil_awvalid=0,s_axil_wvalid=0)

    def wait_stop(self, count):
        limit = 1000+70*(4*self.prescale+32)
        for _ in range(limit):
            if len(self.stops)==count:
                return
            self.tick()
        check(False, "missing I2C STOP")


def run(dut, *, period_ps):
    prescale = max(1, (20000+period_ps-1)//period_ps)
    check(prescale <= 65535, "period outside the prescale range")
    dut.step(6,rst=1,i2c_scl_i=1,i2c_sda_i=1,s_axil_rready=1,s_axil_bready=1)
    dut.step(2,rst=0)
    bus = Slave(dut, period_ps, prescale)
    bus.write(12,prescale)
    dut.begin()
    values = (0x56,0xd3,0x9c,0x0,0xff,0x52,0x7a,0x80)
    for i,v in enumerate(values):
        bus.write(8, v | (0x200 if i==len(values)-1 else 0))
    address = 0x32
    bus.write(4, (1<<12)|(1<<11)|(1<<8)|address)
    bus.wait_stop(1)
    bus.write(4, (1<<12)|(1<<9)|(1<<8)|address)
    bus.wait_stop(2)
    bus.tick(s_axil_arvalid=1,s_axil_araddr=8)
    check(dut.read("s_axil_rvalid") and dut.read("s_axil_rdata",0x3ff)==0x3a7, "read FIFO did not return the final byte")
    check(bus.frames == [[(address*2,0),*((v,0) for v in values)], [(address*2+1,0),(0xa7,1)]],
          f"unexpected wire frames {bus.frames}")
    return dict(payload_bytes=len(values)+1, window_cycles=bus.stops[-1]-bus.starts[0],
                replay_period_ps=period_ps, prescale=prescale)
