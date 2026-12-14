"""Private full-input identity for the fixed, sealed pin experiment."""
import gzip
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _enc(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def _sha(blob):
    return hashlib.sha256(blob).hexdigest()


def policy_document():
    return json.loads((HERE/'canonical-policy.json').read_text())


def policy_sha256():
    return _sha(_enc(policy_document()))


def load_configuration(task_root=None, configuration_id='default', *, task_kind=None):
    configuration = json.loads((HERE/'canonical-configuration.json').read_text())
    return _configuration(configuration, None, configuration_id)


def _configuration(configuration, task_root, configuration_id):
    if configuration is None:
        return load_configuration(task_root, configuration_id)
    cfg = configuration
    if (cfg.get('format') != 'chip-canonical-input-configuration-v1'
            or cfg.get('kind') != 'wb_pin_cycles_v1'
            or cfg.get('configuration_id') != configuration_id
            or cfg.get('canonical_stimulus_policy_sha256') != policy_sha256()):
        raise ValueError('canonical descriptor identity differs')
    context = cfg['context']
    if cfg.get('canonical_context_json') is not None:
        context = json.loads(cfg['canonical_context_json'])
        if context != cfg['context']:
            raise ValueError('canonical descriptor content differs')
    if cfg.get('context_sha256') != _sha(_enc(context)):
        raise ValueError('canonical descriptor checksum differs')
    return dict(cfg, context=context)


def _rows(source, cfg, input_format):
    interface = cfg['context']['interface']
    inputs = [name for name in interface['inputs'] if name != 'clk']
    path = Path(source)
    if input_format == 'pinput':
        with path.open('rb') as stream:
            compressed = stream.read(2) == b'\x1f\x8b'
        opener = gzip.open if compressed else open
        with opener(path, 'rb') as stream:
            input_format = ('functional_trace' if stream.read(24).startswith(b'CHIP-PIN-FOUR-STATE-V1')
                            else 'decimal_rows')
    if input_format == 'functional_trace':
        from integrity_trace_io import trace_rows
        with gzip.open(path, 'rb') as stream:
            count = sum(1 for _ in stream) - 1
        metadata = dict(file=path.name, format='pin-four-state-v1', cycles=count,
                        sha256=_sha(path.read_bytes()))
        yield from trace_rows(path.parent, metadata, interface, input_pins=inputs)
    elif input_format == 'decimal_rows':
        with path.open() as stream:
            for line in stream:
                fields = line.split()
                if len(fields) != len(inputs):
                    raise ValueError('decimal input row arity differs')
                yield tuple(int(field, 10) for field in fields), None
    else:
        raise ValueError('unsupported complete input format')


def canonical_full_input(source, *, task_root=None, configuration=None,
                         configuration_id='default', input_format='functional_trace', case_id=None):
    cfg = _configuration(configuration, task_root, configuration_id)
    context = cfg['context']
    interface = context['interface']
    pins = [name for name in interface['inputs'] if name != 'clk']
    digest = hashlib.sha256(_enc(context))
    count = 0
    for index, (values, _) in enumerate(_rows(source, cfg, input_format)):
        if not all(0 <= value < 1 << interface['inputs'][name] for name, value in zip(pins, values)):
            raise ValueError('input value outside pin width')
        digest.update(_enc([index, index*10000, index*10000+4000,
                            index*10000+5000, index*10000+10000, values]))
        count += 1
    if not count:
        raise ValueError('empty complete input')
    return digest.hexdigest()
