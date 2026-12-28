from public_sim import check

INPUTS = ("rst_ni pulp_clock_en_i scan_cg_en_i boot_addr_i:32 mtvec_addr_i:32 dm_halt_addr_i:32 hart_id_i:32 "
          "dm_exception_addr_i:32 instr_gnt_i instr_rvalid_i instr_rdata_i:32 data_gnt_i data_rvalid_i "
          "data_rdata_i:32 irq_i:32 debug_req_i fetch_enable_i")
OUTPUTS = "instr_req_o instr_addr_o:32 data_req_o data_we_o data_addr_o:32 data_be_o:4 data_wdata_o:32"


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
    dut.step(5, rst_ni=0, pulp_clock_en_i=1)
    dut.step(rst_ni=1)
    dut.begin()
    start = dut.cycles
    dut.step(0, fetch_enable_i=1)
    fetched = False
    while True:  # The first fetch has no prescribed latency.
        fetch, data = dut.read("instr_req_o"), dut.read("data_req_o")
        if dut.cycles == start:
            check(not (fetch or data), "request before fetch release")
        if fetch:
            check(dut.read("instr_addr_o") % 4 == 0, "unaligned instruction fetch")
        word = dut.read("instr_addr_o")//4 if fetch else 0
        if data:
            check(fetched, "signature before the first instruction fetch")
            check(dut.read("data_we_o") and dut.read("data_addr_o", 0xfffffffc)==256 and dut.read("data_be_o")==15
                  and dut.read("data_wdata_o")==signature, "incorrect RV32 signature store")
        if fetch and not fetched:
            check(dut.read("instr_addr_o") == 0, "wrong boot address")
            fetched = True
        dut.step(instr_gnt_i=fetch, data_gnt_i=data)
        if data:
            return dict(work_unit="retired_instruction", total_op_cycles=dut.cycles-start, op_count=len(program))
        dut.step(0,instr_rvalid_i=fetch, instr_rdata_i=program[word] if word<len(program) else 0x00000013)
