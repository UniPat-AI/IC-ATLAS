                                                                            

import argparse
import asyncio
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shlex
import shutil
import stat
import sys
import tempfile
import tomllib

sys.dont_write_bytecode = True

from harbor.agents.base import BaseAgent
from harbor.agents.nop import NopAgent
from harbor.agents.oracle import OracleAgent
from harbor.environments.capabilities import EnvironmentCapabilities
from harbor.environments.docker.docker import DockerEnvironment
from harbor.models.task.config import NetworkMode, NetworkPolicy
from harbor.models.task.task import Task
from harbor.models.trial.config import TrialConfig
from harbor.trial.hooks import TrialEvent
from harbor.trial.trial import Trial
from harbor.utils.scripts import build_execution_command

HERE = Path(__file__).resolve().parent
GUARD = '/etc/ic_atlas/runner_guard.py'
MANIFEST = '/etc/ic_atlas/runner_manifest.json'
RUNTIME_CONFIG = '/etc/ic_atlas/runtime_config.json'
CAPABILITIES = ['CHOWN', 'DAC_OVERRIDE', 'FOWNER', 'KILL', 'SETGID', 'SETUID']


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()


def verify_harbor():
    if importlib.metadata.version('harbor') != '0.21.0':
        raise RuntimeError('use the existing Harbor 0.21.0 Python environment')
    if not all(callable(getattr(Trial, name, None)) for name in ('create', 'add_hook', 'run')):
        raise RuntimeError('Harbor does not provide the required trial lifecycle interface')


def test_manifest(root):
    root = Path(root).resolve(strict=True)
    records = {}
    for directory, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            path = Path(directory) / name
            info = path.lstat()
            if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
                raise ValueError('official tests contain a symlink or special file: ' + str(path))
        for name in files:
            path = Path(directory) / name
            records[str(path.relative_to(root))] = sha(path)
    if not records:
        raise ValueError('official tests are empty')
    return records


def context_identity(root):
    records = {}
    for path in sorted(Path(root).rglob('*')):
        info = path.lstat()
        if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
            raise ValueError('build context contains a symlink or special file: ' + str(path))
        record = {'mode': stat.S_IMODE(info.st_mode), 'type': 'directory' if path.is_dir() else 'file'}
        if path.is_file():
            record.update(size=info.st_size, sha256=sha(path))
        records[str(path.relative_to(root))] = record
    encoded = json.dumps(records, sort_keys=True, separators=(',', ':')).encode()
    return hashlib.sha256(encoded).hexdigest()


def runtime_config(raw):
    slug = raw['task']['name'].rsplit('/', 1)[-1]
    public = {'budget_n': 12 if slug in {'cam', 'gcd', 'sha256', 'uart'} else 50,
              'work_budget_enabled': False,
              'work_slot_cpu_s': 0, 'trajectory_axis': 'agent_cpu_end_v1'}
    public['storage_mb'] = raw['environment']['storage_mb']
    if (type(public['storage_mb']) is not int or public['storage_mb'] <= 0
            or type(public['budget_n']) is not int or public['budget_n'] <= 0
            or public['work_budget_enabled'] is not False
            or type(public['work_slot_cpu_s']) is not int or public['work_slot_cpu_s'] != 0
            or public['trajectory_axis'] != 'agent_cpu_end_v1'):
        raise ValueError('task requires positive checkpoint count and CPU-end timing without a CPU budget')
    return public


def validate_task(raw):
    verifier = raw.get('verifier', {})
    if (raw.get('agent', {}).get('user') != 'ic_atlas'
            or verifier.get('user') != 'root'
            or raw.get('steps')
            or verifier.get('environment') is not None
            or verifier.get('environment_mode') not in (None, 'shared')):
        raise ValueError('adapter requires a single-step IC-Atlas task and shared root verifier')


def require_offline(policy):
    if policy.network_mode != NetworkMode.NO_NETWORK or policy.allowed_hosts:
        raise ValueError('IC-Atlas requires no-network for every container phase')


class GuardedDockerEnvironment(DockerEnvironment):
    def __init__(self, *, official_tests=None, task_config_path=None, task_config_sha256=None,
                 reference_check=None, mounts=None, network_policy=None,
                 phase_network_policies=(), **kwargs):
        verify_harbor()
        task = Path(kwargs['environment_dir']).resolve().parent
        paths = kwargs['trial_paths']
        framework_mounts = [
            {'type': 'bind', 'source': str(paths.verifier_dir.resolve()), 'target': '/logs/verifier'},
            {'type': 'bind', 'source': str(paths.agent_dir.resolve()), 'target': '/logs/agent'},
            {'type': 'bind', 'source': str(paths.host_artifact_path('main', '/logs/artifacts').resolve()),
             'target': '/logs/artifacts'},
        ]
        if mounts and list(mounts) != framework_mounts:
            raise ValueError('extra host mounts are not allowed')
        if kwargs.get('mounts_json') or kwargs.get('extra_docker_compose'):
            raise ValueError('extra mounts and compose overrides are not allowed')
        for key in ('override_cpus', 'override_memory_mb', 'override_storage_mb', 'override_gpus', 'override_tpu'):
            if kwargs.get(key) is not None:
                raise ValueError('task resource overrides are not supported: ' + key)
        for key in ('cpu_enforcement_policy', 'memory_enforcement_policy'):
            if kwargs.get(key, 'auto') not in ('auto', 'limit'):
                raise ValueError('task resources require enforced limits: ' + key)
        if paths.trial_dir.resolve().is_relative_to(task.parent):
            raise ValueError('run trials outside the delivery directory')
        network_policy = network_policy or NetworkPolicy(network_mode=NetworkMode.NO_NETWORK)
        for policy in (network_policy, *phase_network_policies):
            require_offline(policy)
        config = kwargs['task_env_config']
        if config.env or config.mcp_servers or kwargs.get('persistent_env'):
            raise ValueError('the task requires an offline task without task environment injection')
        self.task_config_path = Path(task_config_path or task / 'task.toml').resolve(strict=True)
        self.task_config_bytes = self.task_config_path.read_bytes()
        task_config_sha256 = task_config_sha256 or hashlib.sha256(self.task_config_bytes).hexdigest()
        if hashlib.sha256(self.task_config_bytes).hexdigest() != task_config_sha256:
            raise ValueError('root task configuration changed during trial creation')
        raw = tomllib.loads(self.task_config_bytes.decode())
        validate_task(raw)
        self.public_config = runtime_config(raw)
        self.source_tests = test_manifest(official_tests or task / 'tests')
        self.expected_tests = dict(self.source_tests)
        for name in ('task.toml', 'measure/task.toml'):
            if name in self.source_tests:
                raise ValueError('maintain configuration only in the root task.toml')
            self.expected_tests[name] = task_config_sha256
        self._reference_check = reference_check
        self.agent_phase_closed = False
        self._clock_started = False
        self._sealed = False
        self._stopping = False
        self._security_path = None
        super().__init__(mounts=[], network_policy=network_policy,
                         phase_network_policies=phase_network_policies, **kwargs)
        if self._environment_docker_compose_path.exists():
            raise ValueError('task compose overrides are not allowed by this launcher')
        if self._is_windows_container:
            raise ValueError('this task requires Linux containers')
        self._verifier_command = build_execution_command(
            '/tests/test.sh', stdout_path='/logs/verifier/test-stdout.txt',
            task_os=self.task_env_config.os)
        self._oracle_command = build_execution_command(
            '/solution/solve.sh', stdout_path='/logs/agent/oracle.txt',
            task_os=self.task_env_config.os)
        self._context_sha256 = context_identity(self.environment_dir)
        self._env_vars.main_image_name = 'ic-atlas-task-' + self._context_sha256 + ':agent'

    @staticmethod
    def _requires_egress_control(**kwargs):
        # Docker's network namespace is disabled; no proxy sidecar is needed.
        return False

    @property
    def capabilities(self):
        return EnvironmentCapabilities(disable_internet=True, mounted=False, docker_compose=True)

    async def set_network_policy(self, policy):
        require_offline(policy)
        self._network_policy = policy

    @property
    def _docker_compose_paths(self):
        paths = super()._docker_compose_paths
        return paths + ([self._security_path] if self._security_path else [])

    async def exec(self, command, user=None, **kwargs):
        effective = self.default_user if user is None else user
        root_user = effective in (None, 'root', 'root:root', '0', '0:0', 0)
        if self.agent_phase_closed and not root_user:
            raise RuntimeError('agent command admission is closed')
        is_verifier = command == self._verifier_command and root_user
        if is_verifier and not self._sealed:
            raise RuntimeError('verifier attempted to run before sealing')
        if command == self._oracle_command and self._reference_check == 'oracle':
            await self.trusted('reference-log')
        if is_verifier:
            command = shlex.join([
                '/usr/bin/env', '-i', 'PATH=/usr/local/bin:/usr/bin:/bin',
                'HOME=/root', 'LANG=C.UTF-8', 'LC_ALL=C.UTF-8',
                'PYTHONNOUSERSITE=1', 'PYTHONDONTWRITEBYTECODE=1',
                'IC_ATLAS_GLSIM_LIB=/opt/pdk/sky130hd/verilog/sky130_fd_sc_hd_glsim.v',
                '/bin/bash', '--noprofile', '--norc', '-c', 'cd / && ' + command,
            ])
            kwargs['cwd'] = '/'
            kwargs['env'] = {}
        result = await super().exec(command=command, user=user, **kwargs)
        if is_verifier:
            await self.trusted('export-logs', '--host-uid', str(os.getuid()), '--host-gid', str(os.getgid()))
        return result

    async def trusted(self, *args):
        command = ['/usr/bin/env', '-i', 'PATH=/usr/local/bin:/usr/bin:/bin',
                   '/usr/bin/python3', '-I', GUARD, *args]
        result = await self.exec(shlex.join(command), user='root', timeout_sec=40)
        if result.return_code:
            raise RuntimeError('trusted lifecycle guard failed: ' + (result.stderr or result.stdout or 'no diagnostics'))
        return json.loads(result.stdout)

    async def start(self, force_build):
        if self.task_config_path.read_bytes() != self.task_config_bytes:
            raise RuntimeError('root task configuration changed before the image build')
        if context_identity(self.environment_dir) != self._context_sha256:
            raise RuntimeError('task environment changed before the image build')
        self._security_path = self.trial_paths.trial_dir / 'ic_atlas_security.json'
        self._security_path.parent.mkdir(parents=True, exist_ok=True)
        security = {'services': {'main': {
            'user': '0:0', 'network_mode': 'none', 'privileged': False,
            'cap_drop': ['ALL'], 'cap_add': CAPABILITIES,
            'pids_limit': 4096, 'ipc': 'private', 'read_only': False,
        }}}
        if not self.task_env_config.docker_image:
            security['services']['main']['build'] = {'network': 'none'}
            security['services']['main']['image'] = self._env_vars.main_image_name
        self._security_path.write_text(json.dumps(security, indent=2) + '\n')
        await super().start(force_build=force_build)
        if context_identity(self.environment_dir) != self._context_sha256:
            raise RuntimeError('task environment changed during the image build')
        result = await self._run_docker_compose_command(['ps', '-q', 'main'])
        container = result.stdout.strip()
        process = await asyncio.create_subprocess_exec(
            'docker', 'inspect', container, '--format',
            '{"host_config":{{json .HostConfig}},"image_id":{{json .Image}}}',
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, stderr = await process.communicate()
        if process.returncode:
            raise RuntimeError('cannot inspect trial isolation: ' + stderr.decode(errors='replace'))
        inspection = json.loads(stdout)
        actual = inspection['host_config']
        if (actual.get('NetworkMode') != 'none' or actual.get('Privileged')
                or actual.get('PidMode') == 'host' or actual.get('IpcMode') != 'private'
                or actual.get('Devices') or actual.get('Binds')
                or set(actual.get('CapDrop') or []) != {'ALL'}
                or set(actual.get('CapAdd') or []) != set(CAPABILITIES)
                or actual.get('NanoCpus') != self.task_env_config.cpus * 1_000_000_000
                or actual.get('Memory') != self.task_env_config.memory_mb * 1024**2
                or actual.get('PidsLimit') != 4096):
            raise RuntimeError('actual Docker isolation does not match the launcher policy')
        root = self.trial_paths.trial_dir
        (root / 'isolation.json').write_text(json.dumps({
            'schema': 'ic-atlas-docker-isolation-v1', 'container_id': container,
            'network_mode': actual['NetworkMode'], 'cap_add': actual['CapAdd'],
            'cap_drop': actual['CapDrop'], 'allocated_cpus': self.task_env_config.cpus,
            'memory_bytes': actual['Memory'], 'pids_limit': actual['PidsLimit'],
            'context_sha256': self._context_sha256,
            'build_image_name': self._env_vars.main_image_name,
            'actual_image_id': inspection['image_id'],
        }, indent=2) + '\n')
        manifest_path = root / 'official_tests_manifest.json'
        manifest_path.write_text(json.dumps(self.expected_tests, sort_keys=True) + '\n')
        (root / 'source_tests_manifest.json').write_text(json.dumps(self.source_tests, sort_keys=True) + '\n')
        (root / 'task_config.toml').write_bytes(self.task_config_bytes)
        runtime_path = root / 'runtime_config.json'
        runtime_path.write_text(json.dumps(self.public_config, sort_keys=True) + '\n')
        result = await self.exec(
            'install -d -o root -g root -m 0755 /logs '
            '&& install -d -o ic_atlas -g ic_atlas -m 0755 /logs/agent /logs/artifacts '
            '&& install -d -o root -g root -m 0700 /logs/verifier', user='root')
        if result.return_code:
            raise RuntimeError('could not initialize container-local logs: '
                               + (result.stderr or result.stdout or 'no diagnostics'))
        await super().upload_file(HERE / 'runner_guard.py', GUARD)
        await super().upload_file(manifest_path, MANIFEST)
        await super().upload_file(runtime_path, RUNTIME_CONFIG)
        result = await self.exec(
            '/bin/chown root:root ' + GUARD + ' ' + MANIFEST + ' ' + RUNTIME_CONFIG
            + ' && /bin/chmod 0444 ' + GUARD + ' ' + RUNTIME_CONFIG
            + ' && /bin/chmod 0400 ' + MANIFEST, user='root')
        if result.return_code:
            raise RuntimeError('could not install root-owned launcher guard')
        await self.trusted('initialize', '--trial-id', self.session_id,
                           '--cpus', str(self.task_env_config.cpus), '--manifest', MANIFEST)

    async def start_agent(self):
        if self.agent_phase_closed:
            raise RuntimeError('agent phase is already closed')
        if self._clock_started:
            return
        record = await self.trusted('start')
        self._clock_started = True
        (self.trial_paths.trial_dir / 'agent_clock_start.json').write_text(json.dumps(record, indent=2) + '\n')

    async def seal_agent(self, reason='finished'):
        self.agent_phase_closed = True
        if self._sealed:
            return
        try:
            record = await self.trusted('prepare', '--reason', reason)
        except TimeoutError as error:
            # Harbor may grade after an agent timeout; an incomplete seal is fatal.
            raise RuntimeError('agent interval sealing timed out') from error
        self._sealed = True
        (self.trial_paths.trial_dir / 'agent_clock_end.json').write_text(json.dumps(record, indent=2) + '\n')

    async def upload_dir(self, source_dir, target_dir):
        if (self._sealed and target_dir.rstrip('/') == '/logs/agent'
                and Path(source_dir).resolve() == self.trial_paths.agent_dir.resolve()):
            # Harbor retains host-generated transcripts; never overwrite sealed checkpoints.
            return
        if target_dir.rstrip('/') == '/tests':
            if not self.agent_phase_closed or not self._sealed:
                raise RuntimeError('official test upload requires a sealed agent phase')
            if test_manifest(source_dir) != self.source_tests:
                raise RuntimeError('host official tests changed since trial creation')
            if self.task_config_path.read_bytes() != self.task_config_bytes:
                raise RuntimeError('root task configuration changed since trial creation')
            with tempfile.TemporaryDirectory(prefix='ic-atlas-tests-',
                                             dir=self.trial_paths.trial_dir.parent) as directory:
                staged = Path(directory) / 'tests'
                shutil.copytree(source_dir, staged)
                for name in ('task.toml', 'measure/task.toml'):
                    destination = staged / name
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    destination.write_bytes(self.task_config_bytes)
                if test_manifest(staged) != self.expected_tests:
                    raise RuntimeError('staged official tests differ from the bound manifest')
                await super().upload_dir(staged, target_dir)
            await self.trusted('uploaded')
            return
        if self.agent_phase_closed:
            raise RuntimeError('agent file admission is closed')
        return await super().upload_dir(source_dir, target_dir)

    async def upload_file(self, source_path, target_path):
        if self.agent_phase_closed:
            raise RuntimeError('agent file admission is closed')
        return await super().upload_file(source_path, target_path)

    async def prepare_logs_for_host(self):
                                                                              
        if self._stopping:
            await super().prepare_logs_for_host()

    async def stop(self, delete):
        self.agent_phase_closed = True
        try:
            if self._clock_started and not self._sealed:
                try:
                    await self.seal_agent(reason='failed')
                except Exception as error:
                    (self.trial_paths.trial_dir / 'isolation_failure.txt').write_text(str(error) + '\n')
        finally:
            self._stopping = True
                                                                          
            await super().stop(delete=False)


class _GuardedAgentMixin:
    reference_check = None

    def _prepare_environment(self, environment):
        if not isinstance(environment, GuardedDockerEnvironment):
            raise ValueError('use ic_atlas_harbor.digital:GuardedDockerEnvironment')
        if environment._reference_check not in (None, self.reference_check):
            raise ValueError('conflicting reference-validation mode')
        environment._reference_check = self.reference_check
        (environment.trial_paths.trial_dir / 'execution_policy.json').write_text(json.dumps({
            'mode': 'reference-validation', 'reference_check': self.reference_check,
            'solution_injection_authorized': self.reference_check == 'oracle',
            'no_model_calls': True,
        }, indent=2) + '\n')

    async def setup(self, environment):
        self._prepare_environment(environment)
        await super().setup(environment)

    async def _run_agent(self, instruction, environment, context):
        await super().run(instruction, environment, context)

    async def run(self, instruction, environment, context):
        if not isinstance(environment, GuardedDockerEnvironment):
            raise ValueError('a guarded IC-Atlas environment is required')
        await environment.start_agent()
        reason = 'finished'
        try:
            await self._run_agent(instruction, environment, context)
        except asyncio.CancelledError:
            reason = 'cancelled'
            raise
        except BaseException:
            reason = 'failed'
            raise
        finally:
            await environment.seal_agent(reason)


class GuardedNop(_GuardedAgentMixin, NopAgent):
    reference_check = 'noop'

    @staticmethod
    def name():
        return 'ic-atlas-guarded-nop'


class GuardedOracle(_GuardedAgentMixin, BaseAgent):
    reference_check = 'oracle'

    @staticmethod
    def name():
        return 'ic-atlas-guarded-oracle'

    def version(self):
        return '1.0.0'

    async def setup(self, environment):
        self._prepare_environment(environment)
        task_dir = environment.environment_dir.resolve().parent
        self._oracle = OracleAgent(
            logs_dir=self.logs_dir, task_dir=task_dir, trial_paths=environment.trial_paths,
            agent_timeout_sec=Task(task_dir).config.agent.timeout_sec,
            logger=self.logger, extra_env=self.extra_env)
        self._oracle.session_id = self.session_id
        self._oracle.context_id = self.context_id
        await self._oracle.setup(environment)

    async def _run_agent(self, instruction, environment, context):
        await self._oracle.run(instruction, environment, context)


async def run_trial(config, reference_check=None):
    verify_harbor()
    if reference_check not in (None, 'oracle', 'noop'):
        raise ValueError('unknown reference-validation mode')
    if reference_check is not None:
        config.agent.name = 'oracle' if reference_check == 'oracle' else 'nop'
        config.agent.import_path = None
        config.agent.model_name = None
        config.agent.kwargs = {}
        config.agent.env = {}
    task = config.task.path.resolve(strict=True)
    config_bytes = (task / 'task.toml').read_bytes()
    raw = tomllib.loads(config_bytes.decode())
    runtime_config(raw)
    validate_task(raw)
    if (config.verifier.disable or config.environment.env or config.environment.mounts
            or config.install_only or config.source_trial is not None):
        raise ValueError('disabled grading, injected environment and extra mounts are prohibited')
    if (config.environment.kwargs or config.environment.import_path
            or config.environment.extra_docker_compose):
        raise ValueError('custom environment injection is prohibited')
    if config.agent.name == 'oracle' and reference_check != 'oracle':
        raise ValueError('oracle injects the solution; use a solving agent for an isolated rollout')
    if (config.trials_dir / config.trial_name).exists():
        raise ValueError('use a fresh trial name; existing evidence is never overwritten')
    if (config.trials_dir / config.trial_name).resolve().is_relative_to(task.parent):
        raise ValueError('run trials outside the delivery directory, then retain only validated jobs')
    config.environment.type = None
    config.environment.import_path = 'ic_atlas_harbor.digital:GuardedDockerEnvironment'
    config.environment.kwargs = {'official_tests': str(task / 'tests'),
                                 'task_config_path': str(task / 'task.toml'),
                                 'task_config_sha256': hashlib.sha256(config_bytes).hexdigest(),
                                 'reference_check': reference_check}
    config.environment.delete = False
    trial = await Trial.create(config)
    environment = trial.agent_environment
    if not isinstance(environment, GuardedDockerEnvironment):
        raise RuntimeError('Harbor did not instantiate the required guarded environment')
    if trial.agent.name() == 'oracle' and reference_check != 'oracle':
        raise ValueError('oracle injects the solution; an isolated solving rollout is required')
    (trial.paths.trial_dir / 'execution_policy.json').write_text(json.dumps({
        'mode': 'reference-validation' if reference_check else 'solving-rollout',
        'reference_check': reference_check,
        'solution_injection_authorized': reference_check == 'oracle',
        'no_model_calls': reference_check is not None,
    }, indent=2) + '\n')
    original_run = trial.agent.run

    async def interval_run(*args, **kwargs):
        reason = 'finished'
        try:
            return await original_run(*args, **kwargs)
        except asyncio.CancelledError:
            reason = 'cancelled'
            raise
        except BaseException:
            reason = 'failed'
            raise
        finally:
                                                                                  
            await environment.seal_agent(reason)

    trial.agent.run = interval_run

    async def start_hook(event):
        await environment.start_agent()

    async def verify_hook(event):
        await environment.seal_agent('failed' if trial.result.exception_info else 'finished')

    trial.add_hook(TrialEvent.AGENT_START, start_hook)
    trial.add_hook(TrialEvent.VERIFICATION_START, verify_hook)
    return await trial.run()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', type=Path,
                        help='Harbor TrialConfig JSON with task, agent, trial_name and trials_dir')
    parser.add_argument('--task', type=Path, help='task directory for reference validation')
    parser.add_argument('--trials-dir', type=Path, help='output directory outside the delivery package')
    parser.add_argument('--trial-name', help='new reference-validation trial name')
    parser.add_argument('--check', choices=('oracle', 'noop'),
                        help='explicit reference validation; oracle injects the official solution')
    args = parser.parse_args()
    if args.config:
        if args.task or args.trials_dir or args.trial_name:
            parser.error('--config cannot be combined with reference trial settings')
        config = TrialConfig.model_validate_json(args.config.read_text())
    else:
        if not args.task or not args.check or not args.trials_dir or not args.trial_name:
            parser.error('reference validation requires --task, --check, --trials-dir and --trial-name')
        config = TrialConfig.model_validate({
            'task': {'path': str(args.task.resolve(strict=True))},
            'trials_dir': str(args.trials_dir.resolve()), 'trial_name': args.trial_name,
            'agent': {'name': 'oracle' if args.check == 'oracle' else 'nop'},
        })
    result = asyncio.run(run_trial(config, reference_check=args.check))
    print(result.model_dump_json(indent=2))
    if result.verifier_result is None:
        raise SystemExit(1)


if __name__ == '__main__':
    sys.modules['ic_atlas_harbor.digital.runner'] = sys.modules[__name__]
    main()
