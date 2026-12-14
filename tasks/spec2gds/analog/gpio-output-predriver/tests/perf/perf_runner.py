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
from perf_budget import limits
from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from port_audit import read_audit, publish
from gpio_response import observe as observe_gpio, TRACE_FILE
from output_schema import validate as validate_output_schema
from device_stress import reduce as reduce_device_stress, combine as combine_device_stress

# Decks whose transients feed the rated device-voltage gate; the published keys
# (predrive_dynamics.device_overstress_*) are the maximum over all of them.
DEVICE_STRESS_DECKS = ('predrive_dynamics', 'output_modes')
# Global FET corner copies of the decks are named <deck>_<corner>. Scored
# worst cases cover TT and these corners; absent operands leave the worst value
# absent, and the operand's own functional gate already fails.
CORNERS = ('ss', 'ff', 'sf', 'fs')
CORNER_SUFFIXES = tuple('_' + corner for corner in CORNERS)
WORST_AXES = {'predrive_dynamics.turn_on_delay_worst': ('predrive_dynamics', 'turn_on_delay'),
              'drive_droop.droop_pd_worst': ('drive_droop', 'droop_pd')}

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
    if deck_name.endswith(CORNER_SUFFIXES):
        # A corner copy shares its DUT and binding with the TT deck; keep the
        # executed deck, native log and process record within the archive limit.
        return retain_files(ARCHIVE / 'stages' / deck_name / str(stage_number),
                            [generated, log, Path(str(log) + '.process.json')])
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
            if deck.get('corner'):
                continue
            binding = generated.with_suffix('.binding.json')
            if binding.is_file():
                metadata = json.loads(binding.read_text())
                declared = metadata.get('audit_phases', []) + metadata.get('audit_files', [])
                for phase in declared:
                    data = (wd / phase['file']).resolve()
                    if not data.is_relative_to(wd.resolve()):
                        raise EvidenceError('Audit table escaped its stage directory')
                    EXPORT.file(data, f'diagnostics/{deck["name"]}/{number}/' + data.name,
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
    EXPORT = AuditArchive(ARCHIVE, max_entries=2048)
    evidence = Path(tempfile.mkdtemp(prefix=metric_path.name + '.evidence.', dir=metric_path.parent)) if metric_path else Path(tempfile.mkdtemp(prefix='perf_evidence_'))
    summary = {'schema': 'ams.performance-completion.v1', 'complete': False,
               'mode': mode, 'input': str(source), 'evidence': str(evidence),
               'retained_evidence': str(ARCHIVE), 'decks': [], 'issues': []}
    temp = None
    timer = None
    prepared, all_values = [], {}
    try:
        contract = json.loads((HERE / 'analysis_contract.json').read_text())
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
                    process = command(['ngspice', '-b', str(generated)], wd, log, budget['per_stage_seconds'], env)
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
                    response = None
                    if stage.get('gpio_response_trace'):
                        raw_response = wd / stage['gpio_response_trace']['file']
                        response = observe_gpio(raw_response)
                        record['gpio_response'] = response
                        shutil.copyfile(raw_response, evidence / (deck['name'] + '_' + TRACE_FILE))
                        save(evidence / (deck['name'] + '.gpio_response.json'), response)
                    binding = json.loads(generated.with_suffix('.binding.json').read_text())
                    port_results = {}
                    for item in binding['audit_files']:
                        raw = wd / item['file']
                        phase = str(item.get('code', 'transient'))
                        port_results[phase] = read_audit(raw, binding, endpoint=item['endpoint'], first_sample_max=0.0)
                        for channel in binding['channels']:
                            port_results[phase]['ports'][channel['port']].update(
                                covered_ports=channel['covered_ports'],
                                individual_alias_currents_identifiable=channel['individual_alias_currents_identifiable'])
                        shutil.copyfile(raw, evidence / (deck['name'] + '_' + item['file']))
                    record['port_current_energy_audit'] = {'binding': binding, 'phases': port_results}
                    stress = None
                    if binding.get('device_stress_plan'):
                        # Rated device-voltage stress from the saved native samples.
                        stress = reduce_device_stress(generated.with_suffix('.devstress.json'), wd)
                        record['device_stress'] = stress
                        save(evidence / (deck['name'] + '.device_stress.json'), stress)
                    if number == len(stages) - 1:
                        output = {deck['name'] + '.' + key: value for key, value in metrics(text).items()}
                        if response is not None:
                            output.update({deck['name'] + '.' + key: repr(value)
                                           for key, value in response['metrics'].items()})
                        if deck['name'] == 'predrive_dynamics':
                            observation = port_results['transient']
                            begin, end = observation['window_s']
                            if begin != 0.0 or end <= begin:
                                raise PerfError('Power axis requires complete observed0..T interval')
                            output[deck['name'] + '.positive_input_power_w'] = repr(observation['totals']['positive_energy_into_dut_j'] / (end - begin))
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
        if not summary['issues']:
            stress = {record['name']: record.get('device_stress') for record in summary['decks']
                      if record['name'] in DEVICE_STRESS_DECKS}
            if sorted(name for name, value in stress.items() if value) != sorted(DEVICE_STRESS_DECKS):
                summary['issues'].append('device stress: missing reduced data from a complete deck')
            else:
                combined = combine_device_stress(stress)
                save(evidence / 'device_stress.json', combined)
                all_values.update({'predrive_dynamics.' + key: repr(value)
                                   for key, value in combined['metrics'].items()})
            for key, (deck, name) in WORST_AXES.items():
                operands = [all_values.get(deck + suffix + '.' + name) for suffix in ('',) + CORNER_SUFFIXES]
                if all(operand is not None for operand in operands):
                    numbers = [abs(float(operand)) for operand in operands]
                    if all(map(math.isfinite, numbers)):
                        all_values[key] = repr(max(numbers))
        if STOP.is_set():
            summary['issues'].append(STOP_REASON or 'harness interrupted')
        if summary['issues']:
            raise PerfError('; '.join(summary['issues']))
        # Required scalar/observer outputs must be complete even when a caller
        # does not score them. Native conditional no-edge/withheld results retain
        # their declared functional/axis semantics.
        validate_output_schema({key: float(value) for key, value in all_values.items()},
                               label='shared runner')
        publish({record['name']: record['port_current_energy_audit'] for record in summary['decks']
                 if not record['name'].endswith(CORNER_SUFFIXES)},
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
