"""Standalone fixed-cell batch and pin/time launchers."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

from gate_probe_adapter import PinProcess, TypedReplay, checked
from gate_shell import render
from native_pin_protocol import dispatch_native
from instance_quota import cleanup_construction

HERE = Path(__file__).resolve().parent


def load_profile():
    profile = json.loads((HERE / 'session/profile.json').read_text())
    if profile['format'] != 'chip-private-four-state-pin-model-v1':
        raise RuntimeError('private pin profile differs')
    interface = {group: {pin: profile['interface'][group][pin] for pin in profile[order]}
                 for group, order in [('inputs', 'input_order'), ('outputs', 'output_order')]}
    public = json.loads((HERE / 'interface.json').read_text())
    if public != interface or any(list(public[group]) != list(interface[group]) for group in ('inputs', 'outputs')):
        raise RuntimeError('public interface differs from compiled model')
    for key in ('model', 'testbench', 'functional_netlist', 'cell_model', 'vvp', 'compiler', 'plugin', 'batch_model',
                'output_qualification', 'qualification_spec'):
        checked(profile[key])
    if Path(profile['testbench']['path']).read_text() != render(interface):
        raise RuntimeError('private pin shell differs')
    native = Path('/opt/ppa-cad')
    manifest = json.loads((native / 'manifest.json').read_text())
    for artifact in manifest['files']:
        path = native / artifact['path']
        if artifact['sha256'] is not None:
            checked({'path': str(path), 'sha256': artifact['sha256']})
        elif artifact['type'] == '2':
            if not path.is_symlink() or os.readlink(path) != artifact['link']:
                raise RuntimeError('private native tool link changed')
    return profile, interface


PROFILE, INTERFACE = load_profile()


class EventSimulation(PinProcess):
    def __init__(self, sources=None, initial_pins=None, *, cancel_event=None, cancel_check=None):
        self.directory = tempfile.TemporaryDirectory(prefix='pin-model-', dir=os.environ.get('TMPDIR', '/scratch'))
        self.error_stream = (Path(self.directory.name) / 'native.stderr').open('wb')

        def launch(initial_bits):
            # Every caller input is installed before model initial processes.
            # The shell sends no synthetic first drive or clock edge.
            word = ''.join(initial_bits[pin] for pin in INTERFACE['inputs'])
            plugin = Path(PROFILE['plugin']['path'])
            argv = [PROFILE['vvp']['path'], '-n', '-M', str(plugin.parent), '-m', plugin.stem,
                    PROFILE['model']['path'], '+PUBLIC_INITIAL_WORD=' + word]
            return subprocess.Popen(argv, cwd=self.directory.name, stdin=subprocess.PIPE,
                                    stdout=subprocess.PIPE, stderr=self.error_stream, start_new_session=True)
        try:
            super().__init__(initial_pins, INTERFACE, launch, startup_timeout=30,
                             cancel_event=cancel_event, cancel_check=cancel_check)
        except BaseException:
            cleanup_construction(self)
            raise

    def close(self):
        super().close()
        if getattr(self, 'error_stream', None):
            self.error_stream.close()
        if getattr(self, 'directory', None):
            self.directory.cleanup()


class Replay(TypedReplay):
    def __init__(self, *, scratch, diagnostics, max_runs):
        super().__init__(PROFILE['batch_model'], PROFILE['vvp'], PROFILE['plugin'],
                         scratch=scratch, diagnostics=diagnostics, max_runs=max_runs)
