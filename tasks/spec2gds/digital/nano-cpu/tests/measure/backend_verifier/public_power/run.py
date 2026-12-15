"""Public, deterministic gate workload. Run with a trusted exported gate netlist."""
import argparse
import signal
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import public_sim
import workload


def capture(netlist, library, destination):
    config = json.loads((HERE / 'profile.json').read_text())
    period = round(config['period_ns'] * 1000)
    if period <= 0 or period % 2:
        raise ValueError("the test requires an integral half period in ps")
    os.environ["CF_GATE_LIB"] = str(library.resolve(strict=True))
    netlist = netlist.resolve(strict=True)
    destination = destination.resolve()
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        (work/'src').mkdir()
        (work/'src/net.v').symlink_to(netlist)
        old = Path.cwd()
        try:
            os.chdir(work)
            with public_sim.simulate(config, workload, period_ps=period) as dut:
                workload.run(dut, period_ps=period)
                cycles = dut.finish()
            start = dut.start * period
            finish = start + cycles * period
            stamp = None
            with open('activity.vcd','rb') as src, destination.open('xb') as out:
                for line in src:
                    if line.startswith(b'#'):
                        stamp = int(line[1:])
                        if stamp < start or stamp > finish:
                            if stamp < start:
                                raise ValueError("waveform started before measurement")
                            break
                        line = b'#%d\n' % (stamp-start)
                    out.write(line)
                if stamp is None or stamp < finish:
                    raise ValueError("incomplete waveform")
        finally:
            os.chdir(old)
    return dict(workload=config['id'], cycles=cycles, period_ns=period/1000,
                phase_cycles=dict(reset=dut.reset_cycles, warmup=dut.start-dut.reset_cycles,
                                 measurement=cycles, flush=dut.cycles-dut.start-cycles),
                total_cycles=dut.cycles, warmup_cycles=dut.start, duration_ns=cycles*period/1000,
                netlist_sha256=hashlib.sha256(netlist.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('netlist', type=Path)
    parser.add_argument('--library', type=Path, default=Path('/opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v'))
    parser.add_argument('--out', type=Path, default=Path('activity.vcd'))
    args = parser.parse_args()
    # CLI resource protection, independent of the candidate's clock count.
    def timed_out(signum, frame):
        raise TimeoutError("power simulation wall time exhausted; measurement incomplete")
    signal.signal(signal.SIGALRM, timed_out)
    signal.alarm(json.loads((HERE / 'profile.json').read_text())['resource_timeout_seconds'])
    try:
        result = capture(args.netlist, args.library, args.out)
    finally:
        signal.alarm(0)
    for event, cycle in [('begin',0),('end',result['cycles'])]:
        print('POWER_WINDOW='+json.dumps(dict(event=event,cycle=cycle,time_ns=0 if not cycle else result['duration_ns'])))
    print(json.dumps(result, sort_keys=True))
