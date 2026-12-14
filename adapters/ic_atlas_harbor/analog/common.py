"""Host-only helpers for the IC-Atlas offline launchers."""

import importlib.metadata
import os
from pathlib import Path
import shutil
import sys

BUNDLE = Path(__file__).resolve().parent
ADAPTERS = BUNDLE.parents[1]
HARBOR_VERSION = '0.21.0'


def verify_harbor():
    actual = importlib.metadata.version('harbor')
    if actual != HARBOR_VERSION:
        raise RuntimeError('use an existing Harbor ' + HARBOR_VERSION + ' Python environment')
    return actual


def harbor_command():
    verify_harbor()
    return [sys.executable, '-m', 'harbor.cli.main']


def runtime_path(agent, provided=None):
    if provided:
        path = Path(provided).resolve(strict=True)
    elif agent == 'claude-code':
        binary = shutil.which('claude')
        if not binary:
            raise ValueError('provide --runtime with a local standalone Claude executable')
        path = Path(binary).resolve(strict=True)
    else:
        entry = shutil.which('codex')
        package = Path(entry).resolve().parents[1] if entry else Path('/nonexistent')
        candidates = list(package.glob('node_modules/@openai/codex-linux-*/vendor/*'))
        if len(candidates) != 1:
            raise ValueError('provide --runtime with the Codex vendor directory containing bin/codex')
        path = candidates[0]
    binary = path / 'bin/codex' if agent == 'codex' else path
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError('native executable is not available locally')
    with binary.open('rb') as stream:
        if stream.read(4) != b'\x7fELF':
            raise ValueError('offline runtime must be a native Linux executable')
    return path


def host_environment():
    env = dict(os.environ, PYTHONPATH=str(ADAPTERS), PYTHONDONTWRITEBYTECODE='1')
    env['LITELLM_LOCAL_MODEL_COST_MAP'] = 'True'
    return env
