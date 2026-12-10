"""Fixed finite event case through the unchanged public pin/time engine."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import native_sim
import native_pin_protocol


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def validate(document):
    if set(document) != {'format', 'initial_pins', 'events', 'sample_after_event_indices', 'sample_times_fs'}:
        raise ValueError('unexpected finite event case fields')
    if document['format'] != 'chip-public-raw-event-case-v1':
        raise ValueError('unsupported event case')
    validator = native_sim.EventSimulation.__new__(native_sim.EventSimulation)
    validator.time_fs = 0
    initial = document['initial_pins']
    if set(initial) != set(native_sim.INTERFACE['inputs']):
        raise ValueError('event case requires every public input explicitly')
    validator.validate_pins(initial)
    events = native_pin_protocol.validate_native(validator, {'op': 'events', 'events': document['events']})
    indices = []
    times = []
    total = 0
    for index, event in enumerate(events):
        if event['op'] == 'advance':
            total += event['fs']
        elif event['op'] == 'read':
            indices.append(index)
            times.append(total)
    if not indices or indices != document['sample_after_event_indices'] or times != document['sample_times_fs']:
        raise ValueError('sample indices/times must be exactly the declared public read operations')
    return document


def row(outputs):
    fields = []
    for port, width in native_sim.INTERFACE['outputs'].items():
        value = outputs[port]
        fields.append(format(value, '0' + str(width) + 'b') if type(value) is int else value)
    return ' '.join(fields) + '\n'


def execute(stimulus, netlist, cells, output, receipt):
    doc = validate(json.loads(Path(stimulus).read_text()))
    before = {str(path): sha(path) for path in [Path(netlist), Path(cells)]}
    result = {'format': 'chip-actual-public-event-case-execution-v1', 'completed': False,
              'stimulus_sha256': sha(stimulus), 'source_inputs': before,
              'native_engine_sha256': sha(HERE / 'native_sim.py'),
              'protocol_sha256': sha(HERE / 'native_pin_protocol.py'),
              'VPI_sha256': sha(HERE / 'reference_event.vpi'),
              'qualification_sha256': sha(HERE / 'output_qualification.py'),
              'interface_sha256': sha(HERE / 'interface.json'),
              'compiler': {'path': shutil.which('iverilog'), 'sha256': sha(shutil.which('iverilog'))},
              'runtime': {'path': shutil.which('vvp'), 'sha256': sha(shutil.which('vvp'))},
              'same_graph_official_model_no_P_initialization': True,
              'samples': [], 'started_epoch': time.time()}
    sim = None
    try:
        sim = native_sim.EventSimulation([netlist, cells], initial_pins=doc['initial_pins'])
        directory = Path(sim.directory.name)
        for name in ['native.vvp', 'harness.v', 'compile.stdout', 'compile.stderr']:
            target = Path(receipt).parent / ('event-' + name)
            shutil.copy2(directory / name, target)
            result[name] = {'path': str(target.resolve()), 'sha256': sha(target)}
        result['actual_model_PID'] = sim.proc.pid
        result['input_register_initial_values_are_explicit_caller_pins_only'] = True
        with Path(output).open('w') as stream:
            for index, event in enumerate(doc['events']):
                snapshot = native_pin_protocol.snapshot_native(sim, event)
                if event['op'] == 'read':
                    expected_time = doc['sample_times_fs'][len(result['samples'])]
                    if snapshot['time_fs'] != expected_time:
                        raise RuntimeError('native event time differs from explicit case sample time')
                    stream.write(row(snapshot['outputs']))
                    result['samples'].append({'event_index': index, 'time_fs': snapshot['time_fs'],
                                              'outputs': snapshot['outputs']})
        result.update(completed=True, sample_count=len(result['samples']), final_time_fs=sim.time_fs,
                      actual_output_sha256=sha(output), constructor_count=1,
                      single_continuous_instance_complete_prefix_and_case=True)
    finally:
        if sim is not None:
            sim.close()
            result['native_model_exit'] = sim.proc.returncode
            result['native_model_reaped'] = sim.proc.poll() is not None
        result['source_inputs_unchanged'] = all(sha(path) == digest for path, digest in before.items())
        result['finished_epoch'] = time.time()
        Path(receipt).write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    if not result['completed'] or not result['native_model_reaped'] or not result['source_inputs_unchanged']:
        raise RuntimeError('incomplete public-event case execution or cleanup')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ['stimulus', 'netlist', 'cells', 'output', 'receipt']:
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    result = execute(args.stimulus, args.netlist, args.cells, args.output, args.receipt)
    print(json.dumps({'completed': result['completed'], 'samples': result['sample_count'],
                      'final_time_fs': result['final_time_fs']}))
