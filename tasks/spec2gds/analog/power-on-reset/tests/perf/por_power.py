"""Both POR power observations from the same completed supply transient.

The legacy two-rail metric uses nominal voltage weights, not instantaneous
V(t)*I(t). The separate all-terminal metric remains in port_audit.py.
"""
import math

from por_function import read_trace


def window_mean(rows, column, start, stop):
    """Exact integral of the saved piecewise-linear current in a fixed window."""
    if not 0 <= start < stop or rows[0][0] > start or rows[-1][0] < stop:
        raise ValueError('Rail-current trace does not cover its complete fixed window')
    pieces, covered = [], []
    for left, right in zip(rows, rows[1:]):
        t0, t1 = left[0], right[0]
        if t1 < t0:
            raise ValueError('Rail-current trace has decreasing time')
        if t1 == t0:
            continue  # A duplicate-time discontinuity has zero duration.
        low, high = max(start, t0), min(stop, t1)
        if high <= low:
            continue
        y0, y1 = left[column], right[column]
        v0 = y0 + (y1-y0)*(low-t0)/(t1-t0)
        v1 = y0 + (y1-y0)*(high-t0)/(t1-t0)
        pieces.append((high-low)*(v0+v1)*0.5)
        covered.append(high-low)
    duration = stop-start
    if abs(math.fsum(covered)-duration) > duration*1e-10:
        raise ValueError('Incomplete rail-current integration window')
    result = math.fsum(pieces)/duration
    if not math.isfinite(result):
        raise ValueError('Nonfinite rail-current window mean')
    return result


def measure_rail_power(path):
    """Validate the actual 0..4 ms rail table and retain both existing windows."""
    rows = read_trace(path, 5, 0.004)  # time, avdd, dvdd, I(Vavdd), I(Vdvdd)
    values, windows = {}, {}
    for label, short, start, stop in [('static', 'st', .0025, .003),
                                     ('active', 'ac', .0019, .0021)]:
        iav = window_mean(rows, 3, start, stop)
        idv = window_mean(rows, 4, start, stop)
        power = -(3.3*iav + 1.8*idv)
        if not math.isfinite(power):
            raise ValueError('Nonfinite nominal-voltage-weighted rail power')
        values.update({'supply_ramp_power.iav_'+short:iav,
                       'supply_ramp_power.idv_'+short:idv,
                       'supply_ramp_power.i_avdd_'+label:-iav,
                       'supply_ramp_power.i_dvdd_'+label:-idv,
                       'supply_ramp_power.p_'+label:power})
        windows[label] = {'start_seconds':start, 'stop_seconds':stop,
                          'iav_mean_a':iav, 'idv_mean_a':idv, 'power_w':power}
    return {'schema':'ams.por.actual-rail-vector-power.v1',
            'trace_columns':['time', 'avdd', 'dvdd', 'I(Vavdd)', 'I(Vdvdd)'],
            'samples':len(rows), 'endpoint_seconds':rows[-1][0],
            'formula':'-(3.3*mean(I(Vavdd)) + 1.8*mean(I(Vdvdd)))',
            'integration':'piecewise-linear saved currents; clipped exact fixed window endpoints',
            'instantaneous_voltage_weighting':False, 'positive_power_clipping':False,
            'same_supply_transient_as_function_and_all_port_power':True,
            'legacy_native_scalar_metrics_are_diagnostic':True,
            'windows':windows}, values
