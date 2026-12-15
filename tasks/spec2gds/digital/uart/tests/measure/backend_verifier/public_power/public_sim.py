"""Drive a candidate's public Verilog pins through a generated Icarus testbench."""
import os
import contextlib
from pathlib import Path
import re
import subprocess
import tempfile


class Mismatch(Exception):
    """The observed candidate disagrees with the frozen public workload."""


def check(condition, message):
    if not condition:
        raise Mismatch(message)


def pins(description):
    result = {}
    for port in description.split():
        name, _, width = port.partition(":")
        if not re.fullmatch(r"\w+", name) or name in result:
            raise ValueError("invalid public port declaration")
        result[name] = int(width or 1)
    return result


def wrapper(top, clock, inputs, outputs):
    ports = [clock, *inputs, *outputs]
    return "\n".join([
        "`timescale 1ps/1ps", "module cf_public_tb;",
        *(f"reg [{w-1}:0] {k} = 0;" for k, w in {clock: 1, **inputs}.items()),
        *(f"wire [{w-1}:0] {k};" for k, w in outputs.items()),
        f"{top} dut(" + ", ".join(f".{p}({p})" for p in ports) + ");",

        "integer n, period, rc; initial begin",
        'if (!$value$plusargs("period=%d", period)) $finish;',
        "while (1) begin",
        'rc = $fscanf(32\'h80000000, "' + " ".join(["%d", *["%h" for _ in inputs]]) +
        '", n, ' + ", ".join(inputs) + ");",
        f"if (rc != {len(inputs)+1} || n < -2) $finish;",
        'if (n == -2) begin $dumpfile("activity.vcd"); $dumpvars(0,dut); n=0; end',
        # Zero-time delta cycles settle combinational pins without stretching the replay clock.
        f"#0; repeat (n) begin #(period/2) {clock}=1; #(period-period/2) {clock}=0; end #0;",
        '$display("CF ' + " ".join("%b" for _ in outputs) + '", ' + ", ".join(outputs) + ");",
        "$fflush(); end end endmodule"])


class Device:
    def __init__(self, proc, inputs, outputs, profile):
        self.top = profile["top"]
        self.reset_signal = profile["reset_signal"]
        self.reset_inactive = profile["reset_inactive"]
        self.reset_cycles = 0
        self.lower = profile["min_window_cycles"]
        self.upper = profile["max_window_cycles"]
        self.measuring = False
        self.proc, self.widths = proc, inputs
        self.outputs = outputs
        self.drive = dict.fromkeys(inputs, 0)
        self.cycles = 0
        self.values = {}

    def begin(self):
        check(not hasattr(self, 'start'), 'duplicate measurement')
        self.start = self.cycles
        self.step(-2)
        self.measuring = True

    def finish(self):
        check(self.measuring, "no active measurement")
        elapsed = self.cycles - self.start
        check(elapsed >= self.lower, "truncated power window")
        self.measuring = False
        self.step()  # Flush the VCD boundary outside the measurement.
        return elapsed

    def step(self, count=1, **inputs):
        if type(count) is not int or (count < 0 and count != -2):
            raise ValueError("invalid simulation step")
        if self.measuring and self.upper is not None and self.cycles - self.start + count > self.upper:
            raise Mismatch(f"{self.top}: measured window exceeds {self.upper} clocks")
        if inputs.keys() - self.drive.keys():
            raise ValueError(f"unknown input: {inputs.keys() - self.drive.keys()}")
        for k, v in inputs.items():
            if not isinstance(v, int) or not 0 <= v < 2**self.widths[k]:
                raise ValueError(f"value {v} outside public port {k}")
            self.drive[k] = v
        line = " ".join([str(count), *(format(v, "x") for v in self.drive.values())])
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()
        for line in self.proc.stdout:
            if line.startswith("CF "):
                fields = line.strip().split()[1:]
                if len(fields) != len(self.outputs):
                    raise RuntimeError("invalid simulation response")
                self.values = dict(zip(self.outputs, fields))
                if count > 0 and not hasattr(self, "start") and self.drive[self.reset_signal] != self.reset_inactive:
                    self.reset_cycles += count
                self.cycles += max(count, 0)  # -2 starts dumping without a clock
                return
        raise Mismatch("candidate simulation ended before the workload completed")

    def read(self, name, mask=None):
        bits = self.values[name]
        mask = (1 << len(bits)) - 1 if mask is None else mask
        for i, digit in enumerate(reversed(bits)):
            if mask >> i & 1 and digit not in "01":
                raise Mismatch(f"{name} contains X/Z in observed bits at cycle {self.cycles}")
        return int(bits.lower().replace("x", "0").replace("z", "0"), 2) & mask

    def wait(self, name, value, limit=None, mask=None):
        start = self.cycles
        while self.read(name, mask) != value:
            if limit is not None and self.cycles - start >= limit:
                raise Mismatch(f"timeout waiting for {name}={value} at cycle {self.cycles}")
            self.step()


@contextlib.contextmanager
def simulate(profile, module, *, period_ps=10000):
    clock, top = profile["clock"], profile["top"]
    ins, outs = pins(module.INPUTS), pins(module.OUTPUTS)
    paths = sorted(Path("src").rglob("*"))
    sources = [p for p in paths if p.suffix in {".sv", ".v"} and p.is_file()]
    # Header-only Verilog compilation units may define macros for subsequent files.
    def compile_order(p):
        source = p.read_text(errors="replace")
        return (bool(re.search(r"^\s*(?:module|interface)\s", source, re.MULTILINE)), str(p))
    rtl = [str(p) for p in sorted(sources, key=compile_order)]
    inc = sorted({Path("src"), *(p.parent for p in paths if p.suffix in {".vh",".svh",".v",".sv"})})
    if not rtl:
        raise Mismatch("no RTL source under src/")
    with tempfile.TemporaryDirectory() as directory:
        tb, exe = Path(directory)/"bench.sv", Path(directory)/"simulation"
        tb.write_text(wrapper(top, clock, ins, outs))
        library = Path(os.environ["CF_GATE_LIB"])
        flags = []
        if library.is_file() and any(b"sky130_fd_sc_hd__" in p.read_bytes() for p in paths
                                     if p.suffix in {".v",".sv",".vh",".svh"}):
            flags = ["-DFUNCTIONAL", "-DUNIT_DELAY=#0", "-l", str(library)]
        build = subprocess.run(["iverilog","-g2012","-s","cf_public_tb","-o",str(exe), *flags,
                                *("-I"+str(p) for p in inc), *rtl, str(tb)])
        if build.returncode:
            raise Mismatch("candidate did not elaborate against the public interface")
        with subprocess.Popen(["vvp","-n",str(exe),f"+period={period_ps}", ], stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE, text=True, bufsize=1) as proc:
            try:
                dut = Device(proc, ins, outs, profile)
                dut.step(0)
                yield dut
            finally:
                proc.stdin.close()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
