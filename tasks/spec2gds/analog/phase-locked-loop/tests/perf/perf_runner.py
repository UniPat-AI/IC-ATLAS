#!/usr/bin/env python3
"""Explicit required decks, independently retained exits, and analysis completion."""
import concurrent.futures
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
import threading
import time

from analysis_completion import audit, instrument, metrics, validate_snapshot
from perf_budget import DEVICE_STRESS_SECONDS, limits
from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from port_audit import read_audit, publish
from oscillator_response import period_spread, read_response

HERE = Path(__file__).resolve().parent
STOP = threading.Event()
STOP_REASON = ''
EXPORT = None
ARCHIVE = None


class PerfError(RuntimeError):
    pass


def sha(path):
    return file_sha256(path)


def save(path, value):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)


def retain_files(destination, sources):
    files = {}
    for source in sources:
        source = Path(source)
        member = str((Path(destination) / source.name).relative_to(ARCHIVE))
        # The original native log/process record must survive intact if created.
        critical = source.name.endswith('.spice') or (source.name.endswith(('.log', '.process.json', '.binding.json')) and source.exists())
        files[source.name] = EXPORT.file(source, member, required=critical)
    return {'directory': str(destination), 'files': files}


def retain_native_evidence(generated, log, deck_name, stage_number):
    sources = [generated, generated.with_suffix('.dut.spice'), log,
               Path(str(log) + '.process.json')]
    for optional in (generated.with_suffix('.binding.json'), generated.with_suffix('.native_input.spice'),
                     generated.parent / 'hs_ic.txt'):
        if optional.is_file():
            sources.append(optional)
    return retain_files(ARCHIVE / 'stages' / deck_name / str(stage_number), sources)


def persist_record(evidence, name, record):
    path = evidence / name
    save(path, record)
    return EXPORT.file(path, 'records/' + name, required=True)


def export_final_evidence(temp, evidence, summary, metric_path, prepared, all_values):
    """Explicit named evidence, retained before temporary input/work deletion."""
    EXPORT.json({'role': os.environ.get('PERF_AUDIT_ROLE', 'public_selfcheck'),
                 'input': summary['input'], 'input_sha256': summary.get('input_sha256'),
                 'contract_sha256': summary.get('contract_sha256'),
                 'mode': summary['mode']}, 'input.json')
    # Required terminal data goes before optional bulk extraction diagnostics.
    EXPORT.file(evidence / 'completion.json', 'completion.json', required=True)
    if metric_path is not None:
        EXPORT.file(metric_path, 'metrics.txt', required=summary['complete'])
    EXPORT.text(''.join(key + '=' + value + '\n' for key, value in all_values.items()),
                'metrics.observed.txt', required=True)
    for path in sorted(evidence.glob('*.input.json')):
        EXPORT.file(path, 'input_bindings/' + path.name, required=True)
    for deck, wd, stages in prepared:
        for number, (stage, generated, _) in enumerate(stages):
            retain_native_evidence(generated, evidence / (deck['name'] + f'_stage{number}.log'), deck['name'], number)
            binding = generated.with_suffix('.binding.json')
            if binding.is_file():
                metadata = json.loads(binding.read_text())
                declared = metadata.get('audit_phases', []) + metadata.get('audit_files', [])
                for phase in declared:
                    data = (wd / phase['file']).resolve()
                    if not data.is_relative_to(wd.resolve()):
                        raise EvidenceError('Audit table escaped its stage directory')
                    # The full 20 ps all-port table is hashed, not stored; its reduced
                    # ua[0]/ua[1]/VDPWR trace below is the retained measurement input.
                    EXPORT.file(data, f'diagnostics/{deck["name"]}/{number}/' + data.name, hash_only=True)
                    reduced = wd / 'trace_reduced.data'
                    EXPORT.file(reduced, f'diagnostics/{deck["name"]}/{number}/' + reduced.name,
                                required=summary['complete'])
            # Each selected task-specific trace is an explicit measurement input.
            names = []
            if stage.get('gpio_response_trace'):
                names.append(stage['gpio_response_trace']['file'])
            if deck['name'] in ('inband', 'stopband') and number == len(stages) - 1:
                names.append('external_activity.dat')
            if deck['name'] == 'clockpath':
                names.append('port_power.dat')
            for name in names:
                data = (wd / name).resolve()
                if not data.is_relative_to(wd.resolve()):
                    raise EvidenceError('Measurement trace escaped its stage directory')
                EXPORT.file(data, f'diagnostics/{deck["name"]}/{number}/' + data.name,
                            required=summary['complete'])
            if deck['name'] == 'av0':
                for suffix in ('ac_response.data', 'stability.json'):
                    name = f'av0_stage{number}.' + suffix
                    data = evidence / name
                    if data.is_file() and data.stat().st_size > 1024**2:
                        EXPORT.file(data, 'diagnostics/' + name, hash_only=True)
                        raise EvidenceError('Required opamp stability evidence exceeds 1 MiB: ' + name)
                    EXPORT.file(data, 'diagnostics/' + name, required=summary['complete'])
        for suffix in ('.json', '.gpio_response.json', '.input_response.json', '.external_activity.json', '.input_energy.json',
                       '.device_stress.json'):
            path = evidence / (deck['name'] + suffix)
            if path.is_file():
                EXPORT.file(path, 'records/' + path.name, required=True)
    paired = evidence / 'paired_input_response.json'
    if paired.is_file():
        EXPORT.file(paired, 'records/' + paired.name, required=True)
    stress = evidence / 'device_stress.json'
    if stress.is_file():
        EXPORT.file(stress, 'records/' + stress.name, required=True)
    if temp is not None:
        for name in ('pex.spice', 'pex_rc.spice', 'dut.spice', 'dut_rc.spice'):
            source = temp / name
            if source.is_file():
                EXPORT.file(source, 'extraction/' + name)
            for suffix in ('.extraction.json', '.interface.json', '.native_interface.json', '.capacitance_audit.json',
                           '.topology_preservation.json', '.physical_ports.json', '.ext'):
                diagnostic = Path(str(source) + suffix)
                if diagnostic.is_file():
                    EXPORT.file(diagnostic, 'extraction/' + diagnostic.name)
        for directory in sorted(temp.glob('pex*.spice.extraction.*')):
            if directory.is_dir():
                for name in ('receipt.json', 'pre_rc.ext', 'physical_ports.json', 'candidate.interface.json',
                             'capacitance_audit.json', 'topology_preservation.json', 'extract.log',
                             'topology_guard.log', 'capacitance_guard.log'):
                    source = directory / name
                    if source.is_file():
                        EXPORT.file(source, 'extraction_artifacts/' + directory.name + '/' + name)
    EXPORT.finish(state='complete' if summary['complete'] else 'failed',
                  required_analysis_complete=summary['complete'], issues=summary['issues'])


def processes():
    result = {}
    for path in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = path.read_text().rsplit(')', 1)[1].split()
            result[int(path.parent.name)] = (int(fields[1]), fields[19])
        except (OSError, ValueError, IndexError):
            continue
    return result


def terminate_tree(process):
    """Retain descendant identities before their parents exit/reparent them."""
    table = processes()
    selected = {process.pid}
    while True:
        children = {pid for pid, (parent, _) in table.items() if parent in selected}
        if children <= selected:
            break
        selected |= children
    identities = {pid: table[pid][1] for pid in selected if pid in table}
    for sig in (signal.SIGTERM, signal.SIGKILL):
        current = processes()
        for pid, start in identities.items():
            if pid in current and current[pid][1] == start:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
        if sig == signal.SIGTERM:
            time.sleep(0.5)
    process.wait(timeout=3)


def command(args, cwd, log, timeout, env=None):
    began = time.monotonic()
    timed_out, cancelled = False, False
    process, failure = None, None
    try:
        with Path(log).open('w') as stream:
            if STOP.is_set():
                cancelled = True
                raise PerfError(STOP_REASON or 'harness interrupted')
            process = subprocess.Popen(args, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
            while process.poll() is None:
                if STOP.is_set() or time.monotonic() - began >= timeout:
                    timed_out = not STOP.is_set()
                    cancelled = STOP.is_set()
                    terminate_tree(process)
                    break
                time.sleep(0.1)
    except BaseException as error:
        failure = {'type': type(error).__name__, 'message': str(error)}
        if process is not None and process.poll() is None:
            terminate_tree(process)
        raise
    finally:
        result = {'command': [str(a) for a in args],
                  'exit_code': process.returncode if process is not None else None,
                  'timed_out': timed_out, 'cancelled': cancelled,
                  'launched': process is not None, 'exception': failure,
                  'elapsed_seconds': time.monotonic() - began,
                  'log_sha256': sha(log) if Path(log).is_file() else None}
        receipt = Path(str(log) + '.process.json')
        save(receipt, result)
        if ARCHIVE is not None:
            result['retained_evidence'] = retain_files(ARCHIVE / 'commands' / Path(log).name, [log, receipt])
    return result


def checked(args, cwd, log, timeout, env=None):
    result = command(args, cwd, log, timeout, env)
    text = Path(log).read_text(errors='replace')
    for line in text.splitlines():
        if line.startswith('PEX_ERROR:') or line.startswith('PEX ASLR'):
            print(line, flush=True)
    if result['exit_code'] or result['timed_out'] or result['cancelled']:
        raise PerfError(f'{Path(log).name}: command failed; exit={result["exit_code"]}, timeout={result["timed_out"]}\n' + text[-1500:])
    return result


def lock_contract(contract):
    """Validate the declared closed-loop lock points against the fixed divider mapping."""
    section = contract.get('closed_loop_lock', {})
    decks = section.get('decks', {})
    declared = {deck['name']: deck for deck in contract['decks']}
    for name, lock in decks.items():
        if name not in declared:
            raise PerfError('closed-loop lock names an undeclared deck: ' + name)
        code = lock['divider_code']
        if not re.fullmatch(r'[01]{4}', code) or not re.fullmatch(r'[01]{4}', lock['trim_code']):
            raise PerfError('closed-loop lock codes must be 4-bit binary fields: ' + name)
        n = 2 * (48 + ((int(code, 2) + 1) % 16))
        expected = lock['output_division_M'] * lock['reference_period_s'] / n
        if (lock['divider_N'] != n or lock['output_division_M'] != section.get('output_division_M')
                or not math.isfinite(lock['expected_period_s'])
                or abs(lock['expected_period_s'] / expected - 1) > 1e-12):
            raise PerfError('closed-loop lock expectation differs from M*T_ref/N(code): ' + name)
        stop = declared[name]['stages'][-1]['analyses'][-1]['stop']
        begin, end = lock['window_s']
        if not 0 < begin < end or abs(end - stop) > abs(stop) * 1e-10:
            raise PerfError('closed-loop lock window must end at the contracted transient endpoint: ' + name)
        if not isinstance(lock['native_average_periods'], int) or lock['native_average_periods'] < 1:
            raise PerfError('closed-loop lock needs a positive native period count: ' + name)
    return decks


def write_reduced_trace(raw, reduced, binding):
    """Keep time, ua[0], ua[1] and the VDPWR current from the full all-port table."""
    channels = binding['channels']
    def column(port, offset):
        found = [i for i, channel in enumerate(channels) if port in channel['covered_ports']]
        if len(found) != 1:
            raise ValueError('Exactly one actual port group must cover ' + port)
        return 1 + 2 * found[0] + offset
    picks = [0, column('ua[0]', 0), column('ua[1]', 0), column('VDPWR', 1)]
    with Path(raw).open() as source, Path(reduced).open('w') as target:
        for line in source:
            row = line.split()
            if row:
                target.write(' '.join(row[i] for i in picks) + '\n')


def read_words(path):
    if not path.exists():
        return []
    return ' '.join(line.split('#', 1)[0] for line in path.read_text().splitlines()).split()




def main():
    global STOP_REASON, ARCHIVE, EXPORT
    args = sys.argv[1:]
    if args and args[0] != '--pex':
        raise SystemExit('Only --pex [layout.gds] is supported; submit GDS only')
    args = args[1:] if args else []
    if len(args) > 1:
        raise SystemExit('Usage: run_perf.sh --pex [layout.gds]')
    mode = 'pex'
    source = Path(args[0] if args else '/app/layout.gds').resolve()
    metric_path = Path(os.environ['PERF_METRICS']).resolve() if os.environ.get('PERF_METRICS') else None
    if metric_path:
        metric_path.unlink(missing_ok=True)
    ARCHIVE = archive_directory(metric_path.stem if metric_path else 'selfcheck')
    # Closed-loop lock decks retain multi-microsecond all-port tables, so the
    # runner archive is larger than the common default (160 MiB, 32 MiB per file).
    EXPORT = AuditArchive(ARCHIVE, limit_bytes=160*1024**2, file_limit_bytes=32*1024**2, max_entries=2048)
    evidence = Path(tempfile.mkdtemp(prefix=metric_path.name + '.evidence.', dir=metric_path.parent)) if metric_path else Path(tempfile.mkdtemp(prefix='perf_evidence_'))
    summary = {'schema': 'ams.performance-completion.v1', 'complete': False,
               'mode': mode, 'input': str(source), 'evidence': str(evidence),
               'retained_evidence': str(ARCHIVE), 'decks': [], 'issues': []}
    temp = None
    timer = None
    prepared, all_values = [], {}
    try:
        contract = json.loads((HERE / 'analysis_contract.json').read_text())
        lock_decks = lock_contract(contract)
        budget = limits(HERE)
        summary['budget'] = budget
        summary['contract_sha256'] = sha(HERE / 'analysis_contract.json')
        summary['input_sha256'] = sha(source)
        print('completion evidence -> ' + str(evidence), flush=True)
        print('runtime budget -> ' + json.dumps(budget), flush=True)

        def stop(signum=None, _frame=None):
            global STOP_REASON
            STOP_REASON = f'signal {signum}' if signum else 'total harness deadline exceeded'
            STOP.set()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        timer = threading.Timer(budget['total_seconds'], stop)
        timer.daemon = True
        timer.start()
        temp = Path(tempfile.mkdtemp(prefix='perf_run_'))
        prep_end = time.monotonic() + budget['prep_seconds']

        def prep(args, cwd, label, env=None):
            remaining = prep_end - time.monotonic()
            if remaining <= 0:
                raise PerfError('shared extraction/preprocessing deadline exceeded')
            return checked(args, cwd, evidence / (label + '.log'), remaining, env)

        # Explicit membership keeps symbols, include files and diagnostics from
        # accidentally becoming required simulator jobs (or hiding missing ones).
        required = {stage['source'] for deck in contract['decks'] for stage in deck['stages']}
        for relative in required:
            if not (HERE / 'tb' / relative).is_file():
                raise PerfError('missing required deck: ' + relative)
        known_top = {name for name in required if '/' not in name} | set(contract.get('support_decks', []))
        actual_top = {p.name for p in (HERE / 'tb').iterdir() if p.suffix in ('.spice', '.sch')}
        if actual_top != known_top:
            raise PerfError('undeclared or missing top-level deck: ' + str(sorted(actual_top ^ known_top)))
        ports = ' '.join(read_words(HERE / 'tb/ports.txt'))
        extract_env = dict(os.environ, PEX_PORTS=ports)
        netlist = source
        if mode == 'pex':
            netlist = temp / 'pex.spice'
            prep(['bash', str(HERE / 'extract_pex.sh'), str(source), str(netlist)], temp, 'extract', extract_env)
        def bind_native_map(exported, translated):
            mapping = json.loads(Path(str(exported) + '.native_interface.json').read_text())
            mapping.update(source_export_sha256=sha(exported), translated_candidate_sha256=sha(translated),
                           translator_sha256=sha(HERE / 'nf_to_m.py'))
            canonical = Path(str(exported) + '.canonical.actual.json')
            if canonical.is_file():
                mapping['lossless_serialization'] = json.loads(canonical.read_text())
            save(Path(str(translated) + '.native_interface.json'), mapping)
        dut = temp / 'dut.spice'
        prep([sys.executable, str(HERE / 'nf_to_m.py'), str(netlist), str(dut)], temp, 'nf_to_m')
        bind_native_map(netlist, dut)
        rc_required = {stage['source'] for deck in contract['decks'] for stage in deck['stages'] if stage.get('rc')}
        if rc_required != set(read_words(HERE / 'tb/rc_decks.txt')):
            raise PerfError('RC deck membership differs from completion contract')
        rc_dut = dut
        if rc_required and mode == 'pex':
            rc_netlist = temp / 'pex_rc.spice'
            prep(['bash', str(HERE / 'extract_pex.sh'), str(source), str(rc_netlist)], temp, 'extract_rc', dict(extract_env, PEX_NO_RESIST='0'))
            rc_dut = temp / 'dut_rc.spice'
            prep([sys.executable, str(HERE / 'nf_to_m.py'), str(rc_netlist), str(rc_dut)], temp, 'nf_to_m_rc')
            bind_native_map(rc_netlist, rc_dut)
        extra = ['--interface', str(HERE / 'interface.json')]
        prepared = []
        for deck in contract['decks']:
            wd = temp / deck['name']
            shutil.copytree(HERE / 'tb', wd)
            stages = []
            for number, stage in enumerate(deck['stages']):
                src = wd / stage['source']
                if src.suffix != '.spice':
                    raise PerfError('Only explicit fixture SPICE decks are supported')
                generated = wd / f'stage{number}_ours.spice'
                selected_dut = rc_dut if stage.get('rc') else dut
                prep([sys.executable, str(HERE / 'mk_perf_tb.py'), str(src), str(selected_dut), str(generated), *extra, '--native-interface', str(selected_dut) + '.native_interface.json'], wd, deck['name'] + f'_splice{number}')
                original = generated.read_text()
                observed = instrument(original, stage)
                # The same path preserves relative DUT include lookup.
                generated.write_text(observed)
                save(evidence / (deck['name'] + f'_stage{number}.input.json'), {
                    'source_sha256': sha(src), 'spliced_sha256': hashlib.sha256(original.encode()).hexdigest(),
                    'observed_sha256': sha(generated), 'only_echo_print_added': True})
                stages.append((stage, generated, sha(generated)))
            prepared.append((deck, wd, stages))

        def execute(job):
            deck, wd, stages = job
            record = {'name': deck['name'], 'complete': False, 'stages': []}
            output = {}
            try:
                for number, (stage, generated, _) in enumerate(stages):
                    if number and deck.get('hot_start'):
                        record['snapshot'] = validate_snapshot(wd / 'hs_raw.txt', stages[number - 1][0]['analyses'][-1]['stop'])
                        checked([sys.executable, str(HERE / 'raw2ic.py'), 'hs_raw.txt', 'hs_ic.txt'], wd,
                                evidence / (deck['name'] + '_raw2ic.log'), 60)
                        ic = wd / 'hs_ic.txt'
                        if not ic.is_file() or not ic.stat().st_size:
                            raise PerfError('coarse stage produced no initial-state snapshot')
                        text = generated.read_text().splitlines()
                        text.insert(1, '.include ' + str(ic))
                        generated.write_text('\n'.join(text) + '\n')
                        record['initial_state_sha256'] = sha(ic)
                    log = evidence / (deck['name'] + f'_stage{number}.log')
                    env = dict(os.environ, OMP_NUM_THREADS='1') if deck.get('hot_start') else None
                    EXPORT.json({'deck_sha256': sha(generated),
                                 'dut_sha256': sha(generated.with_suffix('.dut.spice'))},
                                f'stages/{deck["name"]}/{number}/executed_input.json')
                    process = command(['ngspice', '-b', str(generated)], wd, log, budget['deck_stage_seconds'][deck['name']], env)
                    result = {'process': process, 'source': stage['source'],
                              'executed_deck_sha256': sha(generated),
                              'executed_dut_sha256': sha(generated.with_suffix('.dut.spice')),
                              'complete': False, 'postprocessing_complete': False}
                    record['stages'].append(result)
                    persist_record(evidence, deck['name'] + '.json', record)
                    text = log.read_text(errors='replace')
                    result.update(audit(text, stage, process['exit_code'], process['timed_out']))
                    if process['cancelled']:
                        result['issues'].append(STOP_REASON or 'harness cancelled')
                        result['complete'] = False
                    result.update(process=process, source=stage['source'], executed_deck_sha256=sha(generated))
                    result['retained_native_evidence'] = retain_native_evidence(
                        generated, log, deck['name'], number)
                    persist_record(evidence, deck['name'] + '.json', record)
                    if not result['complete']:
                        raise PerfError(deck['name'] + ': ' + '; '.join(result['issues']) +
                                        '\nNATIVE_LOG_HEAD:\n' + text[:8000] + '\nNATIVE_LOG_TAIL:\n' + text[-8000:])
                    binding = json.loads(generated.with_suffix('.binding.json').read_text())
                    port_results = {}
                    response = None
                    for item in binding['audit_files']:
                        raw = wd / item['file']
                        phase = str(item.get('code', 'transient'))
                        # Every deck saves and audits only its contracted window [W0, T].
                        window = tuple(deck['window_s'])
                        port_results[phase] = read_audit(raw, binding, endpoint=item['endpoint'], window=window)
                        if phase == 'transient':
                            # The response window stops at this deck's own contracted endpoint.
                            contracted = stage['analyses'][-1]['stop']
                            if abs(item['endpoint'] - contracted) > abs(contracted) * 1e-10:
                                raise PerfError('Transient table endpoint differs from the completion contract')
                            response = read_response(raw, binding, stop=item['endpoint'], start=window[0])
                            write_reduced_trace(raw, wd / 'trace_reduced.data', binding)
                        for channel in binding['channels']:
                            port_results[phase]['ports'][channel['port']].update(
                                covered_ports=channel['covered_ports'],
                                individual_alias_currents_identifiable=channel['individual_alias_currents_identifiable'])
                    record['port_current_energy_audit'] = {'binding': binding, 'phases': port_results}
                    if response is None:
                        raise PerfError('Missing native external oscillator trace')
                    record['external_output_response'] = response
                    if binding.get('device_stress_plan'):
                        # Rated device-voltage stress from the saved native samples, in a
                        # bounded child process; the raw files are not retained.
                        stress_log = evidence / (deck['name'] + f'_stage{number}_stress.log')
                        checked([sys.executable, str(HERE / 'device_stress.py'), str(generated.with_suffix('.devstress.json')), str(wd)],
                                wd, stress_log, DEVICE_STRESS_SECONDS)
                        stress = json.loads(stress_log.read_text())
                        stress['raw_bytes'] = sum(path.stat().st_size for path in wd.glob('devstress_*.raw'))
                        record['device_stress'] = stress
                        save(evidence / (deck['name'] + '.device_stress.json'), stress)
                        for path in wd.glob('devstress_*.raw'):
                            path.unlink()
                    if number == len(stages) - 1:
                        output = {deck['name'] + '.' + key: value for key, value in metrics(text).items()}
                        output[deck['name'] + '.output_response_valid'] = str(int(response['qualified']))
                        for diagnostic in ['period_cv_diagnostic', 'mean_complete_cycle_period_s', 'trace_per5_diagnostic_s']:
                            if response[diagnostic] is not None:
                                output[deck['name'] + '.' + diagnostic] = repr(response[diagnostic])
                        lock = lock_decks.get(deck['name'])
                        if lock is not None:
                            # NaN (fewer than two complete late-window periods) fails function.
                            output[deck['name'] + '.period_spread'] = repr(period_spread(response))
                            output[deck['name'] + '.expected_period_s'] = repr(lock['expected_period_s'])
                        # Window input energy includes every external terminal, including
                        # sources other than VDPWR; no cancellation by returned energy.
                        observation = port_results['transient']
                        begin, end = observation['window_s']
                        if begin != deck['window_s'][0] or end <= begin:
                            raise PerfError('Power requires the complete contracted window')
                        energy = observation['totals']['positive_energy_into_dut_j']
                        output[deck['name'] + '.positive_input_power_w'] = repr(energy / (end - begin))
                for stage_result in record['stages']:
                    stage_result['postprocessing_complete'] = True
                record['complete'] = True
            except (OSError, ValueError, PerfError, EvidenceError, subprocess.SubprocessError) as error:
                record['error'] = str(error)
            persist_record(evidence, deck['name'] + '.json', record)
            return record, output

        all_values = {}
        with concurrent.futures.ThreadPoolExecutor(max_workers=budget['jobs']) as pool:
            futures = [pool.submit(execute, job) for job in prepared]
            for future in futures:
                record, vals = future.result()
                summary['decks'].append(record)
                if not record['complete']:
                    summary['issues'].append(record.get('error', 'required deck incomplete'))
                all_values.update(vals)
        if not prepared:
            raise PerfError('no required testbench executed')
        if STOP.is_set():
            summary['issues'].append(STOP_REASON or 'harness interrupted')
        if summary['issues']:
            raise PerfError('; '.join(summary['issues']))
        # Ratio of fixed-window output frequencies from fresh independent points.
        # Missing/nonpositive completed candidate periods fail function via NaN.
        for derived in contract.get('derived_metrics', []):
            numerator = float(all_values.get(derived['numerator'], 'nan'))
            denominator = float(all_values.get(derived['denominator'], 'nan'))
            all_values[derived['name']] = str(numerator / denominator if numerator > 0 and denominator > 0 else float('nan'))
        # Closed-loop lock: native late-window average period over the expected
        # locked period M*T_ref/N(code). A missing/nonfinite/nonpositive native
        # average gives NaN, a functional failure; no period is invented.
        for name, lock in lock_decks.items():
            period = float(all_values.get(f"{name}.per{lock['native_average_periods']}", 'nan'))
            ratio = period / lock['expected_period_s'] if math.isfinite(period) and period > 0 else float('nan')
            all_values[name + '.lock_period_ratio'] = repr(ratio)
        # Worst (largest) late-window period spread over every lock point, TT and
        # corner, from the spreads above (no new simulation). Published only when
        # every lock point has a finite spread; a NaN spread already fails its gate.
        spreads = [float(all_values.get(name + '.period_spread', 'nan')) for name in lock_decks]
        if spreads and all(math.isfinite(value) for value in spreads):
            all_values['pll_lock_response.worst_period_spread'] = repr(max(spreads))
        # Worst (smallest) tuning ratio over the conditions in the contract.
        ratios = [float(all_values.get(name, 'nan')) for name in contract['worst_tuning_ratio']['keys']]
        if ratios and all(math.isfinite(value) for value in ratios):
            all_values['pll_control_response.worst_frequency_ratio'] = repr(min(ratios))
        # Scored power: worst settled lock-mode all-port input power over the TT
        # lock points; corner lock points and the open-loop points are diagnostics.
        power_decks = contract['power_measurement']['decks']
        if not set(power_decks) <= {deck['name'] for deck in contract['decks']}:
            raise PerfError('power objective names an undeclared deck')
        powers = [float(all_values[name + '.positive_input_power_w']) for name in power_decks]
        all_values['pll_lock_response.worst_settled_input_power_w'] = repr(max(powers))
        # Rated device voltages, when the contract declares that gate: worst over the
        # covered decks, from their saved samples.
        covered = contract.get('device_stress', {}).get('decks', [])
        if covered:
            stress = {record['name']: record.get('device_stress') for record in summary['decks'] if record['name'] in covered}
            if sorted(name for name, value in stress.items() if value) != sorted(covered):
                raise PerfError('device stress: missing reduced data from a complete deck')
            combined = {'decks': sorted(covered), 'metrics': {}, 'worst': {}}
            for group in next(iter(stress.values()))['limits_v']:
                key = 'device_overstress_' + group + '_v'
                deck = max(stress, key=lambda name: stress[name]['metrics'][key])
                combined['metrics'][key] = stress[deck]['metrics'][key]
                combined['worst'][group] = dict(stress[deck]['worst'][group], deck=deck) if stress[deck]['worst'][group] else None
                all_values[contract['device_stress']['metric_prefix'] + '.' + key] = repr(stress[deck]['metrics'][key])
            save(evidence / 'device_stress.json', combined)
        publish({record['name']: record['port_current_energy_audit'] for record in summary['decks']},
                {'task': contract['task'], 'scope': 'every declared candidate external port; explicit zero-volt series probes'})
        if metric_path:
            temporary = metric_path.with_suffix(metric_path.suffix + '.pending')
            temporary.write_text(''.join(key + '=' + value + '\n' for key, value in all_values.items()))
            temporary.replace(metric_path)
            print(f'metrics -> {metric_path} ({len(all_values)} values)', flush=True)
        for key, value in all_values.items():
            print(key + '=' + value)
        summary['complete'] = True
        return 0
    except (OSError, ValueError, PerfError, EvidenceError, subprocess.SubprocessError) as error:
        if str(error) not in summary['issues']:
            summary['issues'].append(str(error))
        print('PERF_ERROR: ' + str(error), flush=True)
        return 65
    finally:
        if timer:
            timer.cancel()
        failure = sys.exc_info()[1]
        if failure is not None:
            summary['complete'] = False
            summary['issues'].append(type(failure).__name__ + ': ' + str(failure)[-2048:])
        try:
            save(evidence / 'completion.json', summary)
            if metric_path:
                save(Path(str(metric_path) + '.completion.json'), summary)
            try:
                export_final_evidence(temp, evidence, summary, metric_path, prepared, all_values)
            except (OSError, ValueError, EvidenceError) as error:
                summary['complete'] = False
                summary['issues'].append('Evidence export failed: ' + str(error))
                save(evidence / 'completion.json', summary)
                if metric_path:
                    save(Path(str(metric_path) + '.completion.json'), summary)
                EXPORT.file(evidence / 'completion.json', 'completion.json', required=True)
                EXPORT.finish(state='failed', required_analysis_complete=False, issues=summary['issues'])
                raise
        finally:
            if metric_path and not summary['complete']:
                metric_path.unlink(missing_ok=True)
            if temp:
                shutil.rmtree(temp)



if __name__ == '__main__':
    raise SystemExit(main())
