#!/usr/bin/env python3
"""Explicit required decks, independently retained exits, and analysis completion."""
import concurrent.futures
import hashlib
import json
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
from ac_stability import MAX_RESPONSE_BYTES, qualify_file
from fixture_audit import collect
from functional_contract import evaluate as evaluate_function, validate_measurements
from cmrr_ceiling import bounded_cmrr
from device_stress import reduce as reduce_device_stress
from ena_toggle import reduce_file as reduce_ena_toggle

# Global FET corner copies of the av0, cmrr and ena_toggle decks are named <deck>_<corner>.
# Scored worst cases cover TT and these corners.
CORNERS = ('ss', 'ff', 'sf', 'fs')
CORNER_SUFFIXES = tuple('_' + corner for corner in CORNERS)
WORST_AXES = {'av0.av0_lin_worst': ('av0', 'av0_lin'), 'av0.ugf_worst': ('av0', 'ugf')}


def base_deck(name):
    return name[:-3] if name.endswith(CORNER_SUFFIXES) else name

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
    EXPORT.file(evidence / 'functional.json', 'functional.json', required=summary['complete'])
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
            if binding.is_file() and not deck.get('corner'):
                metadata = json.loads(binding.read_text())
                declared = metadata.get('audit_phases', []) + metadata.get('audit_files', [])
                for phase in declared:
                    data = (wd / phase['file']).resolve()
                    if not data.is_relative_to(wd.resolve()):
                        raise EvidenceError('Audit table escaped its stage directory')
                    # The toggle transient's step count follows the circuit, so its all-port
                    # table may exceed the per-file limit; ena_response.data is the measurement.
                    EXPORT.file(data, f'diagnostics/{deck["name"]}/{number}/' + data.name,
                                required=summary['complete'] and deck['name'] != 'ena_toggle')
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
            if base_deck(deck['name']) == 'av0':
                for suffix in ('ac_response.data', 'stability.json'):
                    name = f"{deck['name']}_stage{number}." + suffix
                    data = evidence / name
                    if data.is_file() and data.stat().st_size > 1024**2:
                        EXPORT.file(data, 'diagnostics/' + name, hash_only=True)
                        raise EvidenceError('Required opamp stability evidence exceeds 1 MiB: ' + name)
                    EXPORT.file(data, 'diagnostics/' + name, required=summary['complete'])
            if base_deck(deck['name']) == 'ena_toggle':
                for suffix in ('ena_response.data', 'ena_toggle.json'):
                    name = f"{deck['name']}_stage{number}." + suffix
                    EXPORT.file(evidence / name, 'diagnostics/' + name, required=summary['complete'])
        for suffix in ('.json', '.gpio_response.json', '.input_response.json', '.external_activity.json', '.input_energy.json',
                       '.device_stress.json'):
            path = evidence / (deck['name'] + suffix)
            if path.is_file():
                EXPORT.file(path, 'records/' + path.name, required=True)
    paired = evidence / 'paired_input_response.json'
    if paired.is_file():
        EXPORT.file(paired, 'records/' + paired.name, required=True)
    if temp is not None:
        source_flat = temp / 'source_flat.spice'
        if source_flat.is_file():
            EXPORT.file(source_flat, 'source/source_flat.spice', required=True)
            EXPORT.file(Path(str(source_flat) + '.source_expansion.json'),
                        'source/source_flat.spice.source_expansion.json', required=True)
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


def av0_quiescent_power(port_observation):
    """One DUT's actual post-offset/AC DC point, with its original history."""
    phases = [phase for phase in port_observation['phases']
              if phase['phase'] == 'post_measurement_dc_x1']
    if len(phases) != 1 or phases[0]['observation']['kind'] != 'dc' or phases[0]['observation']['samples'] != 1:
        raise ValueError('Missing single-DUT av0 post-measurement DC power point')
    return phases[0]['DUT_positive_input_power']['power_w']


def input_arguments(args):
    """Input syntax never selects fixtures, solvers, measurements or gates."""
    args = list(args)
    mode = None
    if args[:1] in (['--pex'], ['--netlist']):
        mode = 'pex' if args.pop(0) == '--pex' else 'netlist'
    if len(args) > 1 or args and args[0].startswith('-'):
        raise PerfError('usage: run_perf.sh [--pex layout.gds | --netlist source.spice]')
    default = '/app/given_netlist.spice' if mode == 'netlist' else '/app/layout.gds'
    source = Path(args[0] if args else default).resolve()
    if mode is None:
        mode = 'pex' if source.suffix.casefold() == '.gds' else 'netlist'
    return mode, source


def main():
    global STOP_REASON, ARCHIVE, EXPORT
    mode, source = input_arguments(sys.argv[1:])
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
        extract_env = dict(os.environ, PEX_PORTS=os.environ.get('PEX_PORTS', ports))
        netlist = source
        if mode == 'pex':
            netlist = temp / 'pex.spice'
            prep(['bash', str(HERE / 'extract_pex.sh'), str(source), str(netlist)], temp, 'extract', extract_env)
        else:
            netlist = temp / 'source_flat.spice'
            prep([sys.executable, '-B', str(HERE / 'prepare_source.py'), str(source), str(netlist)],
                 temp, 'prepare_source')
            source_receipt = Path(str(netlist) + '.source_expansion.json')
            source_proof = json.loads(source_receipt.read_text())
            summary['source_representation'] = {key: source_proof[key] for key in
                ('schema', 'source_sha256', 'output_sha256', 'leaf_count', 'definitions',
                 'positional_connections_preserved', 'leaf_models_and_parameters_preserved',
                 'source_unchanged', 'reference_netlist_used', 'science_selected_by_input_kind')}
            summary['source_representation']['receipt_sha256'] = sha(source_receipt)
        extraction_receipt = Path(str(netlist) + '.extraction.json')
        if extraction_receipt.is_file():
            extraction = json.loads(extraction_receipt.read_text())
            shutil.copytree(extraction['artifact_directory'], evidence / 'candidate_extraction')
        shutil.copy2(netlist, evidence / 'candidate_pex.spice')
        dut = temp / 'dut.spice'
        prep([sys.executable, str(HERE / 'nf_to_m.py'), str(netlist), str(dut)], temp, 'nf_to_m')
        rc_required = {stage['source'] for deck in contract['decks'] for stage in deck['stages'] if stage.get('rc')}
        if rc_required != set(read_words(HERE / 'tb/rc_decks.txt')):
            raise PerfError('RC deck membership differs from completion contract')
        rc_dut = dut
        rails_failure = None
        if rc_required and mode == 'pex':
            # Second, supply-rail-R extraction for the rails gate only; the scored DUT stays C-only.
            # Its failure is reported as an unavailable rails-R result (a circuit outcome),
            # so its extractor diagnostics are not echoed as PEX_ERROR lines here.
            rc_netlist = temp / 'pex_rc.spice'
            rc_dut = temp / 'dut_rc.spice'
            for label, args, env in (
                    ('extract_rc', ['bash', str(HERE / 'extract_pex.sh'), str(source), str(rc_netlist)],
                     dict(extract_env, PEX_NO_RESIST='0')),
                    ('nf_to_m_rc', [sys.executable, str(HERE / 'nf_to_m.py'), str(rc_netlist), str(rc_dut)], None)):
                remaining = prep_end - time.monotonic()
                if remaining <= 0:
                    raise PerfError('shared extraction/preprocessing deadline exceeded')
                result = command(args, temp, evidence / (label + '.log'), remaining, env)
                if result['exit_code'] or result['timed_out'] or result['cancelled']:
                    tail = [line.strip() for line in (evidence / (label + '.log')).read_text(errors='replace').splitlines() if line.strip()]
                    rails_failure = (f'supply-rail-R {label} failed (exit={result["exit_code"]}, timeout={result["timed_out"]})'
                                     + (': ' + tail[-1][:300] if tail else ''))
                    rc_dut = None
                    break
        extra = []
        prepared = []
        for deck in contract['decks']:
            wd = temp / deck['name']
            shutil.copytree(HERE / 'tb', wd)
            stages = []
            for number, stage in enumerate(deck['stages']):
                if stage.get('rc') and rc_dut is None:
                    break
                src = wd / stage['source']
                generated = wd / f'stage{number}_ours.spice'
                selected_dut = rc_dut if stage.get('rc') else dut
                prep([sys.executable, str(HERE / 'mk_perf_tb.py'), str(src), str(selected_dut), str(generated), *extra], wd, deck['name'] + f'_splice{number}')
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
                    if number and stage.get('seed_from_previous'):
                        seed = wd / 'pi_seed.inc'
                        checked([sys.executable, '-B', str(HERE / 'pi_seed.py'), str(stages[number - 1][1]), str(generated), str(seed)],
                                wd, evidence / (deck['name'] + f'_seed{number}.log'), 600)
                        text = generated.read_text().splitlines()
                        text.insert(1, '.include ' + str(seed))
                        generated.write_text('\n'.join(text) + '\n')
                        record['seed_sha256'] = sha(seed)
                    retained = evidence / 'executed_inputs' / deck['name'] / str(number)
                    retained.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(generated, retained / generated.name)
                    shutil.copy2(generated.with_suffix('.dut.spice'), retained / generated.with_suffix('.dut.spice').name)
                    if (wd / 'hs_ic.txt').is_file():
                        shutil.copy2(wd / 'hs_ic.txt', retained / 'hs_ic.txt')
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
                    port_observation = collect(generated.with_suffix('.binding.json'), wd)
                    save(evidence / (deck['name'] + f'_stage{number}.ports.json'), port_observation)
                    if deck['name'] == 'av0':
                        with log.open('a') as stream:
                            stream.write('\ndut_quiescent_input_power_w = ' + format(av0_quiescent_power(port_observation), '.17g') + '\n')
                    record.setdefault('port_observations', []).append(port_observation)
                    text = log.read_text(errors='replace')
                    result.update(audit(text, stage, process['exit_code'], process['timed_out']))
                    if process['cancelled']:
                        result['issues'].append(STOP_REASON or 'harness cancelled')
                        result['complete'] = False
                    result.update(process=process, source=stage['source'], executed_deck_sha256=sha(generated))
                    persist_record(evidence, deck['name'] + '.json', record)
                    if not result['complete']:
                        raise PerfError(deck['name'] + ': ' + '; '.join(result['issues']))
                    if number == len(stages) - 1:
                        output = {deck['name'] + '.' + key: value for key, value in metrics(text).items()}
                        if json.loads(generated.with_suffix('.binding.json').read_text()).get('device_stress_plan'):
                            # Rated device-voltage stress from the saved native samples.
                            stress = reduce_device_stress(generated.with_suffix('.devstress.json'), wd)
                            record['device_stress'] = stress
                            save(evidence / (deck['name'] + '.device_stress.json'), stress)
                            output.update({deck['name'] + '.' + key: format(value, '.17g')
                                           for key, value in stress['metrics'].items()})
                        if base_deck(deck['name']) == 'cmrr':
                            # Gated CMRR: native 100 kHz value with the stated ceiling.
                            output.update(bounded_cmrr(output, deck['name']))
                        if base_deck(deck['name']) == 'av0':
                            response = wd / 'ac_response.data'
                            # Retain bounded source bytes even if parsing later fails.
                            if response.is_file() and response.stat().st_size <= MAX_RESPONSE_BYTES:
                                shutil.copy2(response, evidence / f"{deck['name']}_stage{number}.ac_response.data")
                            stability = qualify_file(response)
                            save(evidence / f"{deck['name']}_stage{number}.stability.json", stability)
                            record['stability'] = stability
                            # These are authoritative; scalar ngspice first-crossing
                            # and principal-phase prints remain diagnostics only.
                            output.update({deck['name'] + '.' + key: format(value, '.17g')
                                           for key, value in stability['metrics'].items()})
                        if base_deck(deck['name']) == 'ena_toggle':
                            # Finite for every completed transient, so a design that does not
                            # respond to ena fails the gates instead of missing a measurement.
                            response = wd / 'ena_response.data'
                            toggle = reduce_ena_toggle(response)
                            shutil.copy2(response, evidence / f"{deck['name']}_stage{number}.ena_response.data")
                            save(evidence / f"{deck['name']}_stage{number}.ena_toggle.json", toggle)
                            record['ena_toggle'] = toggle
                            output.update({deck['name'] + '.' + key: format(value, '.17g')
                                           for key, value in toggle['metrics'].items()})
                for stage_result in record['stages']:
                    stage_result['postprocessing_complete'] = True
                record['complete'] = True
            except (OSError, ValueError, PerfError, EvidenceError, subprocess.SubprocessError) as error:
                record['error'] = str(error)
            if deck.get('rails_gate'):
                key = deck['name'] + '.rails_offset_v'
                reason = record.pop('error', None)
                if reason is None and len(stages) < len(deck['stages']):
                    reason = rails_failure or 'supply-rail-R DUT unavailable'
                if reason is None and key not in output:
                    reason = 'no last rising vout=1.65 V crossing on the supply-rail-R ramp'
                if reason is None:
                    output = {key: output[key], deck['name'] + '.rails_valid': '1'}
                else:
                    output = {deck['name'] + '.rails_valid': '0'}
                    record['rails_unavailable'] = reason
                    print('PI_RAILS_UNAVAILABLE: ' + ' '.join(reason.split())[:400], flush=True)
                record['complete'] = True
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
            for key, (deck, name) in WORST_AXES.items():
                operands = [all_values.get(deck + suffix + '.' + name) for suffix in ('',) + CORNER_SUFFIXES]
                if all(operand is not None for operand in operands):
                    all_values[key] = format(min(float(operand) for operand in operands), '.17g')
        if STOP.is_set():
            summary['issues'].append(STOP_REASON or 'harness interrupted')
        if summary['issues']:
            raise PerfError('; '.join(summary['issues']))
        # Functional failure is a completed circuit outcome. The two scoring
        # policies consume this same contract without changing the simulation.
        summary['measurement_completeness'] = validate_measurements(all_values)
        summary['functional'] = evaluate_function(all_values)
        save(evidence / 'functional.json', summary['functional'])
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
