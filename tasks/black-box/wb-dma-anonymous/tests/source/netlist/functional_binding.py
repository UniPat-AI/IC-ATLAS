"""Bind an accepted submitted netlist to an actual functional compilation.

Private verifier code. This module does not synthesize, compile, simulate, or
infer a successful run from an artifact's existence. Its inputs are receipts
written by the trusted intake and compiler runners, including pre-run hashes.
"""
import argparse
import hashlib
import json
from pathlib import Path


class BindingError(ValueError):
    pass


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def require(value, reason):
    if not value:
        raise BindingError(reason)


def sha_value(value, label):
    require(isinstance(value, str) and len(value) == 64
            and all(ch in '0123456789abcdef' for ch in value),
            'invalid SHA256: ' + label)
    return value


def read_document(path):
    path = Path(path).resolve(strict=True)
    raw = path.read_bytes()
    value = json.loads(raw)
    require(type(value) is dict, 'receipt must be a JSON object')
    return path, value, hashlib.sha256(raw).hexdigest()


def pinned(ref, label):
    require(type(ref) is dict and isinstance(ref.get('path'), str),
            'missing artifact: ' + label)
    expected = sha_value(ref.get('sha256'), label)
    path = Path(ref['path'])
    require(path.is_absolute() and path.is_file(), 'missing absolute artifact: ' + label)
    require(sha(path) == expected, 'artifact changed: ' + label)
    return {'path': str(path.resolve()), 'sha256': expected}


def argument(argv, value, label):
    require(isinstance(value, str) and value and value in argv,
            'artifact is absent from the actual compiler argv: ' + label)


def argument_artifact(argv, cwd, value, ref, label):
    argument(argv, value, label)
    actual = Path(value)
    if not actual.is_absolute():
        actual = Path(cwd) / actual
    require(actual.resolve() == Path(ref['path']).resolve(),
            'actual compiler argument identifies a different artifact: ' + label)


def check_step(step, ordinal):
    require(type(step) is dict, 'invalid compiler step')
    argv = step.get('argv')
    require(type(argv) is list and argv
            and all(isinstance(x, str) and x and '\x00' not in x for x in argv),
            'invalid actual compiler argv')
    require(isinstance(step.get('cwd'), str) and Path(step['cwd']).is_absolute(),
            'actual compiler cwd is required')
    require(type(step.get('compiler_uid')) is int and step['compiler_uid'] >= 0,
            'actual compiler UID is required')
    require(type(step.get('exit_code')) is int and step['exit_code'] == 0,
            'actual compilation did not exit successfully')
    require(step.get('timed_out') is False, 'compilation timed out or timeout state is missing')
    require(step.get('cleanup_errors') == [], 'compilation cleanup failed or is unrecorded')
    require(step.get('inputs_unchanged') is True, 'compiler input integrity is unconfirmed')
    inputs = step.get('inputs')
    require(type(inputs) is list and inputs, 'actual compiler inputs are required')
    checked_inputs, identities = [], set()
    for index, item in enumerate(inputs):
        require(type(item) is dict, 'invalid compiler input record')
        label = f'step {ordinal} input {index}'
        argument(argv, item.get('argv_path'), label)
        before = sha_value(item.get('sha256_before'), label + ' before')
        after = sha_value(item.get('sha256_after'), label + ' after')
        require(before == after, 'compiler input changed during execution: ' + label)
        ref = pinned({'path': item.get('path'), 'sha256': before}, label)
        argument_artifact(argv, step['cwd'], item['argv_path'], ref, label)
        require(item['argv_path'] not in identities, 'duplicate compiler input argv path')
        identities.add(item['argv_path'])
        checked_inputs.append(dict(ref, argv_path=item['argv_path']))
    tools = step.get('tools')
    require(type(tools) is list and tools, 'actual compiler tool identities are required')
    checked_tools = [pinned(item, 'compiler tool') for item in tools]
    # A wrapper is allowed, but its actual argv[0] must also be identified.
    executable = Path(argv[0])
    if not executable.is_absolute():
        executable = Path(step['cwd']) / executable
    require(any(Path(tool['path']) == executable.resolve() for tool in checked_tools),
            'actual argv[0] is not bound to a tool artifact; use an absolute executable path')
    dependencies = step.get('runtime_dependencies')
    require(type(dependencies) is list, 'runtime dependency list must be explicit')
    checked_dependencies = [pinned(item, 'compiler runtime dependency') for item in dependencies]
    outputs = step.get('outputs', [])
    require(type(outputs) is list, 'invalid compiler output records')
    checked_outputs = []
    for item in outputs:
        require(type(item) is dict, 'invalid compiler output record')
        argument(argv, item.get('argv_path'), 'compiler output')
        ref = pinned(item, 'compiler output')
        argument_artifact(argv, step['cwd'], item['argv_path'], ref, 'compiler output')
        checked_outputs.append(dict(ref, argv_path=item['argv_path']))
    return {'ordinal': ordinal, 'argv': argv, 'cwd': step['cwd'],
            'compiler_uid': step['compiler_uid'], 'inputs': checked_inputs,
            'tools': checked_tools, 'runtime_dependencies': checked_dependencies,
            'outputs': checked_outputs}


def bind(intake_path, compilation_path, output_path):
    """Return unchanged v5 scorer fields after validating trusted receipts."""
    intake_path, intake, intake_sha = read_document(intake_path)
    compile_path, compilation, compile_sha = read_document(compilation_path)
    require(intake.get('format') == 'chip-fixedlib-netlist-intake-v1'
            and intake.get('status') == 'accepted', 'accepted direct-netlist intake is required')
    require(intake.get('mapping_executed') is False, 'submitted hardware was mapped again')
    require(intake.get('hierarchy_multiplicity_checked') is True,
            'hierarchical leaf multiplicity was not verified')
    artifacts = intake.get('artifacts')
    require(type(artifacts) is dict, 'intake artifacts are missing')
    names = {'hardware.json': 'hardware_graph_sha256',
             'functional.v': 'functional_netlist_sha256',
             'physical.v': 'physical_netlist_sha256',
             'initial-state.json': 'initial_state_sha256'}
    checked = {}
    for name, field in names.items():
        checked[name] = pinned(artifacts.get(name), 'intake ' + name)
        require(checked[name]['sha256'] == sha_value(intake.get(field), field),
                'intake artifact identity conflicts with summary: ' + name)
    library_sha = sha_value(intake.get('library_sha256'), 'fixed Liberty')
    cells_sha = sha_value(intake.get('functional_model_sha256'), 'fixed cell simulation model')
    submitted_sha = sha_value(intake.get('submitted_netlist_sha256'), 'submitted file bundle')
    require(compilation.get('format') == 'chip-direct-netlist-functional-compile-v1',
            'actual direct-netlist compiler receipt is required')
    steps = compilation.get('steps', [compilation])
    require(type(steps) is list and steps, 'actual compiler steps are missing')
    steps = [check_step(step, index) for index, step in enumerate(steps)]
    input_shas = {item['sha256'] for step in steps for item in step['inputs']}
    require(checked['functional.v']['sha256'] in input_shas,
            'actual compilation did not consume the accepted functional netlist')
    require(cells_sha in input_shas,
            'actual compilation did not consume the accepted fixed cell model')
    model = pinned(compilation.get('model'), 'compiled simulation model')
    model_argv_path = compilation['model'].get('argv_path')
    producer = [step for step in steps if model_argv_path in step['argv']]
    require(producer, 'compiled model output is absent from actual compiler argv')
    for step in producer:
        argument_artifact(step['argv'], step['cwd'], model_argv_path, model,
                          'compiled simulation model')
    require(any(any(step['argv'][i] == '-o' and i + 1 < len(step['argv'])
                    and step['argv'][i + 1] == model_argv_path
                    for i in range(len(step['argv']))) for step in producer),
            'compiled model is not the actual -o output')
    if len(steps) > 1:
        require(any(item['sha256'] == model['sha256'] and item['argv_path'] == model_argv_path
                    for step in producer for item in step['outputs']),
                'multi-step compilation must bind its final model output')
        # Every noninitial step must consume a previously produced artifact.
        # A disconnected successful compilation cannot stand in for netlist
        # compilation followed by C++ compilation/linking.
        reached = set()
        for step in steps:
            incoming = {item['sha256'] for item in step['inputs']}
            if checked['functional.v']['sha256'] in incoming:
                require(cells_sha in incoming, 'netlist compiler step must consume fixed cell models')
            else:
                require(bool(incoming & reached), 'disconnected compiler step in model provenance')
            reached.update(item['sha256'] for item in step['outputs'])
        require(model['sha256'] in reached, 'compiled model does not follow the netlist compiler chain')
    document = {
        'format': 'chip-submitted-netlist-functional-binding-v1',
        'submitted_netlist_sha256': submitted_sha,
        'intake_receipt': {'path': str(intake_path), 'sha256': intake_sha},
        'compiler_receipt': {'path': str(compile_path), 'sha256': compile_sha},
        'hardware_graph': dict(checked['hardware.json'], format='json'),
        'functional_simulation': checked['functional.v'],
        'physical_netlist': checked['physical.v'],
        'initial_state': checked['initial-state.json'],
        'library_sha256': library_sha,
        'fixed_cell_model_sha256': cells_sha,
        'compiled_model': dict(model, argv_path=model_argv_path),
        'compilation_steps': steps,
        'mapping_executed': False,
        'scope': 'Trusted structural intake and actual model compilation; functional case verdicts are separate.'
    }
    require(sha(intake_path) == intake_sha and sha(compile_path) == compile_sha,
            'trusted receipt changed while binding')
    output = Path(output_path)
    require(output.is_absolute(), 'binding output must be an absolute private path')
    output.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(document, indent=2, sort_keys=True, allow_nan=False) + '\n').encode()
    # Do not silently overwrite a binding from a previous candidate or trial.
    with output.open('xb') as stream:
        stream.write(raw)
    binding_sha = hashlib.sha256(raw).hexdigest()
    functional = {
        'format': 'chip-ppa-functional-binding-v2',
        'design_sha256': checked['hardware.json']['sha256'],
        'hardware_graph_sha256': checked['hardware.json']['sha256'],
        'hardware_graph_format': 'json',
        'functional_sim_sha256': checked['functional.v']['sha256'],
        'hardware_sim_binding_sha256': binding_sha,
        'functional_compile_receipt_sha256': compile_sha,
        # This is the compiled simulator, not cells.v (the latter is separate).
        'functional_model_sha256': model['sha256']
    }
    return {'binding_path': str(output.resolve()), 'binding_sha256': binding_sha,
            'functional_binding': functional,
            'ppa_fields': {'ppa_' + key: value for key, value in functional.items() if key != 'format'}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--intake', required=True)
    parser.add_argument('--compile-receipt', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    print(json.dumps(bind(args.intake, args.compile_receipt, args.output), sort_keys=True))


if __name__ == '__main__':
    main()
