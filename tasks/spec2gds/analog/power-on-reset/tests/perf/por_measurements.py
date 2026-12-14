"""Run both fixed POR decks and reject failed or incomplete native analyses."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from por_function import measure_traces, trip_function
from por_power import measure_rail_power
from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from process_tree import stop_tree
from gds_interface import audit_control
from ground_alias import bind_por, bind_fixture
from port_audit import read_audit, publish
from canonical_lineage import order_native_pex
import device_stress

HERE = Path(__file__).resolve().parent
DECKS = {'supply_ramp_power': 0.004, 'trip_otrip100': 0.006}
# Trip selection: the nominal trip deck at other trim codes, TT only, each in its own
# work subdirectory (trace names are fixed). Publishes trip_code<n>.sequence_ok,
# .otrip_r and .otrip_f; no power, timing or corner runs.
TRIM_CODES = (0, 2, 7)
# Global FET process corners: the same two decks with only `.lib ... <corner>`
# changed. Each corner pair runs in its own work subdirectory (trace names are
# fixed), is reduced by the same saved-vector reducers and publishes only the
# seven functional-gate quantities under `<deck>_<corner>.`; no corner power.
# Their assert_delay/reset_window also enter the two worst-case scored values,
# and their otrip_r/otrip_f the worst-case hysteresis gate.
CORNERS = ('ss', 'ff', 'sf', 'fs')
CORNER_KEYS = ('supply_ramp_power.sequence_ok', 'supply_ramp_power.outputs_ok',
               'supply_ramp_power.reset_window', 'supply_ramp_power.assert_delay',
               'trip_otrip100.sequence_ok', 'trip_otrip100.otrip_r', 'trip_otrip100.otrip_f')
# Scored timing margins: the smallest distance to either edge of the gated window
# over the five supply conditions (s). A qualified design is inside every window, so
# both margins are positive; a design that hugs an edge scores badly on that axis.
MARGIN_WINDOWS = (('assert_delay', 'assert_delay_margin', 1e-4, 5e-4),
                  ('reset_window', 'reset_window_margin', 5e-5, 3e-4))
# (per-condition quantity, published worst-case name, reduction over the five
# supply conditions): the largest assertion delay and the shortest reset pulse.
WORST_CASE_METRICS = (('assert_delay', 'worst_assert_delay', max),
                      ('reset_window', 'worst_reset_window', min))
TT_LIB = '.lib /root/.volare/sky130A/libs.tech/combined/sky130.lib.spice tt'


def sha(path):
    return file_sha256(path)


def save_record(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + '.pending')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def persist_process(export, work, name, record, prefix=''):
    path = work / (name + '.process.json')
    save_record(path, record)
    export.file(path, 'commands/' + prefix + path.name, required=True)


def preparation(command, work, export, name, env=None):
    """Same preparation command, with its real exit retained before temp cleanup."""
    log = work / (name + '.log')
    process, failure = None, None
    began = time.monotonic()
    result = {'command': list(map(str, command)), 'cwd': str(work), 'launched': False,
              'exit_code': None, 'completed': False, 'timeout_scope': 'outer performance leg'}
    persist_process(export, work, name, result)
    try:
        with log.open('w') as stream:
            process = subprocess.Popen(command, cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT)
            result.update(launched=True, pid=process.pid)
            persist_process(export, work, name, result)
            result['exit_code'] = process.wait()
            result['completed'] = True
        # Preserve the established outer PEX classification and useful lineage.
        with log.open(errors='replace') as stream:
            for line in stream:
                if line.startswith(('PEX_ERROR:', 'PEX ASLR', 'PERF_ERROR:')):
                    print(line.rstrip(), flush=True)
        if result['exit_code'] != 0:
            raise subprocess.CalledProcessError(result['exit_code'], command)
    except BaseException as error:
        failure = {'type': type(error).__name__, 'message': str(error)[-4096:]}
        if process is not None and process.poll() is None:
            result['descendant_cleanup'] = stop_tree(process)
            process.wait(timeout=5)
        raise
    finally:
        result.update(exception=failure, elapsed_seconds=time.monotonic() - began,
                      exit_code=process.returncode if process is not None else None,
                      log_sha256=sha(log) if log.is_file() else None)
        persist_process(export, work, name, result)
        export.file(log, 'commands/' + log.name)
    return result


def worst_case_values(values):
    """Reduce already acquired values over {nominal, ss, ff, sf, fs}; no new simulation.

    A value is published only when all five conditions have its inputs. A condition
    lacks them only after its own sequence, and so its gate, has already failed.
    """
    suffixes = ('',) + tuple('_' + corner for corner in CORNERS)
    worst = {}
    for metric, name, pick in WORST_CASE_METRICS:
        observed = [values.get(f'supply_ramp_power{suffix}.{metric}') for suffix in suffixes]
        if None not in observed:
            worst['supply_ramp_power.' + name] = pick(observed)
    for metric, name, low, high in MARGIN_WINDOWS:
        observed = [values.get(f'supply_ramp_power{suffix}.{metric}') for suffix in suffixes]
        if None not in observed:
            worst['supply_ramp_power.' + name] = min(min(value - low, high - value) for value in observed)
    rising = [values.get(f'trip_otrip100{suffix}.otrip_r') for suffix in suffixes]
    falling = [values.get(f'trip_otrip100{suffix}.otrip_f') for suffix in suffixes]
    if None not in rising + falling:
        worst['trip_otrip100.worst_hysteresis'] = min(r - f for r, f in zip(rising, falling))
    return worst


def trim_deck_text(text, code):
    """The nominal trip deck with only the three trim-code sources changed."""
    for bit in range(3):
        text, count = re.subn(rf'(?m)^(Vvotrip{bit} \S+ 0 DC )\S+',
                              lambda m: m.group(1) + ('1.8' if code >> bit & 1 else '0.0'), text)
        if count != 1:
            raise ValueError('Trim-code source differs from the nominal trip deck')
    return text


def corner_deck_text(nominal, text, corner):
    """A corner deck may differ from its nominal deck only in line 1 and `.lib`."""
    a, b = nominal.split('\n'), text.split('\n')
    if (len(a) != len(b) or a.count(TT_LIB) != 1
            or b[a.index(TT_LIB)] != TT_LIB[:-2] + corner
            or any(x != y for i, (x, y) in enumerate(zip(a, b)) if i not in (0, a.index(TT_LIB)))):
        raise ValueError(f'corner {corner} deck differs from its nominal deck beyond the .lib section')
    return text


def native(deck, work, timeout, export, corner=None):
    prefix = '' if corner is None else f'corner_{corner}/'
    log = work / f'{deck}.measlog'
    generated = work / f'{deck}_ours.spice'
    dut = work / 'dut.spice'
    began = time.monotonic()
    process, code, failure = None, None, None
    result = {'command': ['ngspice', '-b', generated.name], 'cwd': str(work),
              'timeout_seconds': timeout, 'expected_endpoint_seconds': DECKS[deck],
              'launched': False, 'exit_code': None, 'timed_out': False,
              'required_analysis_complete': False}
    try:
        result.update(deck_sha256=sha(generated), dut_sha256=sha(dut), corner=corner or 'tt')
        export.file(generated, 'inputs/' + prefix + generated.name, required=True)
        if corner is None:
            export.file(dut, 'inputs/dut.spice', hash_only=True)
        persist_process(export, work, deck, result, prefix)
        with log.open('w') as stream:
            process = subprocess.Popen(result['command'], cwd=work, stdout=stream,
                                       stderr=subprocess.STDOUT, start_new_session=True)
            result.update(launched=True, pid=process.pid)
            persist_process(export, work, deck, result, prefix)
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                code = 124
                result['timed_out'] = True
        # This is the existing endpoint predicate, also retained on parse failure.
        try:
            endpoint = parse(log.read_text(errors='replace')).get('analysis_final_time')
            result['analysis_final_time'] = endpoint
            result['required_analysis_complete'] = (
                code == 0 and endpoint is not None and abs(endpoint - DECKS[deck]) <= DECKS[deck] * 1e-10)
        except (ValueError, OSError) as error:
            result['analysis_error'] = {'type': type(error).__name__, 'message': str(error)[-4096:]}
    except BaseException as error:
        failure = {'type': type(error).__name__, 'message': str(error)[-4096:]}
        if process is not None and process.poll() is None:
            result['descendant_cleanup'] = stop_tree(process)
            process.wait(timeout=5)
        raise
    finally:
        result.update(exit_code=code, native_returncode=process.returncode if process is not None else None,
                      elapsed_seconds=time.monotonic() - began, exception=failure,
                      log_sha256=sha(log) if log.is_file() else None)
        persist_process(export, work, deck, result, prefix)
        export.file(log, 'commands/' + prefix + log.name)
    return result


def export_final_evidence(work, record, export, metrics_path):
    """One 60 MiB archive, an explicit diagnostic list, and fail-closed essentials."""
    error = sys.exc_info()[1]
    if error is not None:
        record.update(complete=False, exception={'type': type(error).__name__, 'message': str(error)[-8192:]})
    record['evidence_directory'] = str(export.path)
    complete = record.get('complete') is True
    simulated = complete and not record.get('candidate_function_failed', False)
    try:
        # A future may fail before the aggregate assignment; independent receipts survive.
        for deck in DECKS:
            process_file = work / (deck + '.process.json')
            if process_file.is_file():
                record['native'][deck] = json.loads(process_file.read_text())
            export.file(process_file, 'commands/' + process_file.name, required=simulated)
            export.file(work / (deck + '_ours.spice'), 'inputs/' + deck + '_ours.spice', required=simulated)
            export.file(work / (deck + '.measlog'), 'commands/' + deck + '.measlog')
        dut = work / 'dut.spice'
        if dut.is_file():
            export.json({'path': str(dut), 'sha256': sha(dut)}, 'inputs/dut.identity.json')
            export.file(dut, 'inputs/dut.spice', hash_only=True)
        elif simulated:
            raise EvidenceError('Completed POR invocation has no actual DUT input')
        if metrics_path is not None:
            export.file(metrics_path, 'metrics.txt', required=complete)
        else:
            export.text(''.join(f'{key}={value:.17g}\n' for key, value in sorted(record.get('metrics', {}).items())),
                        'metrics.txt', required=True)
        # Required functional vectors fit the fixed limit on qualified historical data.
        for name in ('supply_ramp_power_0.data', 'supply_ramp_outputs.data', 'trip_otrip100_trace.data',
                     'supply_ramp_rails.data'):
            export.file(work / name, 'traces/' + name, required=simulated)
        # Corner decks are functional evidence too: records, decks, logs and the
        # three function traces are retained before any optional diagnostic.
        for corner in CORNERS:
            cdir, prefix = work / f'corner_{corner}', f'corner_{corner}/'
            for deck in DECKS:
                process_file = cdir / (deck + '.process.json')
                if process_file.is_file():
                    record.setdefault('corner_native', {}).setdefault(corner, {})[deck] = json.loads(process_file.read_text())
                export.file(process_file, 'commands/' + prefix + process_file.name, required=simulated)
                export.file(cdir / (deck + '_ours.spice'), 'inputs/' + prefix + deck + '_ours.spice', required=simulated)
                export.file(cdir / (deck + '.measlog'), 'commands/' + prefix + deck + '.measlog')
            for name in ('supply_ramp_power_0.data', 'supply_ramp_outputs.data', 'trip_otrip100_trace.data'):
                export.file(cdir / name, 'traces/' + prefix + name, required=simulated)
        # The nominal device-voltage tables are reduced in place; only their hashes are kept.
        for path in sorted(work.glob(device_stress.PREFIX + '_*.data')):
            export.file(path, 'traces/' + path.name, hash_only=True)
        if (work / 'device_voltage_plan.json').is_file():
            export.file(work / 'device_voltage_plan.json', 'diagnostics/device_voltage_plan.json')
        # Large all-port tables are diagnostics; manifests expose truncation/hash-only retention.
        for name in ('port_audit_supply_ramp_power.data', 'port_audit_trip_otrip100.data'):
            if (work / name).is_file():
                export.file(work / name, 'diagnostics/' + name)
        for name in ('pex.spice', 'ordered_pex.spice'):
            if (work / name).is_file():
                export.file(work / name, 'inputs/' + name, hash_only=True)
            for suffix in ('.extraction.json', '.interface.json', '.physical_ports.json', '.capacitance_audit.json',
                           '.topology_preservation.json', '.transform.actual.json'):
                source = work / (name + suffix)
                if source.is_file():
                    export.file(source, 'extraction/' + source.name)
        # Only this named extraction-proof allowlist, never recursive copies or raw globs.
        for directory in sorted(work.glob('pex.spice.extraction.*')):
            if directory.is_dir():
                for name in ('receipt.json', 'pre_rc.ext', 'physical_ports.json', 'candidate.interface.json',
                             'capacitance_audit.json', 'topology_preservation.json', 'extract.log',
                             'topology_guard.log', 'capacitance_guard.log'):
                    source = directory / name
                    if source.is_file():
                        export.file(source, 'extraction/' + directory.name + '/' + name)
    except BaseException as failure:
        record.update(complete=False, evidence_error={'type': type(failure).__name__, 'message': str(failure)[-8192:]})
        raise
    finally:
        save_record(work / 'measurement.actual.json', record)
        if metrics_path is not None:
            save_record(Path(str(metrics_path) + '.completion.json'), record)
        export.file(work / 'measurement.actual.json', 'measurement.actual.json', required=True)
        export.finish(state='complete' if record.get('complete') is True else 'failed',
                      required_analysis_complete=record.get('complete') is True,
                      candidate_function_failed=record.get('candidate_function_failed', False),
                      exception=record.get('exception'), evidence_error=record.get('evidence_error'))


def main():
    export = AuditArchive(archive_directory('por-' + os.environ.get('PERF_AUDIT_ROLE', 'selfcheck')))
    record = {'complete': False, 'native': {}, 'role': os.environ.get('PERF_AUDIT_ROLE', 'public_selfcheck')}
    try:
        return measure(export, record)
    except BaseException as error:
        record.update(complete=False, exception={'type': type(error).__name__, 'message': str(error)[-8192:]},
                      evidence_directory=str(export.path))
        if os.environ.get('PERF_METRICS'):
            save_record(Path(str(Path(os.environ['PERF_METRICS']).resolve()) + '.completion.json'), record)
        export.json(record, 'measurement.actual.json')
        export.finish(state='failed', required_analysis_complete=False, exception=record['exception'])
        raise
    finally:
        print('POR retained evidence: ' + str(export.path), flush=True)


def parse(log):
    values = {}
    for line in log.splitlines():
        match = re.match(r'\s*([A-Za-z_][A-Za-z_0-9]*)\s*[=:]\s*([-+0-9.eE]+)(?:\s|$)', line)
        if not match:
            continue
        key, value = match.groups()
        # Only the explicit public measurements; no solver resource chatter.
        if key not in {'avdd_trip', 'por_assert', 'por_release', 'por_assert2', 'por_release2',
                       'assert_delay', 'reset_window', 'glitch_window', 'p_active', 'p_static',
                       'iav_st', 'idv_st', 'iav_ac', 'idv_ac', 'i_avdd_static', 'i_dvdd_static',
                       'i_avdd_active', 'i_dvdd_active', 'otrip_r', 'otrip_f', 'analysis_final_time'}:
            continue
        if key in values:
            raise ValueError(f'Duplicate measurement {key}')
        value = float(value)
        if not math.isfinite(value):
            raise ValueError(f'Nonfinite measurement {key}')
        values[key] = value
    return values


def measure(export, record):
    args = sys.argv[1:]
    if args and args[0] == '--pex':
        args.pop(0)  # Compatibility flag; inputs are always submitted GDS.
    if len(args) > 1:
        raise ValueError('Usage: run_perf.sh [--pex] [layout.gds]')
    path = Path(args[0] if args else '/app/layout.gds').resolve()
    if path.suffix.lower() not in ('.gds', '.gdsii'):
        raise ValueError('Only GDS input is accepted; source netlists are not submissions')
    if not path.is_file():
        raise ValueError(f'Missing input {path}')
    metrics_path = Path(os.environ['PERF_METRICS']).resolve() if os.environ.get('PERF_METRICS') else None
    if metrics_path:
        metrics_path.unlink(missing_ok=True)
    record.update(input=str(path), input_sha256=sha(path), mode='GDS-only')
    export.json({'input': str(path), 'input_sha256': record['input_sha256'],
                 'role': record['role'], 'mode': record['mode']}, 'input.json')
    with tempfile.TemporaryDirectory(prefix='por-measure-') as directory:
        work = Path(directory)
        try:
            shutil.copytree(HERE / 'tb', work, dirs_exist_ok=True)
            netlist = work / 'pex.spice'
            ports = [p for line in (HERE / 'tb/ports.txt').read_text().splitlines()
                     for p in line.split('#', 1)[0].split()]
            env = dict(os.environ, PEX_PORTS=' '.join(ports))
            preparation(['bash', str(HERE / 'extract_pex.sh'), str(path), str(netlist)],
                        work, export, 'extract_pex', env=env)
            ordered = work / 'ordered_pex.spice'
            record['native_pex_ordering'] = order_native_pex(netlist, ordered)
            binding = bind_por(ordered, work / 'dut.spice', ports)
            record['binding'] = binding
            # Rated-device terminal nets of the actual simulated DUT, saved only in
            # the nominal supply deck; reduced after the run (no new simulation).
            device_plan = device_stress.plan(work / 'dut.spice', binding)
            save_record(work / 'device_voltage_plan.json',
                        {key: device_plan[key] for key in ('devices', 'vectors', 'files', 'unchecked_models')})
            for deck in DECKS:
                original, conflicts = bind_fixture((work / f'{deck}.spice').read_text(), binding)
                if conflicts:
                    record.update(complete=True, candidate_function_failed=True, ideal_driver_conflicts=conflicts,
                                  metrics={'supply_ramp_power.sequence_ok': 0})
                    if metrics_path:
                        metrics_path.write_text('supply_ramp_power.sequence_ok=0\n')
                    print('Candidate function rejected: incompatible aliased external ideal drivers')
                    return
                original = original.replace('.control', '.save ' + ' '.join(v for c in binding['channels']
                    for v in (c['voltage'], c['current'])) + '\n.control', 1)
                original = original.replace('\nquit\n', '\n' + audit_control(binding, deck) + '\nquit\n')
                if deck == 'supply_ramp_power':
                    original = original.replace('.control', device_plan['save'] + '.control', 1)
                    original = original.replace('\nquit\n', '\n' + device_plan['control'] + 'quit\n', 1)
                original = '* GDS-only POR native measurement\n.include ./dut.spice\n' + original
                (work / f'{deck}_ours.spice').write_text(original)
            corner_dirs = {}
            for corner in CORNERS:
                cdir = work / f'corner_{corner}'
                cdir.mkdir()
                for name in ('dut.spice', 'por_dig.out.spice'):
                    shutil.copyfile(work / name, cdir / name)
                for deck in DECKS:
                    text = corner_deck_text((work / f'{deck}.spice').read_text(),
                                            (work / f'{deck}_{corner}.spice').read_text(), corner)
                    original, conflicts = bind_fixture(text, binding)
                    if conflicts:
                        raise ValueError(f'corner {corner}: fixture conflicts differ from the nominal deck')
                    original = original.replace('.control', '.save ' + ' '.join(v for c in binding['channels']
                        for v in (c['voltage'], c['current'])) + '\n.control', 1)
                    original = original.replace('\nquit\n', '\n' + audit_control(binding, deck) + '\nquit\n')
                    original = '* GDS-only POR native measurement\n.include ./dut.spice\n' + original
                    (cdir / f'{deck}_ours.spice').write_text(original)
                corner_dirs[corner] = cdir
            trim_failed = {}
            for code in TRIM_CODES:
                original, conflicts = bind_fixture(trim_deck_text((work / 'trip_otrip100.spice').read_text(), code), binding)
                if conflicts:
                    # Aliased trip-select lines cannot follow this code: a function failure.
                    trim_failed[code] = conflicts
                    continue
                cdir = work / f'corner_trim{code}'
                cdir.mkdir()
                for name in ('dut.spice', 'por_dig.out.spice'):
                    shutil.copyfile(work / name, cdir / name)
                original = original.replace('.control', '.save ' + ' '.join(v for c in binding['channels']
                    for v in (c['voltage'], c['current'])) + '\n.control', 1)
                original = original.replace('\nquit\n', '\n' + audit_control(binding, 'trip_otrip100') + '\nquit\n')
                original = '* GDS-only POR native measurement\n.include ./dut.spice\n' + original
                (cdir / 'trip_otrip100_ours.spice').write_text(original)
                corner_dirs[f'trim{code}'] = cdir
            timeout_file = HERE / 'tb' / 'timeout.txt'
            timeout = int(os.environ.get('PERF_TIMEOUT') or next(
                line.split('#', 1)[0].strip() for line in timeout_file.read_text().splitlines()
                if line.split('#', 1)[0].strip()))
            if not 0 < timeout <= 5400:
                raise ValueError('PERF_TIMEOUT must be positive and at most 5400 seconds')
            order = [(deck, corner) for deck in DECKS for corner in (None,) + CORNERS]
            order += [('trip_otrip100', f'trim{code}') for code in TRIM_CODES if code not in trim_failed]
            jobs = min(len(order), max(1, int(os.environ.get('PERF_JOBS', '2'))))
            with ThreadPoolExecutor(max_workers=jobs) as pool:
                futures = {(deck, corner): pool.submit(native, deck, corner_dirs[corner] if corner else work,
                                                       timeout, export, corner)
                           for deck, corner in order}
                results = {key: future.result() for key, future in futures.items()}
            record['native'] = {deck: results[(deck, None)] for deck in DECKS}
            record['corner_native'] = {corner: {deck: results[(deck, corner)] for deck in DECKS}
                                       for corner in CORNERS}
            values = {}
            for deck, endpoint in DECKS.items():
                if record['native'][deck]['exit_code'] != 0:
                    raise ValueError(f'{deck}: native exit {record["native"][deck]["exit_code"]}')
                log = (work / f'{deck}.measlog').read_text(errors='replace')
                parsed = parse(log)
                if abs(parsed.get('analysis_final_time', -1) - endpoint) > endpoint * 1e-10:
                    raise ValueError(f'{deck}: missing complete analysis endpoint')
                values.update({f'{deck}.{key}': value for key, value in parsed.items()})
            # Missing crossings are a completed circuit function failure, not a
            # numerical success and not an excuse to invent crossing times.
            trace_record, values = measure_traces(work, values)
            record.update(trace_record)
            corner_records = {}
            for corner in CORNERS:
                cdir, cvalues = corner_dirs[corner], {}
                for deck, endpoint in DECKS.items():
                    if record['corner_native'][corner][deck]['exit_code'] != 0:
                        raise ValueError(f'{deck}_{corner}: native exit {record["corner_native"][corner][deck]["exit_code"]}')
                    parsed = parse((cdir / f'{deck}.measlog').read_text(errors='replace'))
                    if abs(parsed.get('analysis_final_time', -1) - endpoint) > endpoint * 1e-10:
                        raise ValueError(f'{deck}_{corner}: missing complete analysis endpoint')
                    cvalues.update({f'{deck}.{key}': value for key, value in parsed.items()})
                corner_trace, cvalues = measure_traces(cdir, cvalues)
                for key in CORNER_KEYS:
                    if key in cvalues:
                        deck, metric = key.split('.', 1)
                        values[f'{deck}_{corner}.{metric}'] = cvalues[key]
                corner_records[corner] = {'library_section': corner, 'function': corner_trace['function'],
                                          'reset_outputs_function': corner_trace['reset_outputs_function'],
                                          'trip_function': corner_trace['trip_function']}
            record['corners'] = corner_records
            trim_records = {}
            for code in TRIM_CODES:
                if code in trim_failed:
                    values[f'trip_code{code}.sequence_ok'] = 0
                    trim_records[code] = {'passed': False, 'reasons': ['aliased external ideal drivers'], 'metrics': {}}
                    continue
                cdir = corner_dirs[f'trim{code}']
                outcome = results[('trip_otrip100', f'trim{code}')]
                if outcome['exit_code'] != 0:
                    raise ValueError(f'trip_code{code}: native exit {outcome["exit_code"]}')
                parsed = parse((cdir / 'trip_otrip100.measlog').read_text(errors='replace'))
                endpoint = DECKS['trip_otrip100']
                if abs(parsed.get('analysis_final_time', -1) - endpoint) > endpoint * 1e-10:
                    raise ValueError(f'trip_code{code}: missing complete analysis endpoint')
                trim = trip_function(cdir / 'trip_otrip100_trace.data')
                values[f'trip_code{code}.sequence_ok'] = int(trim['passed'])
                values.update({f'trip_code{code}.{key}': value for key, value in trim['metrics'].items()})
                trim_records[code] = trim
            record['trim_codes'] = trim_records
            values.update(worst_case_values(values))
            stress_record, stress_values = device_stress.reduce(device_plan, work)
            record['device_voltage_stress'] = stress_record
            values.update(stress_values)
            record['worst_case_definition'] = {
                'conditions': ('nominal',) + CORNERS,
                'supply_ramp_power.worst_assert_delay': 'max assert_delay over the five conditions (s)',
                'supply_ramp_power.worst_reset_window': 'min reset_window over the five conditions (s)',
                'trip_otrip100.worst_hysteresis': 'min otrip_r-otrip_f over the five conditions (V)',
                'published_only_when_all_five_conditions_have_the_quantity': True}
            rail_record, rail_values = measure_rail_power(work / 'supply_ramp_rails.data')
            record['rail_current_measurement'] = rail_record
            values.update(rail_values)
            audits = {deck: read_audit(work / ('port_audit_' + deck + '.data'), binding, endpoint=end, window=(0.0, end))
                      for deck, end in DECKS.items()}
            # Positive input power includes every physical DUT terminal/group,
            # including energy injected through controls, references or outputs.
            values['supply_ramp_power.p_all_ports_positive_mean'] = (
                audits['supply_ramp_power']['totals']['positive_energy_into_dut_j'] / 0.004)
            record['all_port_power_definition'] = {
                'metric': 'supply_ramp_power.p_all_ports_positive_mean',
                'window_s': [0.0, 0.004],
                'formula': 'sum_ports integral(max(Vport(t)*I_into_DUT(t),0),dt) / 0.004',
                'voltage_reference': 'simulator node0',
                'external_controller_own_power_excluded': True,
                'controller_energy_delivered_into_DUT_terminals_included': True,
                'initial_OP_precharge_energy_not_in_transient_window': True,
                'legacy_two_rail_p_active_is_diagnostic_only': True}
            record['port_current_energy_audit'] = publish(audits, binding)
            record['metrics'] = values
            record['complete'] = True
            lines = [f'{key}={value:.17g}' for key, value in sorted(values.items())]
            print('\n'.join(lines))
            print('POR function: ' + json.dumps(record['function'], sort_keys=True))
            if metrics_path:
                metrics_path.write_text('\n'.join(lines) + '\n')
        finally:
            export_final_evidence(work, record, export, metrics_path)
            print('POR native completion: ' + json.dumps(record.get('native', {}), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, EvidenceError, subprocess.SubprocessError) as error:
        print(f'PERF_ERROR: {error}', file=sys.stderr)
        raise SystemExit(65) from error
