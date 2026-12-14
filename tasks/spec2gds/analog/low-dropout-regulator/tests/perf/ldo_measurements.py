"""Initialize each LDO from its own physical startup, then measure fixed axes."""
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

from ldo_state import read_raw, tail_voltage_stats, nodeset_from_endpoint
import ldo_state as state_parser
import ldo_tail as tail_parser
from ac_metrics import reduce_response
from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from gds_interface_v2 import bind_gds_netlist, audit_control
from canonical_lineage import order_native_pex
from port_audit import read_audit, publish
from execution_budget import PREPARATION_SECONDS, CLEANUP_SECONDS
from process_tree import run_bounded
from contract import CORNERS, CORNER_KEYS
import device_stress

HERE = Path(__file__).resolve().parent
VDD = 2.3
VOLTAGE_BOUNDS = (-VDD, 2 * VDD)
CURRENT_TOLERANCE_A = 1e-9
NATIVE_FAILURE_PATTERNS = {
    'error': re.compile(r'^\s*error\b', re.I),
    'fatal': re.compile(r'\bfatal\b', re.I),
    'timestep_too_small': re.compile(r'\btimestep\s+too\s+small\b', re.I),
    'failed_measurement': re.compile(r'\bmeas(?:ure(?:ment)?)?\b.*\bfailed\b', re.I),
    'aborted_analysis': re.compile(r'\b(?:run|simulation|analysis|analyses)\b.*\babort(?:ed)?\b', re.I),
}


def sha(path):
    return file_sha256(path)


def native(deck, work, timeout, evidence=None):
    start = time.monotonic()
    log = work / (deck + '.measlog')
    argv = ['ngspice', '-b', deck + '.spice']
    result = {'argv': argv, 'cwd': str(work), 'limit_seconds': timeout,
              'exit_code': None, 'native_returncode': None, 'timed_out': False,
              'deck_sha256': sha(work / (deck + '.spice')),
              'dut_sha256': sha(work / 'dut.spice'), 'passed': False}
    try:
        if evidence is not None:
            evidence.file(work / (deck + '.spice'), 'decks/' + deck + '.spice', required=True)
        with log.open('w') as file:
            try:
                completed = run_bounded(argv, cwd=work, stdout=file, stderr=subprocess.STDOUT, timeout=timeout, cleanup_seconds=CLEANUP_SECONDS)
                code = completed.returncode
                result['descendant_cleanup'] = completed.descendant_cleanup
            except subprocess.TimeoutExpired as error:
                result['descendant_cleanup'] = error.cleanup
                result['timed_out'] = True
                code = 124
        result['exit_code'] = code
        if not result['timed_out']:
            result['native_returncode'] = code
        issues, issue_count = [], 0
        with log.open(errors='replace') as file:
            for number, line in enumerate(file, 1):
                tags = [name for name, pattern in NATIVE_FAILURE_PATTERNS.items() if pattern.search(line)]
                if tags:
                    issue_count += 1
                    if len(issues) < 50:
                        issues.append({'line': number, 'kinds': tags, 'text': line.strip()[:2000]})
        result.update(diagnostic_issue_count=issue_count, diagnostic_issues=issues,
                      passed=code == 0 and issue_count == 0)
        return result
    except BaseException as error:
        result['exception'] = {'type': type(error).__name__, 'message': str(error)[-2048:]}
        raise
    finally:
        result['elapsed_seconds'] = time.monotonic() - start
        if log.is_file():
            result['log_sha256'] = sha(log)
        (work / (deck + '.process.json')).write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
        if evidence is not None:
            evidence.json(result, 'native/' + deck + '.process.json')
            evidence.file(log, 'native/' + deck + '.log')


def retain_completion(work, record, source, metric_path, evidence, require_port_audit=False):
    """Persist the actual LDO record before its TemporaryDirectory is removed."""
    active_error = sys.exc_info()[1]
    if active_error is not None:
        record['complete'] = False
        record.setdefault('failure_reason', f'{type(active_error).__name__}: {active_error}')
    record['schema'] = 'ams.ldo.measurement-evidence.v1'
    record['evidence'] = {'directory': str(evidence.path), 'runner_limit_bytes': 60*1024**2,
                          'harness_limit_bytes': 4*1024**2, 'role': os.environ.get('PERF_AUDIT_ROLE', 'selfcheck'),
                          'audit_export_sha256': sha(HERE / 'audit_export.py'),
                          'legacy_unbounded_PERF_DATA_DIR_copy': False}
    issues = []
    try:
        record['outputs_sha256'] = {p.name: sha(p) for p in sorted(work.iterdir()) if p.is_file()}
        evidence.file(source, 'input.identity', hash_only=True)
        if record['complete'] and not (work / 'dut.spice').is_file():
            raise EvidenceError('Completed LDO has no actual DUT input')
        evidence.file(work / 'dut.spice', 'dut.identity', hash_only=True)
        evidence.file(metric_path, 'metrics.txt', required=record['complete'])
        if require_port_audit:
            audit_path = Path(os.environ.get('PERF_AUDIT_FILE', str(work / 'port_audit.json')))
            evidence.file(audit_path, 'port_audit.json', required=record['complete'])
        for name in ('load.data', 'noload.data'):
            evidence.file(work / name, 'outputs/' + name, required=record['complete'])
        for corner in CORNERS:
            for name in ('load.data', 'noload.data'):
                evidence.file(work / ('corner_' + corner) / name, f'outputs/corner_{corner}/{name}',
                              required=record['complete'])
        for name in ('endpoint_ic.spice', 'endpoint_nodeset.spice', 'preparation.log',
                     'preparation.binding.json', 'q_startup.txt', 'q_ac.txt',
                     'port_audit_startup.data', 'port_audit_dc.data', 'port_audit_load.data',
                     'port_audit_noload.data', 'port_audit_en18.data'):
            if (work / name).is_file():
                evidence.file(work / name, 'diagnostics/' + name)
        if 'preparation' in record:
            evidence.json(record['preparation'], 'preparation.process.json')
    except Exception as error:
        issues.append(f'{type(error).__name__}: {error}')
        record['complete'] = False
        record['evidence_failure'] = issues
        raise
    finally:
        completion = work / 'measurement.actual.json'
        completion.write_text(json.dumps(record, indent=2, allow_nan=False) + '\n')
        # This temporary handoff is consumed by the separate 4 MiB harness archive.
        target = os.environ.get('PERF_LDO_COMPLETION_FILE')
        if target:
            shutil.copyfile(completion, target)
        completion_retained = False
        try:
            evidence.file(completion, 'measurement.actual.json', required=True)
            completion_retained = True
        finally:
            evidence.finish(state='complete' if record['complete'] and not issues and completion_retained else 'failed',
                            required_analysis_complete=record['complete'], issues=issues,
                            required_completion_retained=completion_retained,
                            exception=None if active_error is None else type(active_error).__name__)
        print('LDO evidence: ' + str(evidence.path))
        print('LDO native completion: ' + json.dumps(record.get('native', {}), sort_keys=True, allow_nan=False))


def preparation_command(argv, work, name, evidence, **kwargs):
    """Observe existing preparation commands without changing their budgets."""
    log = work / (name + '.log')
    result = {'argv': list(map(str, argv)), 'cwd': str(work), 'exit_code': None}
    start = time.monotonic()
    try:
        with log.open('w') as stream:
            process = subprocess.run(argv, cwd=work, stdout=stream, stderr=subprocess.STDOUT, **kwargs)
        result['exit_code'] = process.returncode
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, argv)
        return process
    except BaseException as error:
        result['exception'] = {'type': type(error).__name__, 'message': str(error)[-2048:]}
        raise
    finally:
        result['elapsed_seconds'] = time.monotonic() - start
        if log.is_file():
            result['log_sha256'] = sha(log)
            with log.open(errors='replace') as stream:
                for line in stream:
                    print(line, end='')
        evidence.json(result, 'preparation/' + name + '.process.json')
        evidence.file(log, 'preparation/' + name + '.log')


def require_native(result, phase):
    if result['exit_code'] != 0:
        raise ValueError(phase + ' native exit ' + str(result['exit_code']))
    if result['diagnostic_issue_count']:
        raise ValueError(phase + ' native reported rejected diagnostics: ' +
                         json.dumps(result['diagnostic_issues'], sort_keys=True, allow_nan=False))


def voltage_domain(stats):
    """Conservative numerical divergence guard, not a performance or SOA gate."""
    lower, upper = VOLTAGE_BOUNDS
    bad = [(name, low, high) for name, (low, high) in stats.items()
           if not math.isfinite(low) or not math.isfinite(high) or low < lower or high > upper]
    return {'bounds_v': [lower, upper], 'supply_voltage_v': VDD,
            'scope': 'Numerical divergence guard with one supply span beyond each rail; not device SOA or performance qualification.',
            'voltage_nodes_checked': len(stats), 'minimum_voltage_v': min(low for low, _ in stats.values()),
            'maximum_voltage_v': max(high for _, high in stats.values()),
            'violation_count': len(bad), 'violations': bad[:12], 'passed': not bad}


def measurements(path):
    allowed = {'startup_final_time', 'startup_output', 'startup_output_pp',
               'ac_final_frequency', 'psrr100', 'psrr100k', 'psrr100k_lin',
               'load_final_time', 'vout_100ma', 'noload_final_time', 'vout_noload'}
    values = {}
    for line in path.read_text(errors='replace').splitlines():
        match = re.match(r'\s*([A-Za-z_][A-Za-z_0-9]*)\s*=\s*([-+0-9.eE]+)(?:\s|$)', line)
        if match and match[1].lower() in allowed:
            key, value = match[1].lower(), float(match[2])
            if key in values or not math.isfinite(value):
                raise ValueError('Invalid or repeated measurement: ' + key)
            values[key] = value
    return values


def endpoint(values, key, target):
    if abs(values.get(key, -1) - target) > target * 1e-10:
        raise ValueError('Incomplete analysis: ' + key)


def check_trace(path, leg):
    if leg not in ('load', 'noload'):
        raise ValueError('Unknown output trace leg')
    rows = []
    first_sample_bounds = (0.0, 50e-9)
    maximum_error = 0.0
    for line in path.read_text().splitlines():
        row = [float(value) for value in line.split()]
        if len(row) != 3 or not all(math.isfinite(value) for value in row):
            raise ValueError('Invalid output transient trace')
        time_s, _output_v, current_a = row
        expected = (0.0 if leg == 'noload' or time_s <= 10e-6 else
                    0.1 if time_s >= 30e-6 else 0.1 * (time_s - 10e-6) / 20e-6)
        error = abs(current_a - expected)
        maximum_error = max(maximum_error, error)
        if error > CURRENT_TOLERANCE_A:
            raise ValueError(f'{leg}: actual @il[current]={current_a:.17g} A at {time_s:.17g} s '
                             f'differs from requested PWL {expected:.17g} A')
        rows.append(row)
    if (len(rows) < 10 or not first_sample_bounds[0] <= rows[0][0] <= first_sample_bounds[1]
            or abs(rows[-1][0] - 50e-6) > 1e-12):
        raise ValueError('Incomplete output transient trace')
    if any(a[0] >= b[0] for a, b in zip(rows, rows[1:])):
        raise ValueError('Nonmonotonic output trace')
    return {'samples': len(rows), 'first_time_s': rows[0][0],
            'allowed_first_time_bounds_s': list(first_sample_bounds),
            'final_time_s': rows[-1][0], 'sha256': sha(path),
            'current_vector': '@il[current]', 'current_absolute_tolerance_a': CURRENT_TOLERANCE_A,
            'maximum_absolute_current_error_a': maximum_error,
            'output_tail': tail_parser.output_tail_stats(rows),
            'expected_current_pwl_s_a': [[0, 0], [50e-6, 0]] if leg == 'noload' else
                                      [[0, 0], [10e-6, 0], [30e-6, 0.1], [50e-6, 0.1]]}


def compare_external_bias(startup, bias):
    """Compare this candidate's external output; internal state is diagnostic."""
    initial, final = startup.voltage_state(), bias.voltage_state()
    if 'ldo_out' not in initial or 'ldo_out' not in final:
        raise ValueError('Missing actual startup/DC external output')
    difference = abs(final['ldo_out'] - initial['ldo_out'])
    common = initial.keys() & final.keys()
    diagnostic = sorted(((node, abs(final[node] - initial[node])) for node in common),
                        key=lambda item: item[1], reverse=True)
    return {'external_output_absolute_difference_v': difference, 'absolute_budget_v': 0.001,
            'passed': difference <= 0.001,
            'internal_comparison_diagnostic_only': True,
            'internal_maximum_absolute_difference_v': diagnostic[0][1] if diagnostic else None,
            'largest_diagnostic_differences_v': diagnostic[:12],
            'scope': 'Same submitted DUT startup and fresh DC output; no oracle/internal voltage gate'}


def prepare(source, work):
    """All extraction, binding and deck setup share one supervised preparation."""
    for name in ['ldo_startup', 'ldo_ac', 'ldo_load', 'ldo_en18', 'ldo_line_lo', 'ldo_line_hi']:
        shutil.copyfile(HERE / 'tb' / (name + '.spice'), work / (name + '.spice'))
    netlist = work / 'pex.spice'
    ports = [p for line in (HERE / 'tb/ports.txt').read_text().splitlines()
             for p in line.split('#', 1)[0].split()]
    env = dict(os.environ, PEX_PORTS=' '.join(ports))
    subprocess.run(['bash', str(HERE / 'extract_pex.sh'), str(source), str(netlist)],
                   check=True, cwd=work, env=env)
    # Lossless deterministic order (shared canonical_flat_pex.py) before any
    # binding or simulation; the derived interface proof binds the ordered file.
    ordered = work / 'ordered_pex.spice'
    ordering = order_native_pex(netlist, ordered)
    (work / 'native_pex_ordering.json').write_text(json.dumps(ordering, indent=2) + '\n')
    proof = json.loads(Path(str(ordered) + '.interface.json').read_text())
    # Same exact-interface rule and wrapper port order as before; only the
    # SPICE symbol spelling is case folded by the ordering.
    exported = [proof['physical_to_exported'][port] for port in ports]
    if proof['collapsed_export_groups'] or len(set(exported)) != len(ports):
        raise ValueError('Extracted top must expose exactly the declared physical interface: '
                         + repr(proof['exported_ports']))
    binding = bind_gds_netlist(ordered, work / 'dut.spice', ports, instance_path='x_dut',
                               interface_mapping=dict(proof, exported_ports=exported))
    for deck_name, phase in [('ldo_startup', 'startup'), ('ldo_ac', 'ac')]:
        deck_path = work / (deck_name + '.spice')
        text = deck_path.read_text()
        if phase == 'startup':
            text = text.replace('\nquit\n', '\n' + audit_control(binding, 'startup') + '\nquit\n')
        else:
            text = text.replace('write ac_bias.raw all', 'write ac_bias.raw all\n' + audit_control(binding, 'dc'))
        deck_path.write_text(text)
    (work / 'preparation.binding.json').write_text(json.dumps(binding, indent=2) + '\n')


def corner_loads(work, timeout, evidence, record):
    """Global FET corner load/no-load from this DUT's own nominal TT startup state.

    Deck ldo_load_<c> is ldo_load.spice with only its library section changed.
    Each corner runs in its own copy of the work directory, starts (UIC) from
    the same endpoint_ic.spice as the nominal load deck and is reduced exactly
    like the nominal load deck. No port audit or power; besides the gates, the
    corner endpoints only enter the derived worst-case load_regulation axis.
    """
    def run(corner):
        deck, cdir, phase = 'ldo_load_' + corner, work / ('corner_' + corner), 'load_' + corner
        cdir.mkdir()
        for name in ('dut.spice', 'endpoint_ic.spice'):
            shutil.copyfile(work / name, cdir / name)
        shutil.copyfile(HERE / 'tb' / (deck + '.spice'), cdir / (deck + '.spice'))
        record['native'][phase] = native(deck, cdir, timeout, evidence)
        require_native(record['native'][phase], 'Corner ' + corner + ' load/no-load')
        reduced = measurements(cdir / (deck + '.measlog'))
        endpoint(reduced, 'load_final_time', 50e-6)
        endpoint(reduced, 'noload_final_time', 50e-6)
        trace = {name: check_trace(cdir / (name + '.data'), name) for name in ['load', 'noload']}
        reduced.update(tail_parser.output_tail_metrics(trace))
        result = {}
        for key in CORNER_KEYS:
            value = reduced.get(key)
            if type(value) is not float or not math.isfinite(value):
                raise ValueError(f'Missing or nonfinite corner {corner} measurement: {key}')
            result[f'regulator_measurements_{corner}.{key}'] = value
        return result, trace

    # The corner decks are independent (own directory, same inputs), so they run
    # concurrently; results and the first error are taken in CORNERS order, as before.
    values, traces = {}, {}
    with ThreadPoolExecutor(max_workers=len(CORNERS), thread_name_prefix='ldo-corner') as pool:
        futures = [(corner, pool.submit(run, corner)) for corner in CORNERS]
        for corner, future in futures:
            result, traces[corner] = future.result()
            values.update(result)
    record['corner_output_traces'] = traces
    return values


def main():
    args = sys.argv[1:]
    if args[:1] == ['--prepare']:
        if len(args) != 3:
            raise ValueError('Preparation needs an input GDS and work directory')
        prepare(Path(args[1]), Path(args[2]))
        return
    if args and args[0] == '--pex':
        args.pop(0)  # Compatibility spelling; every accepted input is a GDS.
    if len(args) > 1:
        raise ValueError('Usage: run_perf.sh [--pex] [layout.gds]')
    source = Path(args[0] if args else '/app/layout.gds').resolve()
    if source.suffix.lower() not in ('.gds', '.gdsii'):
        raise ValueError('Only the submitted GDS is accepted; no source netlist input')
    if not source.is_file():
        raise ValueError('Missing circuit input')
    timeout = int(os.environ.get('PERF_TIMEOUT', '1800'))
    if not 0 < timeout <= 1800:
        raise ValueError('PERF_TIMEOUT must be positive and at most 1800 seconds per phase')
    mfile = Path(os.environ['PERF_METRICS']).resolve() if os.environ.get('PERF_METRICS') else None
    if mfile:
        mfile.unlink(missing_ok=True)
    record = {'input_sha256': sha(source), 'mode': 'GDS-only',
              'native': {}, 'complete': False,
              'code_sha256': {'runner': sha(Path(__file__)), 'state_parser': sha(Path(state_parser.__file__)),
                              'tail_parser': sha(Path(tail_parser.__file__))},
              'numerical_voltage_bounds_v': list(VOLTAGE_BOUNDS),
              'current_absolute_tolerance_a': CURRENT_TOLERANCE_A}
    evidence = AuditArchive(archive_directory('ldo-runner'))
    with tempfile.TemporaryDirectory(prefix='ldo-measure-') as directory:
        work = Path(directory)
        metric_path = mfile or work / 'metrics.txt'
        os.environ.setdefault('PERF_AUDIT_FILE', str(work / 'port_audit.json'))
        try:
            preparation_start = time.monotonic()
            preparation_log = work / 'preparation.log'
            preparation_argv = [sys.executable, '-B', str(Path(__file__).resolve()),
                                '--prepare', str(source), str(work)]
            record['preparation'] = {'argv': preparation_argv, 'exit_code': None,
                                     'limit_seconds': PREPARATION_SECONDS}
            try:
                with preparation_log.open('w') as stream:
                    completed = run_bounded(
                        preparation_argv,
                        timeout=PREPARATION_SECONDS, cleanup_seconds=CLEANUP_SECONDS,
                        cwd=work, stdout=stream, stderr=subprocess.STDOUT)
            except subprocess.TimeoutExpired as error:
                record['preparation'] = {
                    'argv': preparation_argv, 'exit_code': None,
                    'limit_seconds': PREPARATION_SECONDS, 'timed_out': True,
                    'elapsed_seconds': time.monotonic() - preparation_start,
                    'descendant_cleanup': error.cleanup}
                raise
            finally:
                if preparation_log.exists():
                    with preparation_log.open(errors='replace') as stream:
                        for line in stream:
                            print(line, end='')
            record['preparation'] = {
                'argv': preparation_argv,
                'limit_seconds': PREPARATION_SECONDS,
                'elapsed_seconds': time.monotonic() - preparation_start,
                'exit_code': completed.returncode,
                'descendant_cleanup': completed.descendant_cleanup}
            if completed.returncode != 0:
                raise ValueError('Shared preparation failed with exit ' + str(completed.returncode))
            binding = json.loads((work / 'preparation.binding.json').read_text())
            record['binding'] = binding
            # Device terminal stress uses node voltages the nominal decks save
            # anyway (.save all); no simulation is added.
            stress_devices = device_stress.dut_devices(work / 'dut.spice', work / 'ldo_startup.spice')
            stress_phases = {}
            record['dut_sha256'] = sha(work / 'dut.spice')
            record['native']['startup'] = native('ldo_startup', work, timeout, evidence)
            require_native(record['native']['startup'], 'Startup')
            values = measurements(work / 'ldo_startup.measlog')
            endpoint(values, 'startup_final_time', 100e-6)
            with read_raw(work / 'startup.raw', 'transient', max_bytes=512 * 1024 ** 2) as startup:
                tail = tail_voltage_stats(startup, start_time=95e-6, expected_stop=100e-6)
                stress_phases['startup'] = device_stress.transient_stress(startup, stress_devices['devices'])
                external_stats = {node: stats for node, stats in tail['node_stats'].items()
                                  if node in {'ldo_out', 'vdd', 'en'}}
                if 'ldo_out' not in external_stats:
                    raise ValueError('Missing actual external output voltage')
                record['startup_voltage_domain'] = voltage_domain({
                    node: (stats['minimum_v'], stats['maximum_v']) for node, stats in external_stats.items()})
                record['startup_voltage_domain']['diagnostic_only'] = True
                record['startup_stability'] = {key: value for key, value in tail.items() if key != 'node_stats'}
                # AC requires a settled state. This is a stated numerical validity
                # check, not a reason to silently replace the candidate's state.
                values['startup_settled'] = int(external_stats['ldo_out']['pp_v'] <= 0.001)
                seed = nodeset_from_endpoint(startup, expected_stop=100e-6)
                (work / 'endpoint_ic.spice').write_text(seed['nodeset_text'].replace('.nodeset ', '.ic '))
                (work / 'endpoint_nodeset.spice').write_text(seed['nodeset_text'])
                record['initial_conditions'] = {
                    'physical_nodes': seed['seed_count'],
                    'runtime_intrinsic_nodes_not_directly_seeded': len(seed['runtime_intrinsic_nodes_not_seeded']),
                    'sha256': sha(work / 'endpoint_ic.spice'),
                    'origin': 'This DUT own complete physical startup; no oracle values are copied.'}
                # The corner decks need only dut.spice and this endpoint state and run in their own
                # directories, so they start now, concurrently with the nominal AC, load and en1.8 decks.
                corner_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='ldo-corners')
                corner_future = corner_pool.submit(corner_loads, work, timeout, evidence, record)
                record['native']['ac'] = native('ldo_ac', work, timeout, evidence)
                require_native(record['native']['ac'], 'Fresh DC/AC')
                values.update(measurements(work / 'ldo_ac.measlog'))
                endpoint(values, 'ac_final_frequency', 1e9)
                with read_raw(work / 'ac_bias.raw', 'ac_op', max_bytes=512 * 1024 ** 2) as bias:
                    record['ac_bias_voltage_domain'] = voltage_domain({
                        node: (value, value) for node, value in bias.voltage_state().items() if node in {'ldo_out', 'vdd', 'en'}})
                    record['ac_bias_voltage_domain']['diagnostic_only'] = True
                    comparison = compare_external_bias(startup, bias)
                    record['actual_ac_bias'] = comparison
                    values['output_bias_consistent'] = int(comparison['passed'])
                with read_raw(work / 'ac_response.raw', 'ac', max_bytes=1024 ** 2) as response:
                    values.update(reduce_response(response))
                    record['ac_response'] = response.metadata
            load_deck = work / 'ldo_load.spice'
            load_text = load_deck.read_text()
            for leg in ['load', 'noload']:
                marker = f'wrdata {leg}.data v(ldo_out) @il[current]'
                load_text = load_text.replace(marker, marker + '\n' + audit_control(binding, leg)
                                              + f'write {leg}_stress.raw all')
            load_deck.write_text(load_text)
            record['native']['load'] = native('ldo_load', work, timeout, evidence)
            require_native(record['native']['load'], 'Load/no-load')
            values.update(measurements(work / 'ldo_load.measlog'))
            endpoint(values, 'load_final_time', 50e-6)
            endpoint(values, 'noload_final_time', 50e-6)
            record['output_traces'] = {name: check_trace(work / (name + '.data'), name) for name in ['load', 'noload']}
            for leg in ('load', 'noload'):
                with read_raw(work / (leg + '_stress.raw'), 'transient', max_bytes=1024 ** 3) as leg_raw:
                    leg_raw.require_endpoint(50e-6)
                    stress_phases[leg] = device_stress.transient_stress(leg_raw, stress_devices['devices'])
            values.update(tail_parser.output_tail_metrics(record['output_traces']))
            en18 = work / 'ldo_en18.spice'
            en18.write_text(en18.read_text().replace('\nquit\n', '\n' + audit_control(binding, 'en18') + '\nquit\n'))
            record['native']['en18'] = native('ldo_en18', work, 600, evidence)
            require_native(record['native']['en18'], 'Independent en1.8 operating point')
            with read_raw(work / 'en18.raw', 'op', max_bytes=16 * 1024 ** 2) as en_bias:
                if en_bias.point_count != 1:
                    raise ValueError('en1.8 needs exactly one actual ordinary operating point')
                values['vout_en18'] = en_bias.voltage_state().get('ldo_out', math.nan)
                stress_phases['en18'] = device_stress.operating_point_stress(en_bias, stress_devices['devices'])
            # DC line regulation: the same no-load window at the ends of the stated
            # supply range, each an ordinary operating point from this DUT's own endpoint.
            for tag, supply in (('line_lo', 2.2), ('line_hi', 2.5)):
                record['native'][tag] = native('ldo_' + tag, work, 600, evidence)
                require_native(record['native'][tag], f'Line regulation operating point at VDD = {supply} V')
                with read_raw(work / (tag + '.raw'), 'op', max_bytes=16 * 1024 ** 2) as line_bias:
                    if line_bias.point_count != 1:
                        raise ValueError(f'{tag} needs exactly one actual ordinary operating point')
                    values['vout_' + tag] = line_bias.voltage_state().get('ldo_out', math.nan)
                    stress_phases[tag] = device_stress.operating_point_stress(line_bias, stress_devices['devices'])
            stress_values, stress_worst = device_stress.summarize(stress_phases, stress_devices['class_device_counts'])
            values.update(stress_values)
            record['device_stress'] = {
                'rule': 'max(|Vgs|,|Vgd|,|Vds|) per MOSFET, |V(c0)-V(c1)| per varactor; bulk junctions not checked',
                'class_limits_v': device_stress.CLASS_LIMITS_V,
                'class_device_counts': stress_devices['class_device_counts'],
                'transient_minimum_duration_s': device_stress.MIN_DURATION_S,
                'phases': stress_phases, 'worst': stress_worst}
            required = ['vout_noload', 'vout_100ma', 'psrr100k_lin', 'psrr_band_max_lin']
            if any(key not in values for key in required):
                raise ValueError('Missing required completed electrical measurement')
            values['droop_100ma'] = values['vout_noload'] - values['vout_100ma']
            if any(not math.isfinite(value) for key, value in values.items()
                   if not (key in ('psrr100', 'psrr100k', 'psrr_band_max') and value is None)):
                raise ValueError('Nonfinite derived electrical measurement')
            audits = {phase: read_audit(work / ('port_audit_' + phase + '.data'), binding, endpoint=end, first_sample_max=50e-9)
                      for phase, end in [('startup', 100e-6), ('dc', None), ('load', 50e-6), ('noload', 50e-6), ('en18', None)]}
            # Ordinary OP has no time evolution or stored-energy derivative.
            # Signed all-port net power excludes power delivered to the36k bleed.
            p_en18 = audits['en18']['totals']['mean_power_into_dut_w']
            if not math.isfinite(p_en18):
                raise ValueError('Nonfinite ordinary-OP net DUT input power')
            record['scored_power_definition'] = {
                'metric': 'regulator_measurements.p_bias_en18_net',
                'analysis': 'ordinary DC OP, transient OP disabled; stored-energy time derivative is zero',
                'bias': {'VDD_v': 2.3, 'en_v': 1.8, 'bleed_ohm': 36000, 'external_IL_a': 0, 'temperature_c': 27},
                'formula': 'sum all physical DUT ports Vport*I_into_DUT',
                'delivered_bleed_power_is_subtracted': True,
                'not_100mA_efficiency_or_whole_trajectory_loss': True}
            steady_windows = {'startup_steady': ('startup', 100e-6, (95e-6, 100e-6)),
                              'load_steady': ('load', 50e-6, (45e-6, 50e-6)),
                              'noload_steady': ('noload', 50e-6, (45e-6, 50e-6))}
            for name, (phase, end, window) in steady_windows.items():
                audits[name] = read_audit(work / ('port_audit_' + phase + '.data'), binding,
                                         endpoint=end, window=window)
            # The scored bias power is the larger of the en = 1.8 V OP and the en = VDD no-load steady
            # window, so a design cannot lower its bias only at the logic level used for the OP.
            p_noload = audits['noload_steady']['totals']['mean_power_into_dut_w']
            if not math.isfinite(p_noload):
                raise ValueError('Nonfinite no-load steady net DUT input power')
            values['p_bias_en18_net'] = max(p_en18, p_noload)
            record['scored_power_definition']['components_w'] = {'en18_op': p_en18, 'noload_en_vdd_45_50us': p_noload}
            record['scored_power_definition']['rule'] = 'max(en18_op, noload_en_vdd_45_50us)'
            observed = {name: audits[name]['ports']['en']['maximum_absolute_current_a']
                        for name in [*steady_windows, 'en18']}
            values['enable_loading_ok'] = int(all(value <= 10e-6 for value in observed.values()))
            record['enable_input_loading'] = {'absolute_current_limit_a': 10e-6,
                'observed_maximum_absolute_current_a': observed,
                'startup_charging_peak_is_not_a_functional_gate': True,
                'qualified_windows': {'startup_s': [95e-6, 100e-6],
                                      'load_and_noload_s': [45e-6, 50e-6], 'en18': 'ordinary DC point'}}
            record['port_current_energy_audit'] = publish(audits, binding,
                qualification={**record['enable_input_loading'],
                               'passed': bool(values['enable_loading_ok'])})
            corner_values = corner_future.result()
            corner_pool.shutdown()
            # Derived score metric from the endpoints already acquired (no new
            # simulation): worst load regulation |vout_noload - vout_100ma| / 0.1 A
            # over the nominal deck and every corner deck (CORNERS), in ohm.
            regulation = {'nominal': abs(values['vout_noload'] - values['vout_100ma']) / 0.1}
            for corner in CORNERS:
                regulation[corner] = abs(corner_values[f'regulator_measurements_{corner}.vout_noload']
                                         - corner_values[f'regulator_measurements_{corner}.vout_100ma']) / 0.1
            if any(not math.isfinite(value) for value in regulation.values()):
                raise ValueError('Nonfinite derived load regulation')
            values['load_regulation'] = max(regulation.values())
            record['load_regulation'] = {
                'metric': 'regulator_measurements.load_regulation', 'unit': 'ohm',
                'formula': 'max over nominal and ' + ', '.join(CORNERS) + ' of abs(vout_noload - vout_100ma) / 0.1 A',
                'per_deck_ohm': regulation}
            record['metrics'] = values
            record['corner_metrics'] = corner_values
            lines = [f'regulator_measurements.{key}=' + ('null' if value is None else f'{value:.17g}')
                     for key, value in sorted(values.items())]
            lines += [f'{key}={value:.17g}' for key, value in sorted(corner_values.items())]
            print('\n'.join(lines))
            metric_path.write_text('\n'.join(lines) + '\n')
            record['complete'] = True
        except Exception as error:
            record['complete'] = False
            record['failure_reason'] = f'{type(error).__name__}: {error}'
            raise
        finally:
            retain_completion(work, record, source, metric_path, evidence, require_port_audit=True)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, EvidenceError) as error:
        print(f'PERF_ERROR: {error}', file=sys.stderr)
        raise SystemExit(65) from error
