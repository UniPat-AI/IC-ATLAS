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
        self.dut.step(quiet, cs=1, we=0, **{self.addr: 9})
        # Count from the command edge, including the quiet interval. SHA-1
        # and SipHash specify a status handshake without a fixed cycle limit.
        bound = {"prince": 32, "aes": 1024, "chacha": 64, "sha256": 80,
                 "xtea": 66, "sha1": None, "siphash": None}[self.dut.top]
        self.dut.wait("read_data", done, mask=done,
                      limit=None if bound is None else bound - quiet)
        if self.dut.top == "xtea":
            check(self.dut.cycles - start == 66, "XTEA must complete on edge 66")
        self.cycles += self.dut.cycles - start
        self.ops += 1

    def counters(self, unit):
        return dict(total_op_cycles=self.cycles, op_count=self.ops, work_unit=unit)
