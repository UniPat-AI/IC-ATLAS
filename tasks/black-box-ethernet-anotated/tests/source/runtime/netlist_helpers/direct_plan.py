"""Seal a direct-netlist measurement context without changing fixed workloads."""
import hashlib
import importlib.util
import json
from pathlib import Path

SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
METHOD = 'native-direct-submitted-netlist-own-vcd-consumed-activity-v1'


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            h.update(block)
    return h.hexdigest()


def scorer(path):
    if sha(path) != SCORER_SHA:
        raise ValueError('only the unchanged product-v5 scorer is supported')
    spec = importlib.util.spec_from_file_location('_direct_plan_v5', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def seal_direct_plan(source_plan, power_config, output, *, scorer_path):
    """Create a new plan revision; preserve the original plan file and cases."""
    source_plan, power_config, output = map(Path, (source_plan, power_config, output))
    score = scorer(scorer_path)
    raw_plan, raw_config = source_plan.read_bytes(), power_config.read_bytes()
    original, config = json.loads(raw_plan), json.loads(raw_config)
    score.validate_power_plan(original)
    if config.get('format') != 'chip-ppa-config-v2':
        raise ValueError('fixed native measurement configuration required')
    if config['liberty']['sha256'] != original['library_sha256']:
        raise ValueError('technology differs from the fixed workload')
    constraints_sha = score.canonical_sha256(config['constraints'])
    if constraints_sha != original['constraints_sha256']:
        raise ValueError('clock/measurement constraints differ from the fixed workload')
    if config['functional_model']['sha256'] != config['simulation_model']['sha256']:
        raise ValueError('functional and power cell models differ')
    if not config.get('direct_netlist_runtime'):
        raise ValueError('direct-netlist runtime identities are missing')
    if any(Path(ref['path']).resolve() == output.resolve()
           for ref in config.get('pinned_files', [])):
        raise ValueError('derived plan cannot be a dependency of its own context; pin it separately')
    context = {
        'format': 'chip-direct-netlist-power-context-v1', 'method': METHOD,
        'power_config_sha256': hashlib.sha256(raw_config).hexdigest(),
        'library_sha256': original['library_sha256'],
        'constraints_sha256': constraints_sha,
        'fixed_cell_model_sha256': config['simulation_model']['sha256'],
        'sta_payload_sha256': config['sta_payload']['sha256'],
        'direct_runtime_sha256': {key: ref['sha256']
                                  for key, ref in config['direct_netlist_runtime'].items()},
        'scorer_sha256': SCORER_SHA,
    }
    plan = json.loads(raw_plan)
    plan['power_context_id'] = score.canonical_sha256(context)
    plan['direct_measurement_context'] = context
    plan['source_plan'] = {'path': str(source_plan.resolve()),
                           'sha256': hashlib.sha256(raw_plan).hexdigest()}
    for key, value in original.items():
        if key != 'power_context_id' and plan[key] != value:
            raise ValueError('fixed plan fields changed during context migration')
    score.validate_power_plan(plan)
    if source_plan.read_bytes() != raw_plan or power_config.read_bytes() != raw_config:
        raise ValueError('source plan/configuration changed during context sealing')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('x') as stream:
        stream.write(json.dumps(plan, indent=2, sort_keys=True, allow_nan=False) + '\n')
    return {'path': str(output.resolve()), 'sha256': sha(output),
            'power_context_id': plan['power_context_id'],
            'source_plan': plan['source_plan'],
            'scope': 'New measurement context only; identical fixed cases/inputs/windows, no EDA execution.'}
