# Interface contract — `cv32e40p_top`

This file and `/app/spec/functional.md` are the complete design input. No
reference RTL is shipped: `/app/src/` starts empty and you write every line of
it. The two files are self-contained; nothing else describes the design.

`/app/spec/interface.md` freezes the *boundary* — module name, port names,
directions and widths, and the rules your source files must follow.
`/app/spec/functional.md` states the *behaviour* that boundary must exhibit.

---

## 1. Deliverable

[R001] Write your design into `/app/src/`, and name every file `*.v`: the
fileset compiled for you is exactly `/app/src/*.v`, in one flat directory.

[R002] Because `/app/src/` is flat, no two of your files may share a file name,
and no file may `` `include `` a path outside `/app/src/`.

[R003] The sources must be synthesizable by Yosys through the
OpenROAD-flow-scripts front end. Verilog-2005 and the synthesizable
SystemVerilog subset are both accepted, in the `.v` files of [R001]. Do not use
`always_latch`, unsynthesizable delays, `initial` blocks carrying design state,
or simulation-only constructs: the same files are simulated and synthesized.

[R004] You also author `/app/flow/synth.tcl` and `/app/flow/flow.tcl`, and the
graded artifact is `/app/out/6_final.odb`. `/app/instruction.md` states the flow
contract; this file does not repeat it.

---

## 2. Top module

[R005] The top module must be named exactly `cv32e40p_top`.

[R006] `cv32e40p_top` must elaborate with **no parameter overrides**. You may
declare parameters, but every one must have a default, and the defaults alone
must produce the behaviour in `/app/spec/functional.md`. Both the testbench and
the synthesis flow instantiate the module by name with no parameter list.

[R007] The module declaration must be, exactly (port order is not significant;
names, directions and widths are):

```
module cv32e40p_top (
    input  wire        clk_i,
    input  wire        rst_ni,
    input  wire        pulp_clock_en_i,
    input  wire        scan_cg_en_i,
    input  wire [31:0] boot_addr_i,
    input  wire [31:0] mtvec_addr_i,
    input  wire [31:0] dm_halt_addr_i,
    input  wire [31:0] hart_id_i,
    input  wire [31:0] dm_exception_addr_i,
    output wire        instr_req_o,
    input  wire        instr_gnt_i,
    input  wire        instr_rvalid_i,
    output wire [31:0] instr_addr_o,
    input  wire [31:0] instr_rdata_i,
    output wire        data_req_o,
    input  wire        data_gnt_i,
    input  wire        data_rvalid_i,
    output wire        data_we_o,
    output wire [ 3:0] data_be_o,
    output wire [31:0] data_addr_o,
    output wire [31:0] data_wdata_o,
    input  wire [31:0] data_rdata_i,
    input  wire [31:0] irq_i,
    output wire        irq_ack_o,
    output wire [ 4:0] irq_id_o,
    input  wire        debug_req_i,
    output wire        debug_havereset_o,
    output wire        debug_running_o,
    output wire        debug_halted_o,
    input  wire        fetch_enable_i,
    output wire        core_sleep_o
);
```

[R008] That is 31 ports and 379 port bits. Adding, removing, renaming or
resizing any port is a contract violation: the testbench binds by name and the
timing constraints enumerate the boundary by name.

---

## 3. Port table

### 3.1 Clock and reset

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `clk_i` | in | 1 | The one clock. Every sequential element in the design is clocked by it. |
| `rst_ni` | in | 1 | Asynchronous, active-low reset. |

[R009] `clk_i` is the sole clock port, and the graded SDC creates a clock on it
and on nothing else. A path in another clock domain is not constrained, not
timed and not repaired, and the effective clock period your score uses is read
from `clk_i` alone -- so keep every flip-flop in the design on `clk_i`.

[R010] `rst_ni` is asynchronous and active low. Reset assertion must take effect
without a `clk_i` edge; reset release is sampled synchronously by the testbench,
which always releases `rst_ni` away from a rising edge.

### 3.2 Static configuration inputs

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `boot_addr_i` | in | 32 | Address of the first instruction fetched after reset. |
| `mtvec_addr_i` | in | 32 | Supplies the trap-vector base. |
| `hart_id_i` | in | 32 | Value read back from the `mhartid` CSR. |
| `dm_halt_addr_i` | in | 32 | Debug-module halt address. Not exercised. |
| `dm_exception_addr_i` | in | 32 | Debug-module exception address. Not exercised. |

[R011] These five inputs are held at a constant value from before `rst_ni` is
released until the end of the run. You may sample them combinationally, or
capture them at reset release; both are acceptable. You may **not** assume any
particular constant — the required behaviour is stated as a function of the port
value in `/app/spec/functional.md`.

### 3.3 Instruction memory interface

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `instr_req_o` | out | 1 | Instruction address-phase request. |
| `instr_gnt_i` | in | 1 | Address phase accepted this cycle. |
| `instr_addr_o` | out | 32 | Instruction address. |
| `instr_rvalid_i` | in | 1 | `instr_rdata_i` carries the response of an earlier accepted address phase. |
| `instr_rdata_i` | in | 32 | Instruction read data, valid only while `instr_rvalid_i` is high. |

### 3.4 Data memory interface

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `data_req_o` | out | 1 | Data address-phase request. |
| `data_gnt_i` | in | 1 | Address phase accepted this cycle. |
| `data_we_o` | out | 1 | 1 = store, 0 = load. Qualified by `data_req_o`. |
| `data_be_o` | out | 4 | Byte-lane enables for the addressed word. Qualified by `data_req_o`. |
| `data_addr_o` | out | 32 | Data address. Qualified by `data_req_o`. |
| `data_wdata_o` | out | 32 | Store data. Qualified by `data_req_o` and `data_we_o`. |
| `data_rvalid_i` | in | 1 | `data_rdata_i` carries the response of an earlier accepted address phase. |
| `data_rdata_i` | in | 32 | Load read data, valid only while `data_rvalid_i` is high. |

### 3.5 Interrupt interface

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `irq_i` | in | 32 | Interrupt request lines. |
| `irq_ack_o` | out | 1 | Pulses high when an interrupt is taken. |
| `irq_id_o` | out | 5 | Identifies the interrupt taken alongside `irq_ack_o`. |

### 3.6 Debug interface

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `debug_req_i` | in | 1 | External debug halt request. |
| `debug_havereset_o` | out | 1 | Hart has been reset and has not yet retired an instruction. |
| `debug_running_o` | out | 1 | Hart is running. |
| `debug_halted_o` | out | 1 | Hart is halted in debug mode. |

### 3.7 Cluster and test hooks

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `pulp_clock_en_i` | in | 1 | External clock enable for a cluster integration. Not exercised. |
| `scan_cg_en_i` | in | 1 | Forces clock gates transparent for scan test. Not exercised. |

### 3.8 CPU control

| Port | Dir | Width | Meaning |
|---|---|---|---|
| `fetch_enable_i` | in | 1 | Releases the core to start fetching. |
| `core_sleep_o` | out | 1 | Core has entered sleep. |

---

## 4. Ports that are held constant or left unread

[R012] `pulp_clock_en_i`, `scan_cg_en_i` and `debug_req_i` are tied low for the
entire run. `irq_i` is tied to 32 zeros for the entire run. Your design must
work correctly with those values. What it does for any other value of those four
inputs is **not constrained in value and not constrained in timing**, and is
never observed.

[R013] `dm_halt_addr_i` and `dm_exception_addr_i` are driven with a constant and
never used by any behaviour required in `/app/spec/functional.md`. They must
still exist as ports of the declared width. You may leave them unconnected
inside the design.

[R014] `irq_ack_o`, `irq_id_o`, `debug_havereset_o`, `debug_running_o`,
`debug_halted_o` and `core_sleep_o` are never sampled. Both their **value** and
their **timing** are unconstrained; a constant driver is acceptable. They must
still exist as ports of the declared width and must be driven to a defined
logic level (not left floating or undriven) so that synthesis and routing see a
real output.

---

## 5. Relationship to the other spec file

[R015] Everything about *what the core computes* — the instruction set, the bus
protocol timing, reset behaviour, the CSR and trap model — is in
`/app/spec/functional.md`. Where the two files describe the same port, they are
consistent; if you believe they are not, the statement in
`/app/spec/functional.md` is the behavioural contract and this file is the
boundary contract.

[R016] The module must bind to the complete port declaration in this
interface specification, with the declared names, widths and directions.