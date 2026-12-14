"""Validate or launch an offline native agent on a November analog task."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

sys.dont_write_bytecode = True

from .common import BUNDLE, harbor_command, host_environment, runtime_path


def validate_task(task):
    task = Path(task).resolve(strict=True)
    data = (task / 'task.toml').read_bytes()
    for relative in ('tests/task.toml', 'environment/task.toml'):
        if (task / relative).read_bytes() != data:
            raise ValueError('task manifest copies disagree')
    config = tomllib.loads(data.decode())
    otq = json.loads((task / 'tests/otq_config.json').read_text())
    original_timeout = json.loads((BUNDLE / 'policies/analog.json').read_text())['upstream_agent_timeout_sec']
    if (type(original_timeout) not in (int, float) or not math.isfinite(original_timeout) or original_timeout <= 0):
        raise ValueError('invalid upstream agent timeout')
    if (config['agent'] != dict(timeout_sec=original_timeout, user='ic_atlas')
            or config['environment']['allow_internet'] is not False
            or config['ic_atlas']['design_domain'] != 'analog'
            or otq['trajectory_axis'] != 'agent_cpu_end_v1' or otq['work_budget_enabled'] is not False
            or otq['work_slot_cpu_s'] != 0 or otq['budget_n'] != 50):
        raise ValueError('unsupported analog CPU-end policy')
    if json.loads((task / 'environment/agent_limits.json').read_text()) != otq:
        raise ValueError('checkpoint policy copies disagree')
    if (task / 'environment/session_clock.py').read_bytes() != (BUNDLE / 'agents/session_clock.py').read_bytes():
        raise ValueError('task clock recorder differs from runner')
    if (task / 'environment/docker-compose.yaml').exists():
        raise ValueError('additional compose overrides are not supported')
    for name, digest in json.loads((task / 'tests/native_manifest.json').read_text()).items():
        if hashlib.sha256((task / 'tests' / name).read_bytes()).hexdigest() != digest:
            raise ValueError('native verifier or oracle changed: ' + name)
    return task, config


def build_command(args):
    task, config = validate_task(args.task)
    check = getattr(args, 'check', None)
    runtime = None if check else runtime_path(args.agent, args.runtime)
    if not check and not re.fullmatch(r'[A-Za-z0-9_.:/-]+', args.model):
        raise ValueError('invalid model identity')
    name = args.job_name or task.name + '-analog-offline-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%f')
    if not re.fullmatch(r'[A-Za-z0-9_.-]+', name):
        raise ValueError('invalid job name')
    resources = config['ic_atlas']['verifier_resources']
    agent = ('OfflineNop' if check == 'nop' else 'OfflineOracle') if check else (
        'OfflineCodex' if args.agent == 'codex' else 'OfflineClaudeCode')
    jobs = Path(args.jobs_dir).resolve()
    if jobs == task or task in jobs.parents:
        raise ValueError('trial output must be outside the task directory')
    command = [*harbor_command(), 'trials', 'start', '--path', str(task),
        '--agent', 'ic_atlas_harbor.analog.agents.offline:' + agent,
        '--env', 'ic_atlas_harbor.analog.agents.analog_environment:AnalogOfflineEnvironment',
        '--agent-timeout-multiplier', '1', '--timeout-multiplier', '1', '--no-delete',
        '--trial-name', name, '--trials-dir', str(jobs)]
    if not check:
        command += ['--model', args.model, '--environment-kwarg', 'runtime=' + str(runtime),
                    '--environment-kwarg', 'runtime_kind=' + args.agent]
    return command, dict(task=str(task), agent_timeout_sec=config['agent']['timeout_sec'], network_mode='none',
        trajectory_axis='agent_cpu_end_v1', cpu_cutoff=False, rewards=['otq_score', 'final_score'],
        agent_cpus=config['environment']['cpus'], verifier_resources=resources)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('task')
    parser.add_argument('--agent', choices=('codex', 'claude-code'))
    parser.add_argument('--model')
    parser.add_argument('--runtime')
    parser.add_argument('--check', choices=('nop', 'oracle'), help='sealed reference agent; no model or runtime')
    parser.add_argument('--jobs-dir', help='host output directory outside the task delivery')
    parser.add_argument('--job-name')
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--validate-only', action='store_true', help='validate task files without a runtime or model')
    args = parser.parse_args()
    if args.validate_only:
        if args.run:
            parser.error('--validate-only cannot be combined with --run')
        task, config = validate_task(args.task)
        print(json.dumps({'task': str(task), 'valid': True, 'launched': False,
                          'agent_timeout_sec': config['agent']['timeout_sec']}, indent=2))
        return
    if args.check and (args.agent or args.model or args.runtime):
        parser.error('--check cannot be combined with model agent arguments')
    if not args.jobs_dir or (not args.check and (not args.agent or not args.model)):
        parser.error('provide --jobs-dir and either --check or both --agent and --model')
    command, policy = build_command(args)
    print(json.dumps(dict(command=command, policy=policy, launched=False), indent=2))
    if not args.run:
        return
    for key in (() if args.check else ('IC_ATLAS_MODEL_BASE_URL', 'IC_ATLAS_MODEL_API_KEY')):
        if not os.environ.get(key):
            raise ValueError('required host-only model variable missing: ' + key)
    jobs = Path(args.jobs_dir).resolve()
    name = command[command.index('--trial-name') + 1]
    if (jobs / name).exists():
        raise ValueError('job already exists; do not overwrite or repeat it')
    source = Path(policy['task'])
    if any(path.is_symlink() for path in source.rglob('*')):
        raise ValueError('task snapshot must not contain symlinks')
    snapshot = jobs.parent / 'task_snapshots' / name / source.name
    shutil.copytree(source, snapshot, ignore=shutil.ignore_patterns('__pycache__', '.pytest_cache'))
    inventory = {str(path.relative_to(snapshot)): hashlib.sha256(path.read_bytes()).hexdigest()
                 for path in snapshot.rglob('*') if path.is_file()}
    (snapshot.parent / 'snapshot.json').write_text(json.dumps(
        dict(source=str(source), policy=policy, files=inventory), indent=2) + '\n')
    validate_task(snapshot)
    command[command.index('--path') + 1] = str(snapshot)
    raise SystemExit(subprocess.call(command, env=host_environment()))


if __name__ == '__main__':
    main()
