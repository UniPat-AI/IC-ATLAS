#include <verilated.h>
#include "Vdut.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>

static void sample(std::ostream& out, uint64_t cycle, char phase, const Vdut& dut) {
    out << std::dec << cycle << ' ' << phase;
    out << ' ' << std::dec << unsigned(dut.halt);
    out << ' ' << std::dec << unsigned(dut.emit_float);
    out << ' ' << std::dec << unsigned(dut.emit_int);
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.emit_data;
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.host_rdata;
    out << ' ' << std::dec << unsigned(dut.host_ack);
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.mem_raddr_0;
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.mem_raddr_1;
    out << ' ' << std::dec << unsigned(dut.mem_wen_0);
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.mem_waddr_0;
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.mem_wdata_0;
    out << ' ' << std::dec << unsigned(dut.mem_wen_1);
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.mem_waddr_1;
    out << ' ' << std::hex << std::setw(8) << std::setfill('0') << dut.mem_wdata_1;
    out << '\n';
}

// The driver's own last word: hardware messages printed so far are flushed first, so this line is always the
// last line of the log and no hardware message can be mistaken for it.
static void report(const char* message) {
    std::fflush(stdout);
    std::cout.flush();
    std::cerr << '\n' << message << '\n';
    std::cerr.flush();
}

// The simulation library runs its exit callbacks only from its fatal-error path, just before abort(): a hardware
// $stop, $error or $fatal, or combinational logic that never settles. That stops this case like $finish does.
static void hardware_fatal(void*) {
    report("hardware fatal error");
    std::_Exit(3);
}

int main(int argc, char** argv) {
    if (argc != 3) {
        std::cerr << "usage: Vdut input-cycles output-samples\n";
        return 2;
    }
    try {
        Verilated::addExitCb(hardware_fatal, nullptr);
        VerilatedContext context;
        context.threads(1);
        context.randReset(0);
        auto dut = std::unique_ptr<Vdut>(new Vdut(&context));
        std::ifstream input(argv[1]);
        std::ofstream output(argv[2]);
        if (!input || !output) throw std::runtime_error("cannot open pin trace");
        std::string line;
        uint64_t cycle = 0;
        while (std::getline(input, line)) {
            if (line.empty() || line[0] == '#') continue;
            unsigned reset;
            uint64_t instruction, data, rd0_low, rd1_low, rd0_high, rd1_high;
            std::istringstream row(line);
            if (!(row >> reset >> std::hex >> instruction >> data >> rd0_low >> rd1_low >> rd0_high >> rd1_high)
                || reset > 1 || instruction > UINT32_MAX || data > UINT32_MAX
                || rd0_low > UINT32_MAX || rd1_low > UINT32_MAX
                || rd0_high > UINT32_MAX || rd1_high > UINT32_MAX)
                throw std::runtime_error("invalid binary input cycle");
            std::string extra;
            if (row >> extra) throw std::runtime_error("extra cycle field");
            if (cycle >= 2000000) throw std::runtime_error("cycle limit");
            dut->clk = 0;
            dut->rst = reset;
            dut->host_cmd = instruction;
            dut->host_wdata = data;
            dut->mem_rdata_0 = rd0_low;
            dut->mem_rdata_1 = rd1_low;
            dut->eval();
            context.timeInc(4);
            dut->eval();
            sample(output, cycle, 'L', *dut);
            context.timeInc(1);
            dut->clk = 1;
            dut->eval();
            context.timeInc(1);
            dut->mem_rdata_0 = rd0_high;
            dut->mem_rdata_1 = rd1_high;
            dut->eval();
            context.timeInc(1);
            dut->eval();
            sample(output, cycle, 'H', *dut);
            context.timeInc(3);
            dut->clk = 0;
            dut->eval();
            ++cycle;
            if (context.gotFinish()) throw std::runtime_error("hardware stopped simulation");
        }
        dut->final();
        if (!output) throw std::runtime_error("output write failed");
        std::cout << "cycles=" << cycle << " samples=" << cycle * 2 << '\n';
        return 0;
    } catch (const std::exception& e) {
        report(e.what());
        return 3;
    }
}
