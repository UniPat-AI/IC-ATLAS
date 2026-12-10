"""Mechanical actual-event serialization into the frozen canonical API.

The sole producer descriptor authorizes the new external-memory reference
source and its ordered event transport. Actual INIT_Q/model/functional
execution bindings are separate; no universal simulator equivalence is claimed.
"""
import hashlib
import importlib.util
import io
import json
import tempfile
from pathlib import Path


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def checked(item):
    path = Path(item['path'])
    if not path.is_absolute() or sha(path) != item['sha256']:
        raise ValueError('changed recorded input artifact')
    return path


def read(item):
    return json.loads(checked(item).read_text())


def module(item, name):
    path = checked(item)
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def public_input(normalized, interface):
    """Serialize all recorded D/R; no dropping, coalescing or added prefix."""
    if (normalized['format'] != 'chip-original-normalized-input-events-v1'
            or normalized['input_port_order'] != list(interface['inputs'])):
        raise ValueError('ordered recorded interface differs')
    stream = io.BytesIO()
    last = 0
    for op, tick, values in normalized['events']:
        if type(tick) is not int or not last <= tick <= 2**64-1:
            raise ValueError('invalid recorded event time')
        last = tick
        if op == 'D':
            if len(values) != len(interface['inputs']):
                raise ValueError('incomplete atomic drive')
            words = []
            for value, width in zip(values, interface['inputs'].values()):
                if type(value) is not int or not 0 <= value < 2**width:
                    raise ValueError('drive outside public bit width')
                words.append(format(value, '0%db' % width))
            stream.write(('D %d %s\n' % (tick, ' '.join(words))).encode())
        elif op == 'R' and values is None:
            stream.write(('R %d\n' % tick).encode())
        else:
            raise ValueError('unknown recorded event')
    return stream.getvalue()


def bind_actual_inputs(cfg, full):
    canonical = module(cfg['canonical_api'], '_cv_new_boundary_canonical_api')
    release = read(cfg['gold_release'])
    current = read(cfg['current_gold_config'])
    if (current['producer'] != cfg['gold_release']
            or release.get('format') != 'chip-native-final-gold-release-v5'
            or release['canonical_api'] != cfg['canonical_api']
            or release['canonical_descriptor'] != cfg['canonical_descriptor']
            or release['case_ids'] != cfg['expected_case_ids']):
        raise ValueError('canonical descriptor detached from trusted final-gold release')
    # The complete original source/protocol closure was verified at release.
    # Keep the same frozen API, descriptor bytes/context and input algorithm;
    # runtime consumes their exact pinned release rather than archived source.
    descriptor = canonical.load_configuration(
        configuration_id='default', task_kind='cv32e40p',
        descriptor_path=checked(cfg['canonical_descriptor']))
    if (descriptor['configuration_context_sha256'] != release['canonical_context_sha256']
            or canonical.policy_sha256() != release['canonical_policy_sha256']):
        raise ValueError('released canonical input meaning changed')
    interface = read(full['interface'])
    canonical_interface = {group: dict(descriptor['context'][group]) for group in ('inputs', 'outputs')}
    if interface != canonical_interface:
        certificate = read(cfg['port_bijection'])
        if (certificate.get('format') != 'chip-private-port-bijection-v1'
                or certificate['old_interface'] != canonical_interface
                or certificate['interface'] != interface
                or not certificate['oracle_reverse_rename_byte_equal']):
            raise ValueError('unverified canonical port renaming')
        mapping = certificate['mapping']
        for group in ('inputs', 'outputs'):
            if list(interface[group].items()) != [(mapping[n], w) for n, w in canonical_interface[group].items()]:
                raise ValueError('renaming changed the canonical vector order or widths')
    registry = read(cfg['functional_registry'])
    expected = {row['functional_case_id']: row for row in registry['cases']}
    result = {}
    for cid in registry['expected_case_ids']:
        aligned = read(full['case_alignments'][cid])
        execution = read(full['case_executions'][cid])
        if (aligned['actual_execution'] != full['case_executions'][cid]
                or aligned['case_result'] != full['case_results'][cid]
                or aligned['functional_case_id'] != cid
                or not aligned['original_function_executed_unmodified']
                or not aligned['cycle_exact'] or not aligned['same_tick_D_order_checked']
                or aligned['comparator_sha256'] != full['comparator']['sha256']):
            raise ValueError('actual original-comparator alignment differs: ' + cid)
        if (execution['compiled_model'] != full['compiled_model']
                or execution['compile_receipt'] != full['actual_compilation']
                or execution['exit_code'] != 0 or execution['timed_out']
                or execution['cleanup_errors'] or not execution['inputs_unchanged']
                or not execution['completed_original_events']
                or not execution['no_state_initialization']
                or execution['new_physical_tick_added']
                or execution['initial_first_pin_installations'] != 1
                or execution['first_input_policy'] != 'first_original_D_installed_at_model_time_zero_then_original_events_unchanged'):
            raise ValueError('actual qualified event execution differs: ' + cid)
        normalized = read(execution['normalized_source_events'])
        source = public_input(normalized, interface)
        # The sole new-boundary API takes a path and streams its exact D/R
        # contents. The temporary filename never contributes to the digest.
        with tempfile.TemporaryDirectory(prefix='cv-recorded-input-') as scratch:
            stimulus = Path(scratch)/'input.events'
            stimulus.write_bytes(source)
            digest = canonical.canonical_full_input(stimulus,
                configuration=descriptor, configuration_id='default',
                input_format='pinput')
        if digest != expected[cid]['canonical_stimulus_sha256']:
            raise ValueError('actual recorded canonical identity differs: ' + cid)
        result[cid] = dict(configuration_id='default', canonical_stimulus_sha256=digest)
    return result
