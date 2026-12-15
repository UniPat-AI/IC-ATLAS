from public_sim import check

INPUTS = "i_rst i_timer_irq i_ibus_rdt:32 i_ibus_ack i_dbus_rdt:32 i_dbus_ack i_rdata:2"
OUTPUTS = ("o_ibus_adr:32 o_ibus_cyc o_dbus_adr:32 o_dbus_dat:32 o_dbus_sel:4 o_dbus_we o_dbus_cyc "
           "o_waddr:10 o_wdata:2 o_wen o_raddr:10")


def run(dut, **kwargs):
    # Dependency chain and independent immediate updates, followed by an externally visible store.
    program=[0x00700093]
    signature=7
    for i in range(12):
        v=(i*113+47)%2048
        program.extend([(v<<20)|0x00008113,0x0020c0b3,0x002080b3])
        second=(signature+v)&0xffffffff
        signature=((signature^second)+second)&0xffffffff
    program.append(0x10102023)
    ram = [0]*576
    dut.step(6,i_rst=1)
    dut.step(0,i_rst=0)
    dut.begin()
    start = dut.cycles
    fetches = ack_i = ack_d = word = rdata = 0
    for _ in range(dut.upper):  # R085 includes the acknowledging edge
        dut.step(0, i_rst=0, i_ibus_ack=ack_i, i_ibus_rdt=word, i_dbus_ack=ack_d, i_rdata=rdata)
        fetch, store = dut.read("o_ibus_cyc"), dut.read("o_dbus_cyc")
        if ack_i:
            check(fetch, "instruction request withdrawn before acknowledgement")
            fetches += 1
        if ack_d:
            observed = tuple(dut.read(n) for n in ("o_dbus_we","o_dbus_adr","o_dbus_sel","o_dbus_dat"))
            check(store and observed==(1,256,15,signature), f"incorrect RV32 signature store {observed}")
            dut.step()
            check(fetches==len(program), "missing retired instruction")
            return dict(work_unit="acknowledged_instruction_fetch_equivalent_to_retired_instruction",
                        total_op_cycles=dut.cycles-start, op_count=fetches)
        # Address request sampled this edge, valid data and ACK throughout the next cycle.
        if fetch and not ack_i:
            pc = dut.read("o_ibus_adr")
            check(fetches<len(program) and pc==4*fetches, f"unexpected RV32 fetch {pc:#x}")
            word = program[fetches]
        else:
            word = 0
        ack_i = int(fetch and not ack_i)
        ack_d = int(store and not ack_d)
        # Read-before-write RTL model of the synchronous external two-bit register file.
        raw = dut.values["o_raddr"].lower()
        addr = int(raw.replace("x","0").replace("z","0"), 2)
        check(addr<len(ram), "register-file read address out of range")
        rdata = ram[addr] if addr>=16 else 0
        if dut.values["o_wen"] == "1":
            dest = dut.read("o_waddr")
            check(dest<len(ram), "register-file write address out of range")
            ram[dest] = dut.read("o_wdata")
        dut.step()
    check(False, "RV32 program failed to deliver its signature")
