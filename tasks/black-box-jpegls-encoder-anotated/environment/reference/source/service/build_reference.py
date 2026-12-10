"""Compile the private pin/time shell once, with the retained verified gate."""
import hashlib
import json
from pathlib import Path
import subprocess

from gate_shell import render

HERE = Path(__file__).resolve().parent


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    return {'path': str(path), 'sha256': sha(path)}


def main():
    identity = json.loads((HERE / 'model/identity.json').read_text())
    for name, digest in identity['files'].items():
        if sha(HERE / 'model' / name) != digest:
            raise RuntimeError('verified private model input changed')
    interface = json.loads((HERE / 'interface.json').read_text())
    # Dict order is part of the mechanical protocol, retained independently of
    # sorted JSON keys in the eventual machine profile.
    directory = HERE / 'session'
    if directory.exists():
        profile = json.loads((directory / 'profile.json').read_text())
        receipt = json.loads((directory / 'compile-receipt.json').read_text())
        if profile['interface'] != interface or profile['input_order'] != list(interface['inputs']) or profile['output_order'] != list(interface['outputs']):
            raise RuntimeError('retained pin cache interface differs')
        if (directory / 'pins.sv').read_text() != render(interface):
            raise RuntimeError('retained pin cache protocol differs')
        for name in ('model', 'testbench', 'functional_netlist', 'cell_model', 'vvp', 'compiler',
                     'plugin', 'batch_model', 'output_qualification', 'qualification_spec'):
            item = profile[name]
            if sha(item['path']) != item['sha256']:
                raise RuntimeError('retained pin cache dependency differs')
        if receipt['exit_code'] != 0 or not receipt['inputs_unchanged']:
            raise RuntimeError('retained pin cache has no successful compiler receipt')
        if any(sha(path) != digest for path, digest in receipt['input_sha256'].items()):
            raise RuntimeError('retained pin cache compiler input differs')
        print('verified retained compiled pin cache; no model compilation executed')
        return
    directory.mkdir(exist_ok=False)
    harness = directory / 'pins.sv'
    harness.write_text(render(interface))
    model = directory / 'pins.vvp'
    argv = ['/opt/ppa-cad/bin/iverilog', '-g2012', '-gno-specify', '-DTETRAMAX', '-s', 'public_pin_model', '-o', str(model),
            str(HERE / 'model/functional.v'), str(HERE / 'model/cells.v'), str(harness)]
    inputs = {str(path): sha(path) for path in [HERE / 'model/functional.v', HERE / 'model/cells.v', harness]}
    completed = subprocess.run(argv, cwd=directory, stdin=subprocess.DEVNULL,
                               capture_output=True, timeout=120)
    (directory / 'compile.stdout').write_bytes(completed.stdout)
    (directory / 'compile.stderr').write_bytes(completed.stderr)
    if completed.returncode:
        raise RuntimeError('private pin/time shell compile failed: ' + completed.stderr.decode(errors='replace')[-2000:])
    profile = {
        'format': 'chip-private-four-state-pin-model-v1', 'interface': interface,
        'input_order': list(interface['inputs']), 'output_order': list(interface['outputs']),
        'initialization': 'complete-public-input-static-declarations-before-initial-processes',
        'model': ref(model), 'testbench': ref(harness),
        'functional_netlist': ref(HERE / 'model/functional.v'), 'cell_model': ref(HERE / 'model/cells.v'),
        'vvp': ref(Path('/opt/ppa-cad/bin/vvp')), 'compiler': ref(Path(argv[0])),
        'plugin': ref(HERE / 'model/named_settle.vpi'),
        'batch_model': ref(HERE / 'model/replay.vvp'),
        'output_qualification': ref(HERE / 'output_qualification.py'),
        'qualification_spec': ref(HERE / 'qualification.json'),
        'max_time_fs': (1 << 64) - 1,
        'official_cell_profile': {'model_sha256': '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363',
                                  'functional_profile_sha256': 'ff02018dd52e45d9ef91b1af0e2d64fb099605a37824e2619329b88cecec8aa0',
                                  'flags': ['-g2012', '-gno-specify', '-DTETRAMAX'], 'NTC': False, 'RECREM': False, 'SDF': False},
    }
    receipt = {
        'format': 'chip-private-pin-shell-compile-v1', 'argv': argv, 'cwd': str(directory),
        'exit_code': completed.returncode, 'input_sha256': inputs,
        'inputs_unchanged': all(sha(path) == digest for path, digest in inputs.items()),
        'compiler': profile['compiler'], 'model': profile['model'],
        'stdout': ref(directory / 'compile.stdout'), 'stderr': ref(directory / 'compile.stderr'),
        'mapping_executed': False, 'hidden_data_used': False,
    }
    if not receipt['inputs_unchanged']:
        raise RuntimeError('private compile input changed')
    for name, value in [('profile.json', profile), ('compile-receipt.json', receipt)]:
        (directory / name).write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


if __name__ == '__main__':
    main()
