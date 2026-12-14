"""Per-trial isolation and read-only runtime mounts; no shared Harbor patch."""

import asyncio
import json
import os
from pathlib import Path
import shlex
import tempfile

from harbor.environments.docker.docker import DockerEnvironment
from harbor.environments.docker import COMPOSE_NO_NETWORK_PATH
from harbor.models.task.config import NetworkMode, NetworkPolicy

from ..common import runtime_path, verify_harbor


CHECKPOINT_PREFLIGHT = '''import os, stat
path = '/usr/local/bin/ic_atlas_checkpoint'
try:
    info = os.lstat(path)
except OSError as error:
    raise RuntimeError('checkpoint helper is unavailable: ' + str(error)) from error
if not stat.S_ISREG(info.st_mode) or info.st_uid != 0:
    raise RuntimeError('checkpoint helper must be a root-owned regular file: ' + path)
os.setgroups([])
os.setgid(2000)
os.setuid(2000)
readable = os.access(path, os.R_OK, effective_ids=True)
executable = os.access(path, os.X_OK, effective_ids=True)
writable = os.access(path, os.W_OK, effective_ids=True)
if not readable or not executable or writable:
    raise RuntimeError(
        'checkpoint helper permissions for UID 2000: readable=' + str(readable)
        + ', executable=' + str(executable) + ', writable=' + str(writable)
        + '; rebuild the image with root ownership and chmod 0755 after COPY; check inherited ACLs')
'''


class OfflineDockerEnvironment(DockerEnvironment):
    def __init__(self, *, runtime=None, runtime_kind=None, mounts=None, mounts_json=None,
                 tool_policy=None, network_policy=None, phase_network_policies=(),
                 build_network=None, **kwargs):
        verify_harbor()
        if mounts_json is not None:
            raise ValueError('legacy mounts_json is not supported; Harbor supplies typed mounts')
        config = kwargs['task_env_config']
        if build_network is not None and build_network not in ('default', 'host', 'none'):
            raise ValueError('build_network must be default, host, none, or omitted')
        if build_network is not None and config.docker_image:
            raise ValueError('build_network requires a task built from its Dockerfile')
        if (config.network_mode != NetworkMode.NO_NETWORK or config.env or config.mcp_servers
                or kwargs.get('persistent_env')):
            raise ValueError('offline task requires no internet, injected task env, or MCP servers')
        network_policy = network_policy or NetworkPolicy(network_mode=NetworkMode.NO_NETWORK)
        for policy in (network_policy, *phase_network_policies):
            if policy.network_mode != NetworkMode.NO_NETWORK or policy.allowed_hosts:
                raise ValueError('all runtime network policies must be no-network')
        environment_dir = Path(kwargs['environment_dir'])
        if (kwargs.get('extra_docker_compose') or (environment_dir / 'docker-compose.yaml').exists()):
            raise ValueError('additional compose overrides are not supported')
        for key in ('override_cpus', 'override_memory_mb', 'override_storage_mb', 'override_gpus', 'override_tpu'):
            if kwargs.get(key) is not None:
                raise ValueError('task resource overrides are not supported: ' + key)
        for key in ('cpu_enforcement_policy', 'memory_enforcement_policy'):
            if kwargs.get(key, 'auto') not in ('auto', 'limit'):
                raise ValueError('task resources require enforced limits: ' + key)
        paths = kwargs['trial_paths']
        expected = {
            '/logs/agent': paths.agent_dir.resolve(),
            '/logs/verifier': paths.verifier_dir.resolve(),
            '/logs/artifacts': paths.host_artifact_path('main', '/logs/artifacts').resolve(),
        }
        checked_mounts = []
        seen = set()
        for mount in mounts or []:
            target = mount.get('target')
            if (target not in expected or target in seen or mount.get('type') != 'bind'
                    or Path(mount.get('source', '')).resolve() != expected[target]
                    or set(mount) != {'type', 'source', 'target'}):
                raise ValueError('only Harbor trial log and artifact mounts are permitted')
            seen.add(target)
            checked_mounts.append(dict(mount))
        self.proxy_dir = None
        self.model_proxy = None
        self.agent_phase_closed = False
        self.agent_failure = None
        self._stopping = False
        self._container_started = False
        self._container_id = None
        self._build_network = build_network
        self._build_network_path = None
        self.runtime_kind = runtime_kind
        if tool_policy not in (None, 'authored-flow-no-bootstrap-v1'):
            raise ValueError('unsupported agent tool policy')
        self.tool_policy = tool_policy
        if runtime is not None or runtime_kind is not None:
            if runtime is None or runtime_kind not in ('codex', 'claude-code'):
                raise ValueError('native runtime and supported runtime_kind are both required')
            runtime = runtime_path(runtime_kind, runtime)
            target = '/opt/ic-atlas-agent' if runtime_kind == 'codex' else '/opt/ic-atlas-agent/bin/claude'
            self.proxy_dir = Path(tempfile.mkdtemp(prefix='ica-model-'))
            self.proxy_dir.chmod(0o755)
            checked_mounts += [
                {'type': 'bind', 'source': str(runtime), 'target': target, 'read_only': True},
                {'type': 'bind', 'source': str(self.proxy_dir),
                 'target': '/run/ic-atlas-model', 'read_only': True},
            ]
        try:
            super().__init__(mounts=checked_mounts, network_policy=network_policy,
                             phase_network_policies=phase_network_policies, **kwargs)
        except BaseException:
            if self.proxy_dir is not None:
                self.proxy_dir.rmdir()
            raise

    @staticmethod
    def _requires_egress_control(*, startup_network_policy, phase_network_policies):
        return False

    @property
    def capabilities(self):
        return super().capabilities.model_copy(update={
            'disable_internet': True, 'dynamic_network_policy': False, 'windows': False})

    def validate_network_policy_support(self, network_policy=None):
        policy = network_policy or self.network_policy
        if policy.network_mode != NetworkMode.NO_NETWORK or policy.allowed_hosts:
            raise ValueError('offline environment supports only no-network policies')
        return super().validate_network_policy_support(policy)

    @property
    def _docker_compose_paths(self):
        build = [self._build_network_path] if self._build_network_path is not None else []
        return [*super()._docker_compose_paths, *build, COMPOSE_NO_NETWORK_PATH]

    async def start(self, force_build):
        if self._build_network is not None:
            self._build_network_path = self.trial_paths.trial_dir / 'ic_atlas_build_network.json'
            self._build_network_path.parent.mkdir(parents=True, exist_ok=True)
            self._build_network_path.write_text(json.dumps({
                'services': {'main': {'build': {'network': self._build_network}}}
            }, indent=2) + '\n')
        await super().start(force_build)
        self._container_started = True
        # Harbor makes writable mounts mode 0777. Grading output must remain
        # private until all solver processes have stopped.
        code = '''import os, stat
from pathlib import Path
path = Path('/logs/verifier')
fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
try:
    if os.listdir(fd):
        raise RuntimeError('verifier output must be empty at trial start')
    os.fchown(fd, 0, 0)
    os.fchmod(fd, 0o755)
    info = os.fstat(fd)
    if info.st_uid != 0 or info.st_gid != 0 or stat.S_IMODE(info.st_mode) != 0o755:
        raise RuntimeError('verifier output permissions are not protected')
finally:
    os.close(fd)
'''
        result = await self.exec(command='python3 -I -c ' + shlex.quote(code), user='root')
        if result.return_code:
            detail = result.stderr or result.stdout or 'permission check failed without output'
            raise RuntimeError('could not protect verifier output: ' + detail)

    async def exec(self, command, user=None, **kwargs):
        effective_user = self.default_user if user is None else user
        if self.agent_phase_closed and effective_user in ('ic_atlas', '2000', 2000):
            raise RuntimeError('agent execution interval has ended')
        return await super().exec(command=command, user=user, **kwargs)

    async def prepare_agent_logs(self):
        # The native CLI owns the log directory; the host runner shares writes
        # through its primary group. Checkpoint archives keep their own modes.
        code = '''import os, stat
fd = os.open('/logs/agent', os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
try:
    os.fchown(fd, 2000, HOST_GID)
    os.fchmod(fd, 0o2775)
    info = os.fstat(fd)
    if info.st_uid != 2000 or info.st_gid != HOST_GID or stat.S_IMODE(info.st_mode) != 0o2775:
        raise RuntimeError('agent log sharing permissions are not established')
finally:
    os.close(fd)
'''.replace('HOST_GID', str(os.getgid()))
        result = await self.exec(command='python3 -I -c ' + shlex.quote(code), user='root')
        if result.return_code:
            detail = result.stderr or result.stdout or 'permission check failed without output'
            raise RuntimeError('could not share agent logs with the host runner: ' + detail)

    async def assert_isolated(self):
        result = await self._run_docker_compose_command(['ps', '-q', 'main'])
        container = result.stdout.strip()
        self._container_id = container
        proc = await asyncio.create_subprocess_exec(
            'docker', 'inspect', container, '--format', '{{json .HostConfig}}',
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, _ = await proc.communicate()
        if proc.returncode:
            raise RuntimeError('could not inspect trial isolation')
        config = json.loads(stdout)
        if (config.get('NetworkMode') != 'none' or config.get('Privileged')
                or config.get('PidMode') == 'host' or config.get('IpcMode') == 'host'
                or config.get('CapAdd') or config.get('Devices')):
            raise RuntimeError('trial container is not isolated')
        expected = self.task_env_config.cpus * 1_000_000_000
        if config.get('NanoCpus') != expected:
            raise RuntimeError('enforced CPU allocation differs from task')
        if config.get('Memory') != self.task_env_config.memory_mb * 1024**2:
            raise RuntimeError('enforced memory allocation differs from task')
        checkpoint = await self.exec(
            command='python3 -I -c ' + shlex.quote(CHECKPOINT_PREFLIGHT), user='root')
        if checkpoint.return_code:
            detail = checkpoint.stderr or checkpoint.stdout or 'permission check failed without output'
            raise RuntimeError('agent checkpoint helper failed startup preflight: ' + detail)
        if self.tool_policy:
            policy = await self.exec(
                command='python3 -I /etc/ic_atlas/check_agent_environment.py', user='ic_atlas')
            if policy.return_code:
                detail = policy.stderr or policy.stdout or 'checker failed without output'
                raise RuntimeError('agent image violates the no-bootstrap policy: ' + detail)
            if json.loads(policy.stdout).get('policy') != self.tool_policy:
                raise RuntimeError('agent image tool policy differs from the task')
        return {'network_mode': 'none', 'allocated_cpus': self.task_env_config.cpus,
                'memory_bytes': config['Memory'],
                'container_id': container,
                'model_transport': 'fixed-inference-unix-socket' if self.runtime_kind else 'none',
                'tool_policy': self.tool_policy}

    async def record_agent_failure(self, agent_error, seal_error, cleanup_error=None):
        def describe(error):
            return None if error is None else {'type': type(error).__name__, 'message': str(error)}
        record = {'schema': 'ic-atlas-agent-failure-v1', 'trial_id': self.session_id,
                  'agent_error': describe(agent_error), 'seal_error': describe(seal_error),
                  'cleanup_error': describe(cleanup_error),
                  'container_id': self._container_id}
        self.agent_failure = record
        try:
            if not self._container_id:
                raise RuntimeError('container identity was not established')
            # Read only lifecycle/resource fields; never serialize Docker's Env.
            template = ('{"container_state":{{json .State}},'
                        '"memory_limit_bytes":{{.HostConfig.Memory}},'
                        '"memory_swap_limit_bytes":{{.HostConfig.MemorySwap}}}')
            process = await asyncio.create_subprocess_exec(
                'docker', 'inspect', self._container_id, '--format', template,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            try:
                stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
            if process.returncode:
                raise RuntimeError('Docker failure inspection failed: ' + stderr.decode(errors='replace'))
            record.update(json.loads(stdout))
        except Exception as error:
            record['inspection_error'] = describe(error)
        try:
            (self.trial_paths.trial_dir / 'agent_failure.json').write_text(
                json.dumps(record, indent=2) + '\n')
        except Exception:
            self.logger.exception('Could not save agent failure diagnostics')
        return record

    async def prepare_logs_for_host(self):
        if not self._container_started:
            return
        # The grader checks archived ownership. Preserve it until grading ends.
        code = '''import os
from pathlib import Path
root = Path('/logs')
protected = root / 'agent/checkpoint_inputs'
for directory, directories, files in os.walk(root, followlinks=False):
    parent = Path(directory)
    directories[:] = [name for name in directories if parent / name != protected]
    for path in [parent, *(parent / name for name in files),
                 *(parent / name for name in directories if (parent / name).is_symlink())]:
        try:
            os.chown(path, UID, GID, follow_symlinks=False)
        except FileNotFoundError:
            pass
'''.replace('UID', str(os.getuid())).replace('GID', str(os.getgid()))
        try:
            result = await self.exec(command='python3 -I -c ' + shlex.quote(code), user='root')
            if result.return_code:
                raise RuntimeError('could not preserve checkpoint ownership')
        except Exception:
            if self.agent_failure is None and not self._stopping:
                raise
            self.logger.exception('Could not prepare logs after agent failure or during cleanup')

    async def stop(self, delete):
        self._stopping = True
        try:
            # Harbor's delete=True also removes images; keep shared images intact.
            await super().stop(delete=False)
        finally:
            if self.model_proxy is not None:
                await asyncio.to_thread(self.model_proxy.close)
                self.model_proxy = None
            if self.proxy_dir is not None:
                self.proxy_dir.rmdir()
