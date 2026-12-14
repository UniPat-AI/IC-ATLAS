"""Actual per-port current/power/energy audits with no guessed loading limits."""
import hashlib
import json
import math
from pathlib import Path


def positive_area(pa, pb, duration):
    """Exact positive area of a linear sampled-power segment (same v6 formula)."""
    if not all(math.isfinite(v) for v in (pa, pb, duration)) or duration < 0:
        raise ValueError('Positive-area endpoints/duration must be finite, duration nonnegative')
    if pa >= 0 and pb >= 0:
        return duration * (pa+pb)/2
    if pa <= 0 and pb <= 0:
        return 0.0
    peak = max(abs(pa), abs(pb))
    fraction = (max(pa,pb)/peak)/(abs(pa)/peak+abs(pb)/peak)
    return duration * max(pa,pb) * fraction/2


def read_audit(path, binding, *, endpoint=None, kind=None, window=None,
               expected_points=None, expected_scale=None, first_sample_max=1e-12):
    """Read wr_singlescale columns: scale, V0,I0,V1,I1,... .

    kind defaults to transient when endpoint is given, otherwise single-point
    dc. dc_sweep validates all finite sweep rows without integrating temperature
    or another DC scale as time. window clips/interpolates a transient interval.
    current_scale=-1 is available for a separate external-source audit binding.
    """
    kind = kind or ('transient' if endpoint is not None else 'dc')
    if kind not in ('transient', 'dc', 'dc_sweep'):
        raise ValueError('Unsupported port audit scale')
    path = Path(path)
    rows = []
    width = 1 + 2 * len(binding['channels'])
    if width < 3 or len({c['port'] for c in binding['channels']}) != len(binding['channels']):
        raise ValueError('Empty/ambiguous audit channels')
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        row = [float(v) for v in line.split()]
        if len(row) != width or not all(math.isfinite(v) for v in row):
            raise ValueError('Malformed/nonfinite port voltage-current audit')
        rows.append(row)
    if not rows:
        raise ValueError('Missing actual audit samples')
    original_rows = rows
    observed_bounds = [rows[0][0], rows[-1][0]]
    if expected_points is not None and len(rows) != expected_points:
        raise ValueError('Incomplete audit point count')
    if expected_scale is not None and any(abs(a-b) > 1e-10 * max(1, abs(b))
                                          for a, b in zip(observed_bounds, expected_scale)):
        raise ValueError('Incomplete audit sweep bounds')
    duration = None
    if kind == 'dc':
        if len(rows) != 1 or window is not None:
            raise ValueError('DC audit requires exactly one actual operating point')
    elif kind == 'dc_sweep':
        if len(rows) < 2 or window is not None or any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
            raise ValueError('Invalid DC sweep audit')
    else:
        if endpoint is None or not math.isfinite(endpoint) or endpoint <= 0:
            raise ValueError('Transient audit needs a positive finite endpoint')
        if not math.isfinite(first_sample_max) or first_sample_max < 0:
            raise ValueError('Explicit first-sample bound must be finite and nonnegative')
        requested_lower, upper = window if window is not None else (0.0, endpoint)
        lower = requested_lower if window is not None else rows[0][0]
        if not 0 <= requested_lower <= lower < upper <= endpoint:
            raise ValueError('Invalid transient integration window')
        if (len(rows) < 10 or rows[0][0] > lower + 1e-12
                or window is None and not 0 <= rows[0][0] <= first_sample_max
                or abs(rows[-1][0] - endpoint) > endpoint * 1e-10
                or any(a[0] > b[0] for a, b in zip(rows, rows[1:]))):
            raise ValueError('Incomplete/nonmonotonic input audit')

        def boundary(t):
            exact = [r for r in original_rows if r[0] == t]
            if exact:
                return exact[-1]
            for a, b in zip(original_rows, original_rows[1:]):
                if a[0] < t < b[0]:
                    f = (t - a[0]) / (b[0] - a[0])
                    return [t] + [x + f * (y-x) for x, y in zip(a[1:], b[1:])]
            if abs(original_rows[-1][0] - t) <= endpoint * 1e-10:
                return [t] + original_rows[-1][1:]
            if abs(original_rows[0][0] - t) <= 1e-12:
                return [t] + original_rows[0][1:]
            raise ValueError('Audit does not cover an integration boundary')
        rows = [r for r in rows if lower <= r[0] <= upper]
        if not any(r[0] == lower for r in rows): rows.insert(0, boundary(lower))
        if not any(r[0] == upper for r in rows): rows.append(boundary(upper))
        duration = upper - lower
    ports = {}
    for i, channel in enumerate(binding['channels']):
        scale = channel.get('current_scale', 1)
        if scale not in (-1, 1):
            raise ValueError('Current orientation must be explicit +1 or -1')
        voltages = [r[1 + 2 * i] for r in rows]
        currents = [scale * r[2 + 2 * i] for r in rows]
        powers = [v * a for v, a in zip(voltages, currents)]
        # Statistics retain all actual inclusive boundary rows, including
        # duplicate-time jumps. Only synthesized window endpoints need P interpolation.
        if duration is not None:
            for k in [0, len(rows)-1]:
                t = rows[k][0]
                if any(r[0] == t for r in original_rows): continue
                for a, b in zip(original_rows, original_rows[1:]):
                    if a[0] < t < b[0]:
                        pa = scale * a[1 + 2*i] * a[2 + 2*i]
                        pb = scale * b[1 + 2*i] * b[2 + 2*i]
                        powers[k] = pa + (pb-pa) * (t-a[0]) / (b[0]-a[0])
                        break
        if not all(math.isfinite(p) for p in powers):
            raise ValueError('Nonfinite instantaneous input power')
        energy = positive = negative = charge = 0.0
        if duration is not None:
            # Integrate each original positive-duration adjacent segment.
            # This preserves the incoming value at an upper-boundary jump and
            # the outgoing value at a lower-boundary jump without inventing area.
            for a, b in zip(original_rows, original_rows[1:]):
                span = b[0] - a[0]
                if span <= 0: continue
                start, stop = max(a[0], lower), min(b[0], upper)
                if stop <= start: continue
                f0, f1 = (start-a[0])/span, (stop-a[0])/span
                ia, ib = scale*a[2 + 2*i], scale*b[2 + 2*i]
                pa, pb = a[1 + 2*i]*ia, b[1 + 2*i]*ib
                p0, p1 = pa+(pb-pa)*f0, pa+(pb-pa)*f1
                dt = stop-start
                segment = dt * (p0+p1)/2
                positive_segment = positive_area(p0, p1, dt)
                energy += segment
                positive += positive_segment
                negative += segment-positive_segment
                charge += dt*((ia+(ib-ia)*f0)+(ia+(ib-ia)*f1))/2
        ports[channel['port']] = {'minimum_voltage_v': min(voltages), 'maximum_voltage_v': max(voltages),
            'minimum_current_a': min(currents), 'maximum_current_a': max(currents),
            'maximum_absolute_current_a': max(map(abs, currents)),
            'minimum_power_into_dut_w': min(powers), 'maximum_power_into_dut_w': max(powers),
            'signed_energy_into_dut_j': energy if duration is not None else None,
            'positive_energy_into_dut_j': positive if duration is not None else None,
            'negative_energy_into_dut_j': negative if duration is not None else None,
            'mean_current_into_dut_a': charge / duration if duration is not None else math.fsum(currents)/len(rows),
            'mean_power_into_dut_w': energy / duration if duration is not None else math.fsum(powers)/len(rows)}
    residuals = [math.fsum(c.get('current_scale', 1) * row[2 + 2*i]
                           for i, c in enumerate(binding['channels'])) for row in rows]
    kcl = {'scope': 'sum of actual measured DUT port-group currents; diagnostic only',
           'maximum_absolute_residual_a': max(map(abs, residuals)),
           'minimum_residual_a': min(residuals), 'maximum_residual_a': max(residuals),
           'mean_residual_a': math.fsum(p['mean_current_into_dut_a'] for p in ports.values()),
           'functional_limit_applied': False,
           'interpretation': 'Unmetered model-global or substrate paths, rshunt, truncation and solver residuals require independent attribution'}
    totals = {'mean_power_into_dut_w': math.fsum(p['mean_power_into_dut_w'] for p in ports.values())}
    for field in ['signed_energy_into_dut_j', 'positive_energy_into_dut_j', 'negative_energy_into_dut_j']:
        totals[field] = math.fsum(p[field] for p in ports.values()) if duration is not None else None
    return {'schema': 'spec-gds-port-current-energy-audit-v1', 'samples': len(rows),
            'observed_trace_scale_bounds': observed_bounds,
            'first_sample_max_s': first_sample_max if kind == 'transient' else None,
            'unobserved_initial_interval_s': [0, observed_bounds[0]] if kind == 'transient' and observed_bounds[0] > 0 else None,
            'requested_window_s': list(window) if window is not None else ([0, endpoint] if kind == 'transient' else None),
            'window_s': [rows[0][0], rows[-1][0]] if duration is not None else None,
            'kind': kind, 'DC_operating_point': kind == 'dc', 'ports': ports, 'totals': totals,
            'port_current_KCL_diagnostic': kcl,
            'audit_scope': binding.get('audit_scope', 'submitted_DUT_ports'),
            'file_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
            'positive_current_direction': binding.get('positive_current_direction', 'external fixture into submitted DUT'),
            'voltage_reference': binding.get('voltage_reference', 'simulator node 0'),
            'integration': 'original positive-duration adjacent sampled-power segments clipped to window; duplicate-time jumps have zero area; direct P interpolation and exact zero-crossing split',
            'non_time_mean': 'arithmetic across actual DC points' if kind != 'transient' else None,
            'limits_status': 'aggregate_positive_energy_is_scored;_no_separate_port_loading_or_KCL_limit',
            'functional_limit_applied': False}


def publish(audits, binding):
    import os
    result = {'schema': 'spec-gds-complete-port-audit-v1', 'binding': binding, 'phases': audits,
              'input_loading_qualification': 'No additional per-port loading or KCL-residual limit is applied; complete aggregate positive input energy supplies the declared power metric'}
    destination = os.environ.get('PERF_AUDIT_FILE')
    if destination:
        path = Path(destination)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    # Keep complete node-bijection maps in the actual artifact, not duplicated
    # megabytes of stdout/pytest/report text for every live-oracle pass.
    keys = ['schema', 'input_sha256', 'bound_dut_sha256', 'public_port_order',
            'physical_to_exported', 'wrapper', 'instance_path', 'channels']
    compact_binding = {key: binding[key] for key in keys if key in binding}
    if 'namespace' in binding:
        compact_binding['namespace'] = {key: binding['namespace'][key]
            for key in ['source_sha256', 'output_sha256', 'exact_graph_audit']}
    summary = dict(result, binding=compact_binding, full_audit_artifact=destination)
    print('PORT_AUDIT ' + json.dumps(summary, sort_keys=True, allow_nan=False))
    return result
