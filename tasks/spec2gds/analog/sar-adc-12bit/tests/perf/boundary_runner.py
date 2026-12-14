#!/usr/bin/env python3
"""Finite multi-input/direction scan, preserving the physical task and PEX recipe."""
import concurrent.futures
import json
import math
import os
from pathlib import Path
import shutil
import signal
import sys
import tempfile
import threading
import time

from analysis_completion import audit, instrument, metrics
import device_stress
from perf_budget import limits
import perf_runner as process
from audit_export import EvidenceError
from mk_perf_tb import prepare
from port_audit import read_audit, publish
from sar_boundary import (DIGITAL_LEVELS_V, NOMINAL_DIGITAL_V, NOMINAL_LIB_SECTION, PROCESS_SECTIONS,
                          code_grid, estimated_level, evaluate, hold_cycles, make_deck, next_carry_stage,
                          refine_interval, summarize, summarize_carries, summarize_digital_supply, summarize_hold,
                          summarize_process_corners, update_carry_stage)

HERE = Path(__file__).resolve().parent


def main():
    args = sys.argv[1:]
    if args and args[0] != '--pex':
        raise ValueError('Only --pex [layout.gds] is supported; submit GDS only')
    args = args[1:] if args else []
    mode = 'pex'
    if len(args) > 1:
        raise ValueError('Expected one GDS path')
    source = Path(args[0] if args else '/app/layout.gds').resolve()
    metric = Path(os.environ['PERF_METRICS']).resolve() if os.environ.get('PERF_METRICS') else None
    if metric:
        metric.unlink(missing_ok=True)
    evidence = Path(tempfile.mkdtemp(prefix=(metric.name if metric else 'boundary') + '.evidence.',
                                    dir=metric.parent if metric else None))
    work = Path(tempfile.mkdtemp(prefix='sar_boundary_'))
    summary = {'schema': 'ams.sar-multiboundary-completion.v1', 'complete': False,
               'mode': mode, 'input': str(source), 'evidence': str(evidence), 'cases': [], 'issues': []}
    timer = None
    process.STOP.clear()
    try:
        process.start_evidence(source, metric)
        summary.update(staging_evidence=str(evidence), retained_audit=str(process.EXPORT.path),
                       evidence_lifetime='Scoring staging is temporary; explicitly requested public selfcheck output remains caller-owned.',
                       archive_budget_scope='Automatic audit archive only: runner 60 MiB plus scoring harness 4 MiB; not a whole-workspace limit.')
        contract = json.loads((HERE / 'analysis_contract.json').read_text())
        if contract.get('schema') != 'ams.spec-sar-multiboundary.v6':
            raise ValueError('Unsupported measurement contract')
        fractions = contract['input_fractions']
        if sorted(set(fractions)) != fractions or not all(0 < x < 1 for x in fractions):
            raise ValueError('Invalid input sampling grid')
        corner_spec = contract['digital_supply_corners']
        corner_cases = corner_spec['cases']
        if (not corner_cases or len({c['name'] for c in corner_cases}) != len(corner_cases)
                or not all(c['digital_v'] in DIGITAL_LEVELS_V and c['digital_v'] != NOMINAL_DIGITAL_V
                           and c['direction'] in ('up', 'down') and type(c['input_index']) is int
                           and 0 <= c['input_index'] < len(fractions) for c in corner_cases)
                or not 0 < corner_spec['max_shift_lsb'] < 4096):
            raise ValueError('Invalid digital-supply corner declaration')
        process_spec = contract['process_corners']
        process_cases = process_spec['cases']
        names = [c['name'] for c in corner_cases + process_cases]
        if (not process_cases or len(set(names)) != len(names)
                or not all(c['lib_section'] in PROCESS_SECTIONS and c['direction'] in ('up', 'down')
                           and type(c['input_index']) is int and 0 <= c['input_index'] < len(fractions)
                           for c in process_cases)
                or not 0 < process_spec['max_shift_lsb'] < 4096):
            raise ValueError('Invalid process-corner declaration')
        stress_spec = contract['device_voltage']
        if (not stress_spec['cases'] or not stress_spec['hold_ns'] > 0
                or not set(stress_spec['cases']) <= {f'p{i}_{d}' for i in range(len(fractions)) for d in ('up', 'down')}):
            raise ValueError('Invalid device-voltage declaration')
        carry_spec = contract['code_monotonicity']
        carry_codes = [carry for chain in carry_spec['chains'] for carry in chain]
        if (not carry_codes or len(set(carry_codes)) != len(carry_codes)
                or any(type(c) is not int or not 0 < c < 4096 for c in carry_codes)
                or carry_spec['rounds'] < 1 or not carry_spec['half_window_lsb'] > 0):
            raise ValueError('Invalid carry-monotonicity declaration')
        hold_spec = contract['hold_isolation']
        if (not hold_spec['steps'] or hold_spec['max_shift_lsb'] >= hold_spec['out_of_window_shift_lsb']
                or not all(type(s['input_index']) is int and 0 <= s['input_index'] < len(fractions)
                           for s in hold_spec['steps'])):
            raise ValueError('Invalid hold-isolation declaration')
        if len(contract['decks']) != (2 * len(fractions) + len(corner_cases) + len(process_cases)
                                      + len(carry_spec['chains']) + 1):
            raise ValueError('Declared case chains do not cover the nominal and corner cases')
        budget = limits(HERE)
        summary.update(budget=budget, contract_sha256=process.sha(HERE / 'analysis_contract.json'),
                       input_sha256=process.sha(source))
        print('completion evidence -> ' + str(evidence), flush=True)
        print('runtime budget -> ' + json.dumps(budget), flush=True)
        for relative in ('analysis_contract.json', 'tb/boundary_template.spice', 'sar_boundary.py',
                         'mk_perf_tb.py', 'nf_to_m.py', 'interface.json', 'device_stress.py'):
            path = HERE / relative
            if path.is_file():
                process.retain_input(path, 'frozen_method_input')

        def stop(signum=None, _frame=None):
            process.STOP_REASON = f'signal {signum}' if signum else 'total harness deadline exceeded'
            process.STOP.set()

        signal.signal(signal.SIGTERM, stop)
        signal.signal(signal.SIGINT, stop)
        timer = threading.Timer(budget['total_seconds'], stop)
        timer.daemon = True
        timer.start()
        prep_end = time.monotonic() + budget['prep_seconds']

        def prep(argv, label):
            remaining = prep_end - time.monotonic()
            if remaining <= 0:
                raise process.PerfError('Shared extraction/preparation deadline exceeded')
            return process.checked(argv, work, evidence / (label + '.log'), remaining)

        netlist = source
        if mode == 'pex':
            netlist = work / 'pex.spice'
            prep(['bash', str(HERE / 'extract_pex.sh'), str(source), str(netlist)], 'extract')
        dut = work / 'dut.spice'
        prep([sys.executable, str(HERE / 'nf_to_m.py'), str(netlist), str(dut)], 'nf_to_m')
        native = json.loads(Path(str(netlist) + '.native_interface.json').read_text())
        native.update(source_export_sha256=process.sha(netlist),
                      translated_candidate_sha256=process.sha(dut),
                      translator_sha256=process.sha(HERE / 'nf_to_m.py'))
        canonical = Path(str(netlist) + '.canonical.actual.json')
        if canonical.is_file():
            native['lossless_serialization'] = json.loads(canonical.read_text())
        process.save(Path(str(dut) + '.native_interface.json'), native)
        text = (HERE / 'tb/boundary_template.spice').read_text()
        interface = json.loads((HERE / 'interface.json').read_text())
        bindings = interface['decks']['boundary_template.spice']
        summary['dut_sha256'] = process.sha(dut)
        summary['template_sha256'] = process.sha(HERE / 'tb/boundary_template.spice')
        # Native qualification can reuse the exact extracted input for a finer
        # time-step control. These are netlists, not retained waveform dumps.
        shutil.copyfile(netlist, evidence / 'input_netlist.spice')
        shutil.copyfile(dut, evidence / 'translated_dut.spice')
        process.save(evidence / 'native_interface.json', native)
        # One exact input-bound namespace and pinned-model closure audit is
        # shared by all stages. Each stage still binds its own real fixture
        # and retains links to the immutable native and simulation inputs.
        seed_fixture = work / 'seed.fixture.spice'
        seed_fixture.write_text(make_deck(text, code_grid(0,4095,256,'up'),
                                         3.3 * fractions[0], contract['time_step_ns'])[0])
        seed_deck = work / 'seed.spice'
        seed_binding = prepare(seed_fixture, dut, bindings, seed_deck, native)
        namespace_cache = {
            'candidate_sha256': seed_binding['candidate_sha256'],
            'namespace': seed_binding['namespace'],
            'native_input': str(seed_deck.with_suffix('.native_input.spice')),
            'included_candidate': str(seed_deck.with_suffix('.dut.spice')),
            'model_dependency_lines': seed_binding['model_dependency_lines'],
            'model_global_audit': seed_binding['model_global_audit']}
        process.retain_input(netlist, 'native_PEX_input')
        process.retain_input(dut, 'translated_DUT')
        process.retain_input(Path(str(dut) + '.native_interface.json'), 'native_interface_proof')
        process.retain_stage_inputs(seed_deck)
        process.EXPORT.json(namespace_cache['model_global_audit'], 'model-closure.json')
        process.EXPORT.json(namespace_cache['namespace'], 'namespace.json')
        # A process corner changes only the section name on the model-library
        # line, so each declared section binds its own dependency lines and
        # model audit once, from its own seed fixture of the same candidate.
        caches = {NOMINAL_LIB_SECTION: namespace_cache}
        for section in sorted({c['lib_section'] for c in process_cases}):
            section_fixture = work / f'seed_{section}.fixture.spice'
            section_fixture.write_text(make_deck(text, code_grid(0, 4095, 256, 'up'), 3.3 * fractions[0],
                                                 contract['time_step_ns'], NOMINAL_DIGITAL_V, section)[0])
            section_deck = work / f'seed_{section}.spice'
            section_binding = prepare(section_fixture, dut, bindings, section_deck, native)
            caches[section] = {
                'candidate_sha256': section_binding['candidate_sha256'],
                'namespace': section_binding['namespace'],
                'native_input': str(section_deck.with_suffix('.native_input.spice')),
                'included_candidate': str(section_deck.with_suffix('.dut.spice')),
                'model_dependency_lines': section_binding['model_dependency_lines'],
                'model_global_audit': section_binding['model_global_audit']}
            process.retain_stage_inputs(section_deck)
        # Device terminal voltages are observed on the declared nominal cases
        # only: the same transient also writes these node voltages.
        stress_pairs, stress_counts, stress_formals = device_stress.terminal_pairs(
            Path(namespace_cache['included_candidate']).read_text())
        instance = next(row for row in seed_deck.read_text().splitlines() if row.startswith('XDUT '))
        stress_nodes, stress_vectors = device_stress.node_vectors(stress_pairs, stress_formals, instance.split()[1:-1])
        summary['device_voltage'] = {'device_counts': stress_counts,
                                     'unique_terminal_pairs': {k: len(v) for k, v in stress_pairs.items()},
                                     'saved_nodes': len(stress_nodes)}

        def execute(input_index, direction, corner=None):
            # A digital-supply corner changes only the digital-domain level
            # (vccd/adc_ena and the code/reset/hold driver high level); a
            # process corner changes only the model-library section. Neither
            # has a power role.
            digital_v = corner.get('digital_v', NOMINAL_DIGITAL_V) if corner else NOMINAL_DIGITAL_V
            lib_section = corner.get('lib_section', NOMINAL_LIB_SECTION) if corner else NOMINAL_LIB_SECTION
            record = {'input_index': input_index, 'direction': direction,
                      'input_v': 3.3 * fractions[input_index], 'stages': [], 'complete': False,
                      'functional_passed': False, 'digital_supply_v': digital_v,
                      'lib_section': lib_section}
            case_name = corner['name'] if corner else f'p{input_index}_{direction}'
            if corner:
                record['corner'] = corner['name']
                record['corner_kind'] = 'process' if 'lib_section' in corner else 'digital_supply'
            stress_case = corner is None and case_name in stress_spec['cases'] and bool(stress_vectors)
            wd = work / case_name
            wd.mkdir()
            low, high = 0, 4095
            try:
                for number, step in enumerate(contract['code_steps']):
                    codes = code_grid(low, high, step, direction)
                    if len(codes) > contract['max_samples_per_stage']:
                        raise ValueError('Scan exceeds the declared sample bound')
                    source_text, stage = make_deck(text, codes, record['input_v'], contract['time_step_ns'],
                                                   digital_v, lib_section)
                    source_text = source_text.replace(' GND ', ' 0 ')
                    fixture = wd / f'stage{number}.fixture.spice'
                    fixture.write_text(source_text)
                    deck = wd / f'stage{number}.spice'
                    binding = prepare(fixture, dut, bindings, deck, native,
                                      observe_ports=number == 0 and corner is None,
                                      namespace_cache=caches[lib_section])
                    deck.write_text(instrument(deck.read_text(), stage))
                    stress_file = f'device_stress_stage{number}.data'
                    if stress_case:
                        deck.write_text(device_stress.instrument(deck.read_text(), stress_vectors, stress_file))
                    prefix = evidence / (case_name + f'_stage{number}')
                    process.save(Path(str(prefix) + '.input.json'), {
                        'input_v': record['input_v'], 'direction': direction, 'codes': codes,
                        'analysis_contract': stage, 'deck_sha256': process.sha(deck),
                        'dut_sha256': process.sha(deck.with_suffix('.dut.spice')),
                        'binding_sha256': process.sha(deck.with_suffix('.binding.json'))})
                    process.retain_stage_inputs(deck)
                    log = Path(str(prefix) + '.log')
                    run = process.command(['ngspice', '-b', str(deck)], wd, log,
                                          budget['per_stage_seconds'])
                    contents = log.read_text(errors='replace')
                    completed = audit(contents, stage, run['exit_code'], run['timed_out'])
                    retained = process.retain_native_evidence(
                        deck, log, case_name, number, metric.stem if metric else 'selfcheck')
                    if run['cancelled']:
                        completed['complete'] = False
                        completed['issues'].append(process.STOP_REASON)
                    if not completed['complete']:
                        process.save(Path(str(prefix) + '.actual.json'), {
                            'process': run, 'analysis': completed, 'retained_native_evidence': retained})
                        raise process.PerfError('; '.join(completed['issues']))
                    if stress_case:
                        columns = device_stress.read_columns(wd / stress_file, len(stress_vectors),
                                                             stage['analyses'][0]['stop'])
                        device_stress.merge(record.setdefault('device_stress', {}),
                                            device_stress.reduce_stage(columns, stress_nodes, stress_pairs,
                                                                       stress_spec['hold_ns'] * 1e-9),
                                            f'{case_name}/stage{number}')
                        (wd / stress_file).unlink()
                    observed = metrics(contents)
                    values = [float(observed[key]) for key in stage['required_samples']]
                    function = evaluate(codes, values, qualify_endpoints=number == 0)
                    detail = {'process': run, 'analysis': completed, 'function': function,
                              'retained_native_evidence': retained}
                    if number == 0 and corner is None:
                        if len(codes) != 17 or set(codes) != set(range(0,4096,256)) | {4095}:
                            raise ValueError('Power requires the fixed 17-code coarse schedule')
                        endpoint = stage['analyses'][0]['stop']
                        if endpoint != contract['power_measurement']['window_s'][1]:
                            raise ValueError('Coarse power window differs from the declared contract')
                        if len(binding['audit_files']) != 1:
                            raise ValueError('Coarse power requires one complete transient audit')
                        item = binding['audit_files'][0]
                        raw = wd / item['file']
                        observation = read_audit(raw, binding, endpoint=endpoint, first_sample_max=0.0)
                        if observation['window_s'] != [0.0, endpoint]:
                            raise ValueError('Power axis requires complete observed 0..T interval')
                        for channel in binding['channels']:
                            observation['ports'][channel['port']].update(
                                covered_ports=channel['covered_ports'],
                                individual_alias_currents_identifiable=channel['individual_alias_currents_identifiable'])
                        record['port_current_energy_audit'] = {'binding': binding, 'phases': {'coarse': observation}}
                        record['positive_input_power_w'] = observation['totals']['positive_energy_into_dut_j'] / endpoint
                        shutil.copyfile(raw, Path(str(prefix) + '.port_audit.data'))
                    record['stages'].append(detail)
                    process.save(Path(str(prefix) + '.actual.json'), detail)
                    if not function['passed']:
                        record['functional_issues'] = function['issues']
                        break
                    record['bracket'] = function['bracket']
                    low, high = refine_interval(record['bracket'], step)
                else:
                    record['functional_passed'] = True
                record['complete'] = True
            except (OSError, ValueError, process.PerfError, EvidenceError) as error:
                record['error'] = str(error)
            process.save(evidence / (case_name + '.json'), record)
            print(case_name + ': ' + ('complete' if record['complete'] else 'error') +
                  ', function=' + str(record['functional_passed']), flush=True)
            return record

        def private_stage(name, wd, number, source_text, stage, codes, levels):
            # An ordinary fresh deck of the same fixture and cycle; only adc_in
            # differs between its acquisition cycles.
            source_text = source_text.replace(' GND ', ' 0 ')
            fixture = wd / f'stage{number}.fixture.spice'
            fixture.write_text(source_text)
            deck = wd / f'stage{number}.spice'
            prepare(fixture, dut, bindings, deck, native, observe_ports=False,
                    namespace_cache=caches[NOMINAL_LIB_SECTION])
            deck.write_text(instrument(deck.read_text(), stage))
            prefix = evidence / (name + f'_stage{number}')
            process.save(Path(str(prefix) + '.input.json'), {
                'codes': codes, 'levels': levels, 'analysis_contract': stage,
                'deck_sha256': process.sha(deck), 'dut_sha256': process.sha(deck.with_suffix('.dut.spice')),
                'binding_sha256': process.sha(deck.with_suffix('.binding.json'))})
            process.retain_stage_inputs(deck)
            log = Path(str(prefix) + '.log')
            run = process.command(['ngspice', '-b', str(deck)], wd, log, budget['per_stage_seconds'])
            contents = log.read_text(errors='replace')
            completed = audit(contents, stage, run['exit_code'], run['timed_out'])
            retained = process.retain_native_evidence(
                deck, log, name, number, metric.stem if metric else 'selfcheck')
            if run['cancelled']:
                completed['complete'] = False
                completed['issues'].append(process.STOP_REASON)
            detail = {'process': run, 'analysis': completed, 'retained_native_evidence': retained}
            process.save(Path(str(prefix) + '.actual.json'), detail)
            if not completed['complete']:
                raise process.PerfError('; '.join(completed['issues']))
            observed = metrics(contents)
            values = [float(observed[key]) for key in stage['required_samples']]
            if not all(math.isfinite(value) for value in values):
                raise ValueError('Nonfinite comparator sample')
            return values

        def execute_carries(name, carries, estimates):
            half = carry_spec['half_window_lsb']
            rounds = carry_spec['rounds']
            state = {carry: {'low': max(estimates[carry] - half, 0.5), 'high': min(estimates[carry] + half, 4095.5),
                             'seen_low': False, 'seen_high': False} for carry in carries}
            record = {'carry_chain': name, 'carries': state, 'complete': False, 'stages': []}
            wd = work / name
            wd.mkdir()
            try:
                for number in range(rounds + 1):
                    codes, levels = next_carry_stage(state, rounds, number)
                    source_text, stage = make_deck(text, codes, None, contract['time_step_ns'],
                                                   inputs=[3.3 * level / 4096 for level in levels])
                    values = private_stage(name, wd, number, source_text, stage, codes, levels)
                    update_carry_stage(state, rounds, number, codes, levels, values)
                    record['stages'].append({'codes': codes, 'levels_lsb': levels, 'samples_v': values})
                record['complete'] = True
            except (OSError, ValueError, process.PerfError, EvidenceError) as error:
                record['error'] = str(error)
            process.save(evidence / (name + '.json'), record)
            print(name + ': ' + ('complete' if record['complete'] else 'error'), flush=True)
            return record

        def carry_chain(name, carries, estimates):
            with process.case_worker(budget['jobs']):
                return execute_carries(name, carries, estimates)

        def hold_chain(name, rows):
            record = {'hold_chain': name, 'complete': False, 'values': []}
            wd = work / name
            with process.case_worker(budget['jobs']):
                try:
                    wd.mkdir()
                    # One stage per input level, each no longer than a search stage.
                    for number, level in enumerate(sorted({row[2] for row in rows})):
                        group = [row for row in rows if row[2] == level]
                        codes, levels = [row[1] for row in group], [row[2] for row in group]
                        source_text, stage = make_deck(text, codes, None, contract['time_step_ns'], inputs=levels,
                                                       input_step=(hold_spec['step_on_ns'], hold_spec['step_off_ns'],
                                                                   [row[3] for row in group]))
                        record['values'] += private_stage(name, wd, number, source_text, stage, codes, levels)
                    record['complete'] = True
                except (OSError, ValueError, process.PerfError, EvidenceError) as error:
                    record['error'] = str(error)
            process.save(evidence / (name + '.json'), record)
            print(name + ': ' + ('complete' if record['complete'] else 'error'), flush=True)
            return record

        def chain(input_index, direction, corner=None):
            # One case worker per chain; shared with a concurrent distinct
            # candidate/oracle invocation when measurement.py requests it.
            with process.case_worker(budget['jobs']):
                return execute(input_index, direction, corner)

        jobs = [(i, d, None) for i in range(len(fractions)) for d in ('up', 'down')]
        jobs += [(c['input_index'], c['direction'], c) for c in corner_cases]
        jobs += [(c['input_index'], c['direction'], c) for c in process_cases]
        with concurrent.futures.ThreadPoolExecutor(max_workers=budget['jobs']) as pool:
            futures = [pool.submit(chain, i, d, c) for i, d, c in jobs]
            for future in futures:
                record = future.result()
                summary['cases'].append(record)
                if not record['complete']:
                    summary['issues'].append(record.get('error', 'Case incomplete'))
        if process.STOP.is_set():
            summary['issues'].append(process.STOP_REASON)
        if summary['issues']:
            raise process.PerfError('; '.join(summary['issues']))
        nominal = [record for record in summary['cases'] if 'corner' not in record]
        corners = [record for record in summary['cases'] if record.get('corner_kind') == 'digital_supply']
        process_corners = [record for record in summary['cases'] if record.get('corner_kind') == 'process']
        values = summarize(nominal, fractions)
        values.update(summarize_digital_supply(corners, values, corner_spec))
        values.update(summarize_process_corners(process_corners, values, process_spec))
        stress_values, stress_detail = device_stress.summarize(
            [record for record in nominal if f"p{record['input_index']}_{record['direction']}" in stress_spec['cases']],
            stress_spec)
        values.update(stress_values)
        summary['device_voltage']['worst'] = stress_detail
        # The carry search and the hold deck need this candidate's own nominal
        # boundaries, so they run after them and only when they qualified.
        carry_records = []
        hold_rows, hold_record = [], {'values': []}
        if values['adc_multi_boundary.function_pass'] == 1:
            estimates = {carry: estimated_level(carry - 1, fractions, values) for carry in carry_codes}
            names = [deck['name'] for deck in contract['decks'] if deck['name'].startswith('mono_')]
            hold_rows = hold_cycles(fractions, values, hold_spec)
            with concurrent.futures.ThreadPoolExecutor(max_workers=budget['jobs']) as pool:
                futures = [pool.submit(carry_chain, name, carries, estimates)
                           for name, carries in zip(names, carry_spec['chains'])]
                held = pool.submit(hold_chain, 'hold_0', hold_rows)
                for future in futures + [held]:
                    record = future.result()
                    if future is held:
                        hold_record = record
                    else:
                        carry_records.append(record)
                    if not record['complete']:
                        summary['issues'].append(record.get('error', 'Private chain incomplete'))
            if process.STOP.is_set():
                summary['issues'].append(process.STOP_REASON)
            if summary['issues']:
                raise process.PerfError('; '.join(summary['issues']))
        summary['code_monotonicity'] = carry_records
        values.update(summarize_carries(carry_records, values, carry_spec))
        summary['hold_isolation'] = hold_record
        values.update(summarize_hold(hold_rows, hold_record['values'], values, hold_spec))
        values['adc_multi_boundary.maximum_positive_input_power_w'] = max(
            record['positive_input_power_w'] for record in nominal)
        summary['power_measurement'] = contract['power_measurement']
        publish({f'p{record["input_index"]}_{record["direction"]}': record['port_current_energy_audit']
                 for record in nominal},
                {'task': contract['task'], 'schema': contract['schema'],
                 'power_measurement': contract['power_measurement'],
                 'scope': 'all actual native DUT physical port groups; fixed coarse stages only'})
        summary['metrics'] = values
        if metric:
            pending = metric.with_suffix(metric.suffix + '.pending')
            pending.write_text(''.join(f'{key}={value!r}\n' for key, value in values.items()))
            pending.replace(metric)
        for key, value in values.items():
            print(f'{key}={value!r}')
        summary['complete'] = True
        return 0
    except (OSError, ValueError, process.PerfError, EvidenceError) as error:
        summary['issues'].append(str(error))
        print('PERF_ERROR: ' + str(error), flush=True)
        return 65
    finally:
        if timer:
            timer.cancel()
        process.save(evidence / 'completion.json', summary)
        if metric:
            process.save(Path(str(metric) + '.completion.json'), summary)
        try:
            if process.EXPORT is not None:
                process.finish_evidence(work, evidence, metric, summary)
        finally:
            shutil.rmtree(work)


if __name__ == '__main__':
    raise SystemExit(main())
