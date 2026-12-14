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
from perf_budget import JUNCTION_SECONDS, limits
from audit_export import AuditArchive, EvidenceError, archive_directory, file_sha256
from fixture_audit import collect
from measurement_contract import evaluate_function
from source_input import flatten_source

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
        files[source.name] = EXPORT.file(source, member, required=source.suffix == '.spice'
                                         or source.name.endswith('.process.json') and source.exists())
    return {'directory': str(destination), 'files': files}


def retain_native_evidence(generated, log, deck_name, stage_number):
    sources = [generated, generated.with_suffix('.dut.spice'), log,
               Path(str(log) + '.process.json')]
    for optional in (generated.with_suffix('.binding.json'), generated.parent / 'hs_ic.txt'):
        if optional.is_file():
            sources.append(optional)
    return retain_files(ARCHIVE / 'stages' / deck_name / str(stage_number), sources)


def persist_record(evidence, name, record):
    path = evidence / name
    save(path, record)
    return retain_files(ARCHIVE / 'records' / path.stem, [path])


def export_final_evidence(temp, evidence, summary, metric_path, prepared, all_values):
    """Only bounded named diagnostics, before temporary directories disappear."""
    EXPORT.json({'role': os.environ.get('PERF_AUDIT_ROLE', 'public_selfcheck'),
                 'input': summary['input'], 'input_sha256': summary.get('input_sha256'),
                 'contract_sha256': summary.get('contract_sha256'),
                 'mode': summary['mode']}, 'input.json')
    if metric_path is not None:
        EXPORT.file(metric_path, 'metrics.txt', required=summary['complete'])
    EXPORT.text(''.join(key + '=' + value + '\n' for key, value in all_values.items()),
                'metrics.observed.txt', required=True)
    for path in sorted(evidence.glob('*.input.json')):
        EXPORT.file(path, 'input_bindings/' + path.name, required=True)
    for deck, wd, stages in prepared:
        for number, (_, generated, _) in enumerate(stages):
            retain_native_evidence(generated, evidence / (deck['name'] + f'_stage{number}.log'), deck['name'], number)
            binding = generated.with_suffix('.binding.json')
            if binding.is_file():
                for phase in json.loads(binding.read_text()).get('audit_phases', []):
                    data = (wd / phase['file']).resolve()
                    if not data.is_relative_to(wd.resolve()):
                        raise EvidenceError('Audit table escaped its stage directory')
                    EXPORT.file(data, f'diagnostics/{deck["name"]}/{number}/' + data.name,
                                required=summary['complete'])
    if temp is not None:
        # These are extraction proofs and executable inputs, never a raw waveform glob.
        for name in ('pex.spice', 'pex_rc.spice', 'source_flat.spice', 'dut.spice', 'dut_rc.spice'):
            source = temp / name
            if source.is_file():
                EXPORT.file(source, 'extraction/' + name)
            for suffix in ('.extraction.json', '.interface.json', '.capacitance_audit.json',
                           '.topology_preservation.json', '.physical_ports.json', '.ext',
                           '.transform.json', '.flatten.json'):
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
    # Completion is losslessly retained even when the native analysis failed.
    EXPORT.file(evidence / 'completion.json', 'completion.json', required=True)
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


def input_arguments(arguments):
    """Input representation only; no task-type, role or metric-filename branch."""
    args = list(arguments)
    mode = None
    if args[:1] in (['--pex'], ['--netlist']):
        mode = 'pex' if args.pop(0) == '--pex' else 'netlist'
    if len(args) > 1 or args and args[0].startswith('-'):
        raise PerfError('Expected one GDS or explicit source-netlist diagnostic input')
    if mode is None:
        mode = 'netlist' if args and Path(args[0]).suffix.lower() in ('.spice', '.sp', '.cir') else 'pex'
    default = '/app/layout.gds' if mode == 'pex' else '/app/given_netlist.spice'
    return mode, Path(args[0] if args else default).resolve()


def main():
    global STOP_REASON, ARCHIVE, EXPORT
    mode, source = input_arguments(sys.argv[1:])
    metric_path = Path(os.environ['PERF_METRICS']).resolve() if os.environ.get('PERF_METRICS') else None
    if metric_path:
        metric_path.unlink(missing_ok=True)
    ARCHIVE = archive_directory(metric_path.stem if metric_path else 'selfcheck')
    EXPORT = AuditArchive(ARCHIVE, limit_bytes=96 * 1024 * 1024, max_entries=512)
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
        summary['science_contract_sha256'] = sha(HERE / 'science_contract.json')
        summary['input_sha256'] = sha(source)
        print('completion evidence -> ' + str(evidence), flush=True)
        print('retained performance evidence -> ' + str(ARCHIVE), flush=True)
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
            summary['source_input_adapter'] = flatten_source(source, netlist, ports.split())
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
        if rc_required and mode == 'pex':
            rc_netlist = temp / 'pex_rc.spice'
            prep(['bash', str(HERE / 'extract_pex.sh'), str(source), str(rc_netlist)], temp, 'extract_rc', dict(extract_env, PEX_NO_RESIST='0'))
            rc_dut = temp / 'dut_rc.spice'
            prep([sys.executable, str(HERE / 'nf_to_m.py'), str(rc_netlist), str(rc_dut)], temp, 'nf_to_m_rc')
        extra = []
        prepared = []

        def splice(deck):
            # Each deck owns its directory; its splice only reads the shared DUT.
            wd = temp / deck['name']
            shutil.copytree(HERE / 'tb', wd)
            stages = []
            for number, stage in enumerate(deck['stages']):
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
            return deck, wd, stages

        with concurrent.futures.ThreadPoolExecutor(max_workers=budget['jobs']) as pool:
            spliced = [pool.submit(splice, deck) for deck in contract['decks']]
        # Declared deck order; a failure leaves the preceding decks listed, as serially.
        for future in spliced:
            prepared.append(future.result())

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
                    process = command(['ngspice', '-b', str(generated)], wd, log, int(stage.get('timeout_seconds', budget['per_stage_seconds'])), env)
                    # Preserve the original process before any parser can fail.
                    result = {'process': process, 'source': stage['source'],
                              'executed_deck_sha256': sha(generated),
                              'executed_dut_sha256': sha(generated.with_suffix('.dut.spice')), 'complete': False,
                              'analysis_audit_complete': False, 'postprocessing_complete': False}
                    record['stages'].append(result)
                    persist_record(evidence, deck['name'] + '.json', record)
                    text = log.read_text(errors='replace')
                    result.update(audit(text, stage, process['exit_code'], process['timed_out']))
                    result['analysis_audit_complete'] = True
                    if process['cancelled']:
                        result['issues'].append(STOP_REASON or 'harness cancelled')
                        result['complete'] = False
                    result['retained_native_evidence'] = retain_native_evidence(generated, log, deck['name'], number)
                    persist_record(evidence, deck['name'] + '.json', record)
                    if not result['complete']:
                        raise PerfError(deck['name'] + ': ' + '; '.join(result['issues']))
                    port_observation = collect(generated.with_suffix('.binding.json'), wd)
                    save(evidence / (deck['name'] + f'_stage{number}.ports.json'), port_observation)
                    if deck.get('junction_bias'):
                        junction_log = evidence / (deck['name'] + f'_stage{number}_junction.log')
                        checked([sys.executable, str(HERE / 'junction_bias.py'), str(generated.with_suffix('.junction.json')), str(wd)],
                                wd, junction_log, JUNCTION_SECONDS)
                        junction = json.loads(junction_log.read_text())
                        save(evidence / (deck['name'] + '.junction_bias.json'), junction)
                        for raw in wd.glob('junction_*.raw'):
                            raw.unlink()
                        with log.open('a') as stream:
                            stream.write('\njunction_forward_v = ' + format(junction['forward_v'], '.17g') + '\n')
                    if deck['name'] == 'dc_bandgap_simple':
                        power = port_observation['phases'][0]['DUT_positive_input_power']['power_w'] * 1
                        with log.open('a') as stream:
                            stream.write('\ndut_total_input_power_w = ' + format(power, '.17g') + '\n')
                    record.setdefault('port_observations', []).append(port_observation)
                    result['postprocessing_complete'] = True
                    text = log.read_text(errors='replace')
                    if number == len(stages) - 1:
                        output = {deck['name'] + '.' + key: value for key, value in metrics(text).items()}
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
        # A false functional result is a completed measurement; missing/nonfinite
        # required observations are errors before metrics can be published.
        summary['common_function'] = evaluate_function(all_values, HERE)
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
            export_final_evidence(temp, evidence, summary, metric_path, prepared, all_values)
        finally:
            if temp:
                shutil.rmtree(temp)



if __name__ == '__main__':
    raise SystemExit(main())
