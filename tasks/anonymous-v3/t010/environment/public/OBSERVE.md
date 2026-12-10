# Observe the circuit

## The reference and the submission

The reference is a chip made of a core and four SRAMs. You submit the core only. The SRAMs stay outside your
netlist: the core reaches them through its `sram<k>_*` ports, and the hidden tests replay the core alone with the
SRAM read data that the reference produced (see "How the hidden tests replay the core").

`probe info` returns the black-box interface (`interface`), the ordered submission interface
(`submission_interface`) and the SRAM table (`srams`). The top module of the submission is `dut`.

### Submission interface (top `dut`, in this order)

| Port | Direction | Width | Function |
| --- | --- | ---: | --- |
| `clk` | input | 1 | Decoder clock. |
| `rst` | input | 1 | Reset. |
| `input0` | input | 1 | Compressed input-word valid. |
| `input1` | input | 32 | JPEG byte stream packed into a 32-bit word. |
| `input2` | input | 1 | Downstream ready to accept a decoded pixel. |
| `input3` | input | 1 | Last compressed input word. |
| `input4` | input | 4 | Valid-byte strobes for the compressed input word. |
| `output0` | output | 8 | Red component of the decoded pixel. |
| `output1` | output | 16 | Decoded pixel row coordinate. |
| `output2` | output | 16 | Decoded pixel column coordinate. |
| `output3` | output | 1 | Ready to accept compressed input. |
| `output4` | output | 16 | Decoded image width. |
| `output5` | output | 1 | Decoder idle status. |
| `output6` | output | 8 | Green component of the decoded pixel. |
| `output7` | output | 8 | Blue component of the decoded pixel. |
| `output8` | output | 1 | Decoded pixel and coordinate valid. |
| `output9` | output | 16 | Decoded image height. |
| `sram0_we` | output | 1 | SRAM 0: write enable. |
| `sram0_addr` | output | 8 | SRAM 0: word address shared by reads and writes. |
| `sram0_wdata` | output | 8 | SRAM 0: write-data word. |
| `sram0_rdata` | input | 8 | SRAM 0: read-data word returned to the core. |
| `sram1_we` | output | 1 | SRAM 1: write enable. |
| `sram1_waddr` | output | 9 | SRAM 1: write word address. |
| `sram1_raddr` | output | 9 | SRAM 1: read word address. |
| `sram1_wdata` | output | 32 | SRAM 1: write-data word. |
| `sram1_rdata` | input | 32 | SRAM 1: read-data word returned to the core. |
| `sram2_we` | output | 1 | SRAM 2: write enable. |
| `sram2_waddr` | output | 8 | SRAM 2: write word address. |
| `sram2_raddr` | output | 8 | SRAM 2: read word address. |
| `sram2_wdata` | output | 32 | SRAM 2: write-data word. |
| `sram2_rdata` | input | 32 | SRAM 2: read-data word returned to the core. |
| `sram3_we` | output | 1 | SRAM 3: write enable. |
| `sram3_waddr` | output | 8 | SRAM 3: write word address. |
| `sram3_raddr` | output | 8 | SRAM 3: read word address. |
| `sram3_wdata` | output | 32 | SRAM 3: write-data word. |
| `sram3_rdata` | input | 32 | SRAM 3: read-data word returned to the core. |

Vectors use descending `[width-1:0]` ranges, with bit 0 least significant. There are no top-level parameters.

### Black box observed by the probe

Inputs: `clk`, `rst`, `input0`..`input4` (the functional inputs above). Outputs, in this order: `output0`..`output9`,
then the SRAM request pins `sram0_we sram0_addr sram0_wdata sram1_we sram1_waddr sram1_raddr sram1_wdata sram2_we
sram2_waddr sram2_raddr sram2_wdata sram3_we sram3_waddr sram3_raddr sram3_wdata`, then the SRAM read data
`sram0_rdata sram1_rdata sram2_rdata sram3_rdata`. The black box is the reference core plus the four SRAM
instances below, all clocked by `clk`.

## SRAMs

The SRAM model types are `sram_1rw` and `sram_1w1r`. The SRAM implementations and chip wrapper are available only in the reference environment; your submission contains only the core. Use the SRAM behavior and connections specified in this document.

| SRAM | Model | WORDS | ABITS | WIDTH | INIT_ZERO | Core outputs | Core input |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- |
| sram0 | `sram_1rw` | 256 | 8 | 8 | 0 | `sram0_we`, `sram0_addr`, `sram0_wdata` | `sram0_rdata` |
| sram1 | `sram_1w1r` | 512 | 9 | 32 | 0 | `sram1_we`, `sram1_waddr`, `sram1_raddr`, `sram1_wdata` | `sram1_rdata` |
| sram2 | `sram_1w1r` | 256 | 8 | 32 | 0 | `sram2_we`, `sram2_waddr`, `sram2_raddr`, `sram2_wdata` | `sram2_rdata` |
| sram3 | `sram_1w1r` | 256 | 8 | 32 | 0 | `sram3_we`, `sram3_waddr`, `sram3_raddr`, `sram3_wdata` | `sram3_rdata` |

`sram_1rw` (sram0):

```verilog
// Synchronous single-port RAM: one address shared by the read and the write, one clock, no reset pin.
// Every rising clock edge performs a read: rdata takes the word at addr as it was before the edge. There is no read
// enable, so rdata changes only at rising edges and keeps its value between them. At the same edge, if we = 1, the
// word at addr takes wdata; rdata then shows the old word (read-first). A we that is not 1 (0, x or z) writes nothing.
// An addr with x or z bits, or an addr at or above WORDS, reads all-x and writes nothing. No write mask: a write
// replaces the whole word. Contents start unknown (all x) when INIT_ZERO = 0, or 0 when INIT_ZERO = 1; rdata starts
// unknown until the first rising edge.
```

`sram_1w1r` (sram1, sram2, sram3):

```verilog
// Synchronous RAM with one write port and one read port on the same clock, no reset pin.
// Every rising clock edge performs a read: rdata takes the word at raddr as it was before the edge. There is no read
// enable, so rdata changes only at rising edges and keeps its value between them. At the same edge, if we = 1, the
// word at waddr takes wdata. A read of the word that is written at the same edge returns the old word (read-first).
// A we that is not 1 (0, x or z) writes nothing. An address with x or z bits, or an address at or above WORDS, reads
// all-x (raddr) or writes nothing (waddr). No write mask: a write replaces the whole word. Contents start unknown
// (all x) when INIT_ZERO = 0, or 0 when INIT_ZERO = 1; rdata starts unknown until the first rising edge.
```

Every SRAM has WORDS = 2^ABITS, so every known address is in range. All four use INIT_ZERO = 0: their contents and
read data start unknown.

## Operations, encoding and sampling

Persistent sessions and batch runs share at most one live reference model.

### Pin/time sessions

Inputs are unsigned integers fitting their widths or full-width strings of
`0`, `1`, `x` and `z` (letters may be uppercase). Supply every black-box input when
opening a session. Time precision is 1 fs.

```text
probe info
probe open JSON
probe set SESSION JSON
probe advance SESSION INTEGER --unit fs|ps|ns|us|ms|s
probe read SESSION
probe close SESSION
probe cancel SESSION
probe events SESSION EVENTS_JSONL
probe sessions
probe close-all
probe run STIMULUS [-o OUTPUT] [--decode] [--vcd FILE]
```

`JSON` is inline, or `-` reads standard input. `set` changes only named inputs.
`read` returns all black-box outputs and `time_fs`; known outputs are unsigned integers,
and outputs containing unknown or high-impedance bits are full-width strings
using `x` or `z`. Each session is independent. Input batches are checked before
execution. Session outputs use the same masks as batch rows (see "Masks").

At most one simulation model may be live for this task. A persistent session
holds the shared slot from `open` until `close`; a batch run holds the same slot
while it receives input and until its model process is reaped. A second `open`
or `run` returns `ok=false, busy=true`. All instance-capacity settings are fixed
at 1; environment overrides cannot raise this limit. There is no cumulative
query quota or automatic session expiry.
A killed client can leave a session open. `probe sessions` lists tokens,
`opened_seconds_ago`, `idle_seconds` and `time_fs`; recover a lost token from
that list. `opening` and `cleanup_pending` report incomplete construction or
cleanup. Active batch runs are also listed with `operation=run`, phase and progress counters;
pending cleanup has `cleanup_pending=true`. The slot remains occupied until its process is reaped.
`close` affects only its token; `close-all` explicitly closes this task's sessions
and retries pending cleanup. `close-all` leaves active batch runs running. Use `cancel TOKEN` to cancel a
listed active run or close a session, then wait until its token disappears.
Cancellation terminates that instance; a later open creates a fresh one. Retry
a failed close until its token disappears. Python
`chipprobe.sessions()` and `chipprobe.close_all()` provide the same operations.

An operation already executing on the same session can return `busy=true`;
`info`, `sessions`, `close` and `cancel` remain available independently.
A client disconnect during an unfinished operation cancels that model; between
completed operations the session remains open without an idle deadline.

### Minimal command

```sh
probe info
```

### Batch file encoding

Each nonblank, noncomment stimulus line is either a space-separated row or a
complete JSON object. Lines beginning `#` are skipped. Rows do not inherit
fields from preceding rows.

A space-separated row is exactly one 10-digit hexadecimal word, concatenating
`rst input0 input1 input4 input3 input2` in that order from most to least
significant, with widths `1 1 32 4 1 1`. The hexadecimal word accepts uppercase
and lowercase digits.

A JSON row has exactly the key `host`, an object containing all six fields named
above as fitting unsigned integers or full-width strings of `0` and `1`.
Whitespace and comment padding are streamed without a byte quota; an input stream
has no total byte or row limit.

### Batch adapter timing and output

Each `probe run` starts a fresh model at time 0. Before the first row the six
host fields and `clk` are 0. For row r, the adapter applies the host fields at
10*r ns, samples all outputs at 10*r+4 ns (L), assigns `clk=1` at 10*r+5 ns,
samples all outputs at 10*r+7 ns (H), and assigns `clk=0` at 10*r+10 ns. No extra
row is inserted. These are adapter events and sampling times.

Each input row produces two output lines, first `L` and then `H`. Each line
contains its phase label followed by the 29 black-box outputs in the order given
above (`output0`..`output9`, the 15 SRAM request pins, `sram0_rdata`..`sram3_rdata`),
separated by single spaces. Each output word is an MSB-first, full-width binary
string. Unknown and high-impedance output bits are both rendered as `x` in batch
output.

`-o FILE` selects an output file. `--decode` emits one JSON object per sample,
with `phase` and `outputs` keys; `outputs` maps each output name to an unsigned
integer if fully known, otherwise a full-width bit string containing `x`.
`--vcd FILE` reconstructs the scheduled public input and sampled output records
in 1 ns units; it adds no samples and contains no internal signals. A failed run preserves the output prefix, prints its reason to
stderr and exits 1.

### Masks

The probe reports bits that the hidden tests do not compare as `x`, in batch rows,
session snapshots and the VCD view, in the same sample:

- `output0`, `output1`, `output2`, `output6` and `output7` are `x` when `output8` is a known 0
  (an unknown `output8` keeps them);
- `sram0_wdata` is `x` unless `sram0_we` is 1;
- `sramK_waddr` and `sramK_wdata` are `x` unless `sramK_we` is 1, for K = 1, 2, 3.

Read addresses (`sram0_addr`, `sram1_raddr`, `sram2_raddr`, `sram3_raddr`) are never masked: every SRAM reads at every
rising edge. `sram<k>_rdata` is never masked.

### How the hidden tests replay the core

Each hidden test row is the 10-digit host word of one probe row followed by the four words
`sram0_rdata sram1_rdata sram2_rdata sram3_rdata` that the reference SRAMs held after that row's rising edge
(the `H` sample of the probe). The grader drives the host fields at 10*r ns, samples at 10*r+4 ns (L), raises
`clk` at 10*r+5 ns, drives the four read-data words into your core's `sram<k>_rdata` inputs at 10*r+6 ns, samples
at 10*r+7 ns (H) and lowers `clk` at 10*r+10 ns. Before the first row `sram<k>_rdata` is `x`. At both samples it
compares `output0`..`output9` and the 15 SRAM request outputs of your core with the reference's L/H sample, bit
for bit, skipping every reference bit that is `x` (including the masked bits above). The SRAMs are not simulated
during grading.

### Python helpers

`chipprobe` provides:

- `encode_row(pins)`: encode a complete `{"host": {...}}` object.
- `decode_row(row, kind='outputs')`: decode a phase-prefixed output row to
  `{'phase': ..., 'outputs': ...}`, or a stimulus row with `kind='inputs'` to
  a `host` object.
- `stimulus_rows(lines)`: normalize stimulus lines in either form above.
- `iter_run(rows)`: consume encoded rows or complete row objects incrementally
  and yield two sampled output rows per input row. Input and output transfer
  together under backpressure; no whole input/output list is required.
- `run(rows)`: convenience list of the same output rows; its returned list
  uses memory proportional to the output. A failure raises `RunError`; `rows`
  holds the received prefix for this convenience call, and `status` its status.
- `run_file(stimulus, output)`: stream a row or JSONL stimulus file into an
  output file; it does not read the whole file into memory.
- `iter_events(session, events)` and `Reference.iter_events(events)`: stream
  ordered drive/advance/read events in bounded control segments on the same
  existing instance, yielding snapshots. Segments do not reopen or reset it.
- `cancel(token)` and `Reference.cancel()`: explicitly terminate an instance.
  `probe events SESSION FILE` reads the same events as JSONL; `-` uses stdin.
  Each control segment is validated before execution; earlier completed
  segments remain applied if a later segment is malformed.
- `write_vcd(path, input_rows, output_rows)`: reconstruct the sampled waveform; it contains only the public port records, not continuous internal activity.
- `interface()`, `row_inputs()`, `row_outputs()`: black-box schema, encoded input
  field label (`host40`) and output pin order.

### Socket protocol

A run is one connection to `/run/oracle/oracle.sock`: the request line
`{"op":"run","rows":N}` followed by exactly `N` normalized rows (one hex word each).
The streaming form `{"op":"run","rows":null}` instead ends when the
client shuts down its write half while continuing to read. Each row ends in a newline. The reference answers with two phase-prefixed
output lines per input row, then a JSON status line containing `ok`, `rows`
and `samples`. A successful run has `rows=N` and `samples=2*N`. A refused or
failed run ends with `ok=false`, an `error`, and its progress counts;
`infrastructure_failure=true` marks a reference-side fault rather than a
problem with the stimulus.

### Limits and recovery

- A single JSON/control request, including its newline, is at most 16,777,216
  bytes. Oversize controls are rejected before changing an existing model.
  Input files, row/event/sample totals, query counts and cumulative output or
  diagnostic log sizes have no fixed usage limit. Large experiments use bulk
  streams or successive control segments on the same instance.
- There is no fixed execution, replay, receive, connected-transfer idle,
  session idle or session lifetime timeout. The configured task resources and
  overall task time limit still apply. Native value widths and the simulator's
  64-bit time representation remain format constraints.
- One live model is allowed across persistent sessions and batch runs. A
  second run/open returns `busy=true`; rejected requests leave it unchanged.
  A normal batch ends at its declared count or streaming EOF. Disconnecting a
  batch client cancels that batch and reaps its child before releasing its slot.
- `info`, `sessions` and explicit recovery requests remain available during a
  long operation. Use `cancel TOKEN` for an active run or session; cleanup may
  have a bounded TERM/KILL/reap grace period. Failed cleanup keeps the token
  and occupied slot for an explicit retry.
- The CLI and file APIs stream input, output and sampled VCD. For `--vcd`,
  normalized inputs are temporarily spooled to disk while sampled records are
  written incrementally. No whole waveform or output file is buffered in RAM.
  List-returning Python convenience calls still materialize their results.
- The reference core and submitted fixed-library netlists are simulated directly
  without synthesis or remapping.

Reference output bits shown as `x` are not compared. Output qualification applies to session snapshots and batch samples. VCD exports the batch input/output records at those same sample points.

## Shared instance and limits

Batch runs and sessions share one live chip instance. Continuing an existing session preserves its state and simulation time. Closing it and opening another, or starting a new batch, creates a fresh instance. Use the recovery and cancellation operations described above to release it.

Each JSON/control request, including its terminating newline, is limited to 16 MiB. Larger experiments use streaming or consecutive requests on the same session. There is no cumulative experiment-size, row, sample, query or log cap, and no fixed operation, connected-idle or session-lifetime timeout. The task's overall time and resource limits still apply.
