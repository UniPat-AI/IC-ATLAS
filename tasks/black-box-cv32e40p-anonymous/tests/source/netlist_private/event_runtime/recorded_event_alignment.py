"""Candidate transport adapter for the unchanged original binary_trace.replay.

Private review candidate only. No hardware execution, parser, initialization or
verdict algorithm is implemented here. The common actual event runner owns the
simulation. This adapter checks its complete original D/R transport and feeds
its actual observations to the original whole-case comparator.
"""
import gzip
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import sys

FIRST_INPUT_POLICY = 'first_original_D_installed_at_model_time_zero_then_original_events_unchanged'


def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def require(value, reason):
    if not value:
        raise RuntimeError(reason)


def pinned(ref):
    require(type(ref) is dict and isinstance(ref.get('path'), str), 'missing retained artifact')
    path = Path(ref['path'])
    require(path.is_absolute() and path.is_file() and sha(path) == ref.get('sha256'),
            'missing or changed retained artifact: ' + str(path))
    return path.resolve()


def original_events(source, case, interface):
    require(sha(source) == case['compressed_sha256'], 'original compressed trace changed')
    digest = hashlib.sha256()
    events = []
    counts = {'D': 0, 'R': 0, 'defined_bits': 0}
    last = 0
    with gzip.open(source, 'rb') as stream:
        for raw in stream:
            digest.update(raw)
            kind, tick, *words = raw.decode('ascii').split()
            require(kind in ('D', 'R'), 'invalid original operation')
            tick = int(tick)
            require(last <= tick <= 2**64 - 1, 'original timestamp range/order differs')
            last = tick
            ports = interface['inputs' if kind == 'D' else 'outputs']
            alphabet = '01' if kind == 'D' else '01x'
            require(len(words) == len(ports) and all(len(word) == width and not set(word) - set(alphabet)
                    for word, width in zip(words, ports.values())), 'original pin vector differs')
            if kind == 'R':
                counts['defined_bits'] += sum(word.count('0') + word.count('1') for word in words)
            events.append([kind, tick, [int(word, 2) for word in words] if kind == 'D' else None])
            counts[kind] += 1
    require(events and events[0][0] == 'D', 'original first complete input is absent')
    require(counts['R'] > 0 and counts['D'] == case['drives'] and counts['R'] == case['samples'],
            'original full case counts differ')
    require(digest.hexdigest() == case['uncompressed_sha256'], 'original decoded trace changed')
    return events, counts


def stimulus(events, interface):
    width = sum(interface['inputs'].values())
    digits = (width + 3) // 4
    result = []
    for index, (kind, tick, values) in enumerate(events):
        word = 0
        if kind == 'D':
            for value, bits in zip(values, interface['inputs'].values()):
                word = (word << bits) | value
            if index == 0:
                result.append('0 0 ' + format(word, '0' + str(digits) + 'x'))
        result.append(str(0 if kind == 'D' else 1) + ' ' + str(tick) + ' '
                      + format(word, '0' + str(digits) + 'x'))
    return result


def load_comparator(path, expected_sha256, dependency_sha256):
    path = Path(path).resolve(strict=True)
    require(sha(path) == expected_sha256, 'original comparator identity differs')
    require('iverilog_binary_sim.py' in dependency_sha256, 'original simulator interface dependency pin is missing')
    for name, digest in dependency_sha256.items():
        require(Path(name).name == name and sha(path.parent / name) == digest,
                'original comparator dependency changed: ' + name)
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location('_fresh_recorded_comparator_' + expected_sha256, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    required_objects = ['EventSimulation', 'CandidateSimulationError', 'schema', 'sha']
    imported = [(name, getattr(module,name)) for name in required_objects]
    imported += [(name,getattr(module,name)) for name in ('Checkpoints','TrustedFailure') if hasattr(module,name)]
    bindings = []
    for name, obj in imported:
        actual = Path(inspect.getsourcefile(obj)).resolve(strict=True)
        require(actual.parent == path.parent and actual.name in dependency_sha256
                and sha(actual) == dependency_sha256[actual.name],
                'original comparator imported a different/unpinned dependency: ' + name)
        bindings.append({'path': str(actual), 'sha256': dependency_sha256[actual.name],
                         'imported_path': str(actual)})
    return module, bindings


def compare_recorded(execution_ref, interface, source, case, *, comparator_path,
                     expected_comparator_sha256, dependency_sha256, strict=True):
    """Return the original case verdict; false is ordinary unless strict=True.

    execution_ref pins the common actual event runner's original execution JSON.
    No case ID/count is taken from the candidate or from the actual observations.
    """
    require(type(strict) is bool, 'strict mode must be Boolean')
    execution_path = pinned(execution_ref)
    execution = json.loads(execution_path.read_text())
    require(execution.get('format') == 'chip-direct-netlist-event-execution-v1',
            'complete common event execution required')
    require(type(execution.get('exit_code')) is int and execution['exit_code'] == 0
            and type(execution.get('compiler_uid')) is int and execution['compiler_uid'] >= 0
            and execution.get('timed_out') is False and execution.get('cleanup_errors') == []
            and execution.get('inputs_unchanged') is True
            and execution.get('completed_original_events') is True,
            'actual event runtime/cleanup/input integrity failure')
    require(execution.get('first_input_policy') == FIRST_INPUT_POLICY
            and type(execution.get('initial_first_pin_installations')) is int
            and execution['initial_first_pin_installations'] == 1
            and execution.get('no_state_initialization') is True
            and execution.get('new_physical_tick_added') is False,
            'actual original-constructor/event initialization profile differs')
    source = Path(source).resolve(strict=True)
    events, counts = original_events(source, case, interface)
    require(all(type(execution.get(key)) is int for key in ('original_complete_event_count',
            'original_complete_drive_count', 'original_complete_sample_count', 'original_final_time_fs'))
            and execution['original_complete_event_count'] == len(events)
            and execution.get('original_complete_drive_count') == counts['D']
            and execution.get('original_complete_sample_count') == counts['R']
            and execution.get('original_final_time_fs') == events[-1][1],
            'actual original complete event counts/time differ')
    normalized_path = pinned(execution['normalized_source_events'])
    normalized = json.loads(normalized_path.read_text())
    require(normalized.get('format') == 'chip-original-normalized-input-events-v1'
            and normalized.get('input_port_order') == list(interface['inputs'])
            and json.dumps(normalized.get('events'), separators=(',', ':'), allow_nan=False)
                == json.dumps(events, separators=(',', ':'), allow_nan=False),
            'actual complete original D/R vectors/order/timestamps differ')
    stimulus_path = pinned(execution['stimulus'])
    require(stimulus_path.read_text().splitlines() == stimulus(events, interface),
            'actual executed stimulus differs from the original constructor plus all D/R events')
    observed = pinned(execution['output'])
    refs = [execution_ref, execution['normalized_source_events'], execution['stimulus'], execution['output']]
    for key in ('compiled_model', 'compile_receipt', 'plugin'):
        pinned(execution[key]); refs.append(execution[key])
    argv = execution.get('argv')
    require(type(argv) is list and '+INPUT=' + str(stimulus_path) in argv
            and '+OUTPUT=' + str(observed) in argv and str(pinned(execution['compiled_model'])) in argv,
            'actual runtime argv does not consume the retained stimulus/model/output')
    cwd = Path(execution['cwd'])
    require(cwd.is_absolute(), 'actual runtime cwd is missing')
    stdout = cwd / 'case-replay.stdout'
    require(stdout.is_file() and sha(stdout) == execution.get('stdout_sha256'),
            'actual event completion stdout differs')
    require(f"COMPLETE {counts['D'] + 1} {counts['R']} {events[-1][1]}" in stdout.read_text().splitlines(),
            'actual original complete event marker is absent')
    refs.append({'path': str(stdout), 'sha256': sha(stdout)})
    comparison, dependencies = load_comparator(comparator_path, expected_comparator_sha256, dependency_sha256)
    comparison.schema(interface)
    instances = []
    maximum = comparison.EventSimulation.MAX_TIME_FS

    class RecordedEventSimulation:
        MAX_TIME_FS = maximum

        def __init__(self, model, pins_interface, initial_pins, **options):
            require(Path(model).resolve() == observed and pins_interface == interface,
                    'original comparator model/interface identity differs')
            require(initial_pins == dict(zip(interface['inputs'], events[0][2])),
                    'original constructor first full pins differ')
            self.time_fs = 0
            self.cursor = 0
            self.pending = False
            self.closed = False
            self.stream = observed.open('r', encoding='ascii')
            instances.append(self)

        def advance_fs(self, delta):
            require(not self.closed and not self.pending and type(delta) is int and delta >= 0
                    and self.cursor < len(events) and self.time_fs + delta == events[self.cursor][1],
                    'original comparator advance/order/timestamp differs')
            self.time_fs += delta
            self.pending = True

        def drive(self, pins):
            require(not self.closed and self.pending and self.cursor < len(events),
                    'unexpected original comparator drive')
            kind, tick, values = events[self.cursor]
            require(kind == 'D' and tick == self.time_fs and pins == dict(zip(interface['inputs'], values)),
                    'original comparator complete D pins/time/same-tick order differs')
            self.cursor += 1
            self.pending = False

        def read(self):
            require(not self.closed and self.pending and self.cursor < len(events)
                    and events[self.cursor][:2] == ['R', self.time_fs],
                    'original comparator complete R time/order differs')
            fields = self.stream.readline().lower().split()
            require(len(fields) == len(interface['outputs']) + 2
                    and fields[:2] == ['r', str(self.time_fs)], 'actual R output shape/time differs')
            outputs = {}
            for (name, width), bits in zip(interface['outputs'].items(), fields[2:]):
                require(len(bits) == width and not set(bits) - set('01xz'), 'actual output value is malformed')
                outputs[name] = int(bits, 2) if not set(bits) - set('01') else bits
            self.cursor += 1
            self.pending = False
            return {'outputs': outputs}

        def close(self):
            if self.closed:
                return
            try:
                require(self.cursor == len(events) and not self.pending
                        and self.time_fs == events[-1][1], 'original comparator left D/R events unconsumed')
                require(self.stream.read() == '', 'actual outputs contain unconsumed extra data')
            finally:
                self.stream.close()
                self.closed = True

    comparison.EventSimulation = RecordedEventSimulation
    result = comparison.replay(observed, interface, source, case)
    require(len(instances) == 1 and instances[0].closed and instances[0].cursor == len(events),
            'original comparator did not consume one complete fresh actual trace')
    require(type(result.get('passed')) is bool and result['samples'] == counts['R']
            and result['drives'] == counts['D'] and result['trace_samples'] == counts['R']
            and result['trace_drives'] == counts['D']
            and result['compared_binary_bits'] == counts['defined_bits']
            and result.get('candidate_execution_error') is None, 'original complete-case accounting differs')
    for ref in refs:
        pinned(ref)
    require(sha(source) == case['compressed_sha256'] and sha(comparator_path) == expected_comparator_sha256,
            'original trace/comparator changed during alignment')
    for ref in dependencies:
        pinned(ref)
    if strict:
        require(result['passed'] is True, 'actual complete-case outputs differ from original gold')
    return {'format': 'chip-recorded-original-event-alignment-candidate-v1', 'functional_case_id': case['name'],
            'case_result': result, 'samples': result['samples'],
            'oracle_defined_bits': result['compared_binary_bits'],
            'defined_bits_compared': result['compared_binary_bits'], 'cycle_exact': True,
            'comparator_path': str(Path(comparator_path).resolve()), 'comparator_sha256': expected_comparator_sha256,
            'comparator_locator': 'replay', 'original_function_executed_unmodified': True,
            'comparator_decoder_bindings': dependencies, 'observed': dict(execution['output']),
            'actual_execution': dict(execution_ref), 'normalized_source_events': dict(execution['normalized_source_events']),
            'compiled_model': dict(execution['compiled_model']),
            'original_D_R_events_consumed': len(events), 'same_tick_D_order_checked': True,
            'constructor_time_zero_installations': 1, 'strict': strict}
