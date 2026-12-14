"""Supervise one shared preparation and the bounded SC2 refinement runner."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

from device_stress import LIMITS_V, metric_key
from execution_budget import PREPARATION_SECONDS, NATIVE_SECONDS, CORNER_NATIVE_SECONDS, CLEANUP_SECONDS
from process_tree import run_bounded
from simulate import audited_command, audit_root, export_audit, CORNERS

HERE = Path(__file__).resolve().parent
# Published per process corner with prefix converter_measurements_<c>.
CORNER_KEYS = ('vcm_avg', 'vcm_min', 'vcm_max', 'vcm_pp', 'vcm_cycle_drift_v',
               'vcm_avg_vdd1p6', 'vcm_supply_slope', 'vcm_avg_load', 'load_current_na',
               'load_output_power_nw', 'dut_load_input_power_nw', 'load_efficiency',
               'load_current_gain', 'output_impedance_ohm')


def prepare(source, work):
    """One worker owns extraction, adaptation, binding and preparation copies."""
    commands = [
        ("prepare_extract", ['bash', str(HERE / 'extract_pex.sh'), str(source), str(work / 'pex.spice')]),
        ("prepare_nf", [sys.executable, '-B', str(HERE / 'nf_to_m.py'), str(work / 'pex.spice'), str(work / 'dut.spice')]),
    ]
    for name, command in commands:
        completed = audited_command(command, work, name, echo=True)
        if completed.returncode:
            raise subprocess.CalledProcessError(completed.returncode, command)
    # The scored fixture and the loaded-efficiency fixture bind the same DUT.
    for fixture, output, name in (('converter_measurements.spice', 'converter_measurements_ours.spice', 'prepare_binding'),
                                  ('converter_load_efficiency.spice', 'converter_load_efficiency_ours.spice', 'prepare_load_binding')):
        shutil.copyfile(HERE / 'tb' / fixture, work / fixture)
        command = [sys.executable, '-B', str(HERE / 'mk_perf_tb.py'), fixture, 'dut.spice', output]
        completed = audited_command(command, work, name, echo=True)
        if completed.returncode:
            raise subprocess.CalledProcessError(completed.returncode, command)
    # Process-corner fixtures (only the .lib section differs) bind the same DUT,
    # each corner into its own directory so the corner runs cannot share files.
    for corner in CORNERS:
        directory = work / ('corner_' + corner)
        directory.mkdir()
        for base, name in (('converter_measurements', 'prepare_binding_'),
                           ('converter_load_efficiency', 'prepare_load_binding_')):
            fixture = f'{directory.name}/{base}_{corner}.spice'
            shutil.copyfile(HERE / 'tb' / f'{base}_{corner}.spice', work / fixture)
            command = [sys.executable, '-B', str(HERE / 'mk_perf_tb.py'), fixture, 'dut.spice',
                       f'{directory.name}/{base}_{corner}_ours.spice']
            completed = audited_command(command, work, name + corner, echo=True)
            if completed.returncode:
                raise subprocess.CalledProcessError(completed.returncode, command)


def publish(work):
    # Last values include the full-precision output reductions from simulate.py.
    names = {'vcm_avg', 'vcm_min', 'vcm_max', 'vcm_pp', 'vcm_err_mv', 'vcm_pp_mv', 't_to_90pct', 'idd_na',
             'fixture_source_power_nw', 'power_step_relative_change', 'power_max_step_s',
             'dut_total_input_power_nw', 'dut_power_step_relative_change',
             'vcm_cycle_drift_v', 'output_step_max_change_v', 'vcm_avg_vdd1p6', 'vcm_supply_slope',
             'vcm_avg_load', 'load_current_na', 'load_output_power_nw', 'dut_load_input_power_nw',
             'load_efficiency', 'load_current_gain', 'output_impedance_ohm',
             'output_impedance_tt_ohm', 'load_efficiency_worst',
             *{f'vcm_cycle_{cycle}_mean_v' for cycle in range(20, 25)},
             *{metric_key(cls) for cls in LIMITS_V}}
    values = {}
    for line in (work / 'measurement.log').read_text().splitlines():
        match = re.match(r'\s*([a-zA-Z_][a-zA-Z_0-9]*)\s*=\s*([-+0-9.eE]+)(?:\s|$)', line)
        if match and match[1] in names:
            values[match[1]] = match[2]
    text = ''.join('converter_measurements.' + key + '=' + value + '\n'
                   for key, value in values.items())
    corners = work / 'sc2_corners.json'
    if corners.is_file():
        observed = json.loads(corners.read_text())['corners']
        for corner in CORNERS:
            for key in CORNER_KEYS:
                value = observed[corner].get(key)
                if value is not None:
                    text += f'converter_measurements_{corner}.{key}={value:.17g}\n'
    (work / 'metrics.txt').write_text(text)
    if os.environ.get('PERF_METRICS'):
        Path(os.environ['PERF_METRICS']).write_text(text)
    print(text, end='')


def main():
    args = sys.argv[1:]
    if args[:1] == ['--prepare']:
        if len(args) != 3:
            raise ValueError('Preparation needs an input GDS and work directory')
        prepare(Path(args[1]), Path(args[2]))
        return
    if args[:1] == ['--pex']:
        args = args[1:]
    if len(args) > 1:
        raise ValueError('Only one submitted GDS is accepted')
    source = Path(args[0] if args else '/app/layout.gds').resolve()
    native_limit = int(os.environ.get('PERF_TIMEOUT', str(NATIVE_SECONDS)))
    if not 0 < native_limit <= NATIVE_SECONDS:
        raise ValueError('PERF_TIMEOUT must be positive and at most 3000 seconds in total')
    record = {'preparation_limit_seconds': PREPARATION_SECONDS,
              'shared_refinement_limit_seconds': native_limit,
              'shared_corner_limit_seconds': CORNER_NATIVE_SECONDS, 'complete': False}
    evidence_root = audit_root()
    with tempfile.TemporaryDirectory(prefix='sc2-measure-') as directory:
        work = Path(directory)
        try:
            started = time.monotonic()
            preparation_log = work / 'preparation.log'
            try:
                with preparation_log.open('w') as stream:
                    prepared = run_bounded(
                        [sys.executable, '-B', str(Path(__file__).resolve()), '--prepare',
                         str(source), str(work)], timeout=PREPARATION_SECONDS,
                        cleanup_seconds=CLEANUP_SECONDS, cwd=work,
                        stdout=stream, stderr=subprocess.STDOUT)
            except subprocess.TimeoutExpired as error:
                record['preparation'] = {'timed_out': True,
                                         'elapsed_seconds': time.monotonic() - started,
                                         'descendant_cleanup': error.cleanup}
                raise
            finally:
                if preparation_log.exists():
                    with preparation_log.open(errors='replace') as stream:
                        for line in stream:
                            print(line, end='')
            record['preparation'] = {'elapsed_seconds': time.monotonic() - started,
                                     'exit_code': prepared.returncode,
                                     'descendant_cleanup': prepared.descendant_cleanup}
            if prepared.returncode != 0:
                raise ValueError('Shared preparation failed with exit ' + str(prepared.returncode))
            command = [sys.executable, '-B', str(HERE / 'simulate.py'),
                       'converter_measurements_ours.spice', 'measurement.log',
                       '--timeout', str(native_limit),
                       '--corner-timeout', str(CORNER_NATIVE_SECONDS)]
            started = time.monotonic()
            try:
                # TT refinement (native_limit) and the separate concurrent corner deadline.
                simulated = run_bounded(command, timeout=native_limit + CORNER_NATIVE_SECONDS,
                                        cleanup_seconds=CLEANUP_SECONDS, cwd=work)
            except subprocess.TimeoutExpired as error:
                record['refinement'] = {'timed_out': True,
                                        'elapsed_seconds': time.monotonic() - started,
                                        'descendant_cleanup': error.cleanup}
                raise
            record['refinement'] = {'elapsed_seconds': time.monotonic() - started,
                                    'exit_code': simulated.returncode,
                                    'descendant_cleanup': simulated.descendant_cleanup}
            if simulated.returncode != 0:
                raise ValueError('Shared refinement failed with exit ' + str(simulated.returncode))
            publish(work)
            record['complete'] = True
        except BaseException as error:
            record['exception'] = {'type': type(error).__name__, 'message': str(error)[-8192:]}
            raise
        finally:
            export_audit(work, evidence_root, 0 if record['complete'] else 1,
                         source, work / 'metrics.txt', os.environ.get('PERF_SC2_COMPLETION'), stages=record)



if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError) as error:
        print('PERF_ERROR: ' + str(error), file=sys.stderr)
        raise SystemExit(65) from error
