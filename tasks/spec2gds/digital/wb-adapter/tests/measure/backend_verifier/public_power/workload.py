from public_sim import check

INPUTS = "rst wbm_adr_i:32 wbm_dat_i:32 wbm_we_i wbm_sel_i:4 wbm_stb_i wbm_cyc_i wbs_dat_i:32 wbs_ack_i wbs_err_i wbs_rty_i"
OUTPUTS = "wbs_adr_o:32 wbs_sel_o:4 wbs_stb_o wbs_cyc_o wbm_ack_o wbm_dat_o:32 wbs_we_o wbs_dat_o:32 wbm_err_o wbm_rty_o"


def run(dut, **kwargs):
    dut.step(4,rst=1)
    dut.step(2,rst=0)
    dut.begin()
    for i in range(48):
        address=0x10000+(i//12)*0x1040+4*(i%12)
        data=(0x875423ad*i+0x124af9)&0xffffffff
        write=int(i%3==1)
        sel=(1,3,12,15)[i%4] if write else 15
        dut.step(wbm_cyc_i=1,wbm_stb_i=1,wbm_we_i=write,wbm_dat_i=data if write else 0,
                 wbm_sel_i=sel,wbm_adr_i=address)
        for wait in range(1 + i % 3):
            if wait:
                dut.step()
            check(dut.read("wbs_stb_o") and dut.read("wbs_cyc_o")
                  and dut.read("wbs_adr_o") == address and dut.read("wbs_sel_o") == sel
                  and dut.read("wbs_we_o") == write
                  and dut.read("wbs_dat_o") == (data if write else 0),
                  "downstream transfer mismatch")
            check(not (dut.read("wbm_ack_o") or dut.read("wbm_err_o") or dut.read("wbm_rty_o")),
                  "premature response")
        dut.step(wbs_dat_i=data if not write else 0,wbs_ack_i=1)
        check(dut.read("wbm_ack_o") and not dut.read("wbm_err_o") and not dut.read("wbm_rty_o")
              and (write or dut.read("wbm_dat_o") == data), "response mismatch")
        check(dut.read("wbs_cyc_o") and not dut.read("wbs_stb_o") and not dut.read("wbs_we_o"),
              "incorrect transfer tail")
        for _ in range(2):
            dut.step(wbm_cyc_i=0,wbm_stb_i=0,wbs_ack_i=0)
            check(not any(dut.read(pin) for pin in ("wbm_ack_o", "wbm_err_o", "wbm_rty_o",
                                                    "wbs_stb_o", "wbs_cyc_o")), "non-idle bus")
