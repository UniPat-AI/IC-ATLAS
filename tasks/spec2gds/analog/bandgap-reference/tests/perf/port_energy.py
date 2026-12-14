"""Integrate delivered input energy at every disclosed nonzero-voltage source.

Trace columns contain -V(source+ , source-)*I(source), in watts. Each port's
positive part is integrated separately, so returned energy cannot cancel
energy delivered by another source or earlier in the window. Piecewise linear
power samples and exact clipped boundary interpolation define the measurement.
"""
import math
from pathlib import Path


# One shared sampled-power zero-crossing formula for DUT and fixture audits.
from port_audit import positive_area


def measure_ports(path, names, start, stop, required_end):
    if not 0 <= start < stop <= required_end:
        raise ValueError('Invalid energy window')
    positive = {name: [] for name in names}
    signed = {name: [] for name in names}
    previous, first = None, None
    with Path(path).open() as stream:
        if stream.readline().lower().split() != ['time', *names]:
            raise ValueError('Power trace is missing, duplicated or has unrecognized input-source columns')
        for index, line in enumerate(stream, 2):
            values = list(map(float, line.split()))
            if len(values) != 1 + len(names) or not all(math.isfinite(v) for v in values):
                raise ValueError('Incomplete or nonfinite power row ' + str(index))
            time, ports = values[0], values[1:]
            first = time if first is None else first
            if previous is not None:
                before, old = previous
                if time <= before:
                    raise ValueError('Power trace time must strictly increase')
                left, right = max(before, start), min(time, stop)
                if left < right:
                    for name, a, b in zip(names, old, ports):
                        vl = a + (b - a) * (left - before) / (time - before)
                        vr = a + (b - a) * (right - before) / (time - before)
                        positive[name].append(positive_area(vl, vr, right - left))
                        signed[name].append((vl + vr) * (right - left) / 2)
            previous = time, ports
    if previous is None or first > start or previous[0] < required_end - max(1e-15, required_end * 2e-6):
        raise ValueError('Power trace did not cover the required transient interval')
    by_port = {name: math.fsum(parts) / (stop - start) for name, parts in positive.items()}
    net = {name: math.fsum(parts) / (stop - start) for name, parts in signed.items()}
    total = math.fsum(by_port.values())
    if not math.isfinite(total) or total < 0:
        raise ValueError('Total delivered input power must be finite and nonnegative')
    return {'positive_total_w': total, 'positive_by_port_w': by_port, 'signed_by_port_w': net,
            'start_s': start, 'stop_s': stop, 'required_end_s': required_end,
            'return_energy_credit': False, 'topology_or_internal_nodes_required': False}
