"""Combinational reads and clocked writes for the public Secworks-style register bus."""
from public_sim import check

INPUTS = "reset_n cs we address:8 write_data:32"
OUTPUTS = "read_data:32"


class Bus:
    def __init__(self, dut):
        self.dut = dut
        self.addr = "address" if "address" in dut.drive else "addr"
        dut.step(4, reset_n=0)
        dut.step(2, reset_n=1)
        self.cycles = 0
        self.ops = 0

    def write(self, addr, value):
        self.dut.step(cs=1, we=1, **{self.addr: addr}, write_data=value)

    def words(self, base, words):
        for offset, word in enumerate(words):
            self.write(base+offset, word)

    def expect(self, base, words):
        for offset, word in enumerate(words):
            self.dut.step(0, cs=1, we=0, **{self.addr: base+offset})
            actual = self.dut.read("read_data")
            self.dut.step()
            check(actual == word, f"register {base+offset:#x}: got {actual:#x}, expected {word:#x}")

    def command(self, value, done=1, quiet=2):
        self.write(8, value)
        start = self.dut.cycles
        self.dut.step(0, cs=1, we=0, **{self.addr: 9})
        idle = 3 if self.ops else 1
        for edge in (0, 1):
            check(self.dut.read("read_data", 3) == idle, f"incorrect idle status on edge {edge}")
            self.dut.step()
        check(self.dut.read("read_data", 3) == 0, "missing SHA-1 busy phase")
        while self.dut.read("read_data", 3) == 0:
            self.dut.step()
        check(self.dut.read("read_data", 3) == done, "invalid SHA-1 completion")
        if self.dut.cycles - start < quiet:
            self.dut.step(quiet - (self.dut.cycles - start))
        self.cycles += self.dut.cycles - start
        self.ops += 1

    def counters(self, unit):
        return dict(total_op_cycles=self.cycles, op_count=self.ops, work_unit=unit)
