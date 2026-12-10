#!/usr/bin/env python3
"""Compile the verified oracle netlist with its source-qualified boundary row driver."""
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
PREFIX = HERE.parent


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check(condition, message):
    if not condition:
        raise SystemExit('batch replay build refused: ' + message)


def main():
    config = json.loads((HERE / 'replay.json').read_text())
    native_path = PREFIX / 'ref_runtime/native_backend-runtime.json'
    check(sha(native_path) == config['native_backend_config_sha256'], 'backend configuration changed')
    native = json.loads(native_path.read_text())
    oracle = PREFIX / 'oracle'
    for name, expected in native['original_files'].items():
        path = oracle / name
        check(not path.is_symlink() and path.resolve().is_relative_to(oracle.resolve()) and sha(path) == expected,
              'verified oracle input changed: ' + name)
    driver = HERE / 'driver.v'
    check(sha(driver) == config['driver_sha256'], 'boundary driver changed')
    for name, expected in config['toolchain'].items():
        check(sha(PREFIX / 'cad' / name) == expected, 'toolchain changed: ' + name)
    out = HERE / 'model'
    model = out / 'replay.vvp'
    if out.exists():
        receipt = json.loads((out / 'receipt.json').read_text())
        check(receipt['format'] == 'chip-verified-netlist-batch-replay-build-v2', 'cache receipt format changed')
        for key, value in [('driver_sha256', config['driver_sha256']),
                           ('native_backend_config_sha256', config['native_backend_config_sha256']),
                           ('sources', native['original_files']), ('ordered_sources', native['ordered_sources']),
                           ('toolchain', config['toolchain'])]:
            check(receipt[key] == value, 'cache input binding changed: ' + key)
        artifact = receipt['artifact']
        check(artifact['path'] == 'replay.vvp' and not model.is_symlink()
              and model.stat().st_size == artifact['size'] and sha(model) == artifact['sha256'],
              'cached compiled model changed')
        print(json.dumps({'reused': str(model), 'sha256': artifact['sha256'], 'size': artifact['size']}))
        return 0
    check('--verify-only' not in __import__('sys').argv, 'required compiled cache is missing')
    out.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='netlist-replay-build-') as directory:
        argv = [str(PREFIX / 'cad/bin/iverilog'), '-g2012', '-gno-strict-declaration', '-gno-specify', '-DTETRAMAX', '-s', 'tb',
                '-o', str(model), *[str(oracle / name) for name in native['ordered_sources']], str(driver)]
        proc = subprocess.Popen(argv, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                start_new_session=True)
        try:
            stdout, stderr = proc.communicate(timeout=180)
        finally:
            try:
                __import__('os').killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            proc.stdout.close()
            proc.stderr.close()
    check(proc.returncode == 0, 'compiler failed: ' + stderr.decode(errors='replace')[-2000:])
    receipt = {'format': 'chip-verified-netlist-batch-replay-build-v2',
               'compiler_call': {'argv': argv, 'exit': proc.returncode},
               'driver_sha256': config['driver_sha256'],
               'native_backend_config_sha256': config['native_backend_config_sha256'],
               'sources': native['original_files'], 'ordered_sources': native['ordered_sources'],
               'toolchain': config['toolchain'],
               'artifact': {'path': 'replay.vvp', 'sha256': sha(model), 'size': model.stat().st_size}}
    (out / 'receipt.json').write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'built': str(model), 'sha256': sha(model), 'size': model.stat().st_size}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
