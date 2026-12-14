"""Same-container analog verifier resource phase for Harbor 0.21.0."""
import asyncio
import json
from pathlib import Path
import shlex
import tomllib

from harbor.utils.scripts import build_execution_command

from .offline_environment import OfflineDockerEnvironment


ORACLE_REWARD_PROJECTION = '''import json, math
from pathlib import Path
path = Path('/logs/verifier/reward.json')
reward = json.loads(path.read_text())
if not isinstance(reward, dict) or not {'final_score'} <= reward.keys() <= {'final_score', 'otq_score'}:
    raise ValueError('unexpected native reward fields')
score = reward['final_score']
if type(score) not in (int, float) or not math.isfinite(score) or score < 0:
    raise ValueError('invalid native final score')
path.write_text(json.dumps({'final_score': score}, allow_nan=False) + '\\n')
'''


class AnalogOfflineEnvironment(OfflineDockerEnvironment):
    def __init__(self, *, verifier_cpus=None, verifier_memory_mb=None, **kwargs):
        task = Path(kwargs['environment_dir']).resolve().parent
        config = tomllib.loads((task / 'task.toml').read_text())
        resources = config['ic_atlas']['verifier_resources']
        self.verifier_cpus = resources['cpus']
        self.verifier_memory_mb = resources['memory_mb']
        for requested, expected in ((verifier_cpus, self.verifier_cpus),
                                    (verifier_memory_mb, self.verifier_memory_mb)):
            if requested is not None and int(requested) != expected:
                raise ValueError('verifier resource override differs from task manifest')
        if type(self.verifier_cpus) is not int or type(self.verifier_memory_mb) is not int:
            raise ValueError('verifier resources must be integers')
        if self.verifier_cpus < 1 or self.verifier_memory_mb < 1:
            raise ValueError('invalid verifier resource allocation')
        self.verifier_resources_active = False
        self._oracle_final_only = False
        super().__init__(**kwargs)
        self._verifier_command = build_execution_command(
            '/tests/test.sh', stdout_path='/logs/verifier/test-stdout.txt',
            task_os=self.task_env_config.os)

    async def exec(self, command, user=None, **kwargs):
        effective_user = self.default_user if user is None else user
        oracle_verifier = (
            self._oracle_final_only and command == self._verifier_command
            and effective_user in ('root', 'root:root', '0', '0:0', 0))
        if oracle_verifier and not self.agent_phase_closed:
            raise RuntimeError('cannot report Oracle quality before agent termination')
        result = await super().exec(command=command, user=user, **kwargs)
        if oracle_verifier and result.return_code == 0:
            published = await super().exec(
                command='python3 -I -c ' + shlex.quote(ORACLE_REWARD_PROJECTION),
                user='root', timeout_sec=30)
            if published.return_code:
                detail = published.stderr or published.stdout or 'reward projection failed without output'
                raise RuntimeError('could not publish Oracle final quality: ' + detail)
        return result

    async def prepare_logs_for_host(self):
        if not self._container_started:
            return
        await super().prepare_logs_for_host()
        if self.verifier_resources_active:
            return
        if self._stopping or (self.agent_failure is not None and self.agent_failure.get('seal_error')):
            # Log recovery and container teardown must not allocate verifier
            # resources or replace the already recorded agent/sealing failure.
            return
        if not self.agent_phase_closed:
            raise ValueError('cannot resize resources before agent termination')
        seal = await self.exec(command='test -f /var/lib/ic_atlas/agent_session/end.json', user='root')
        if seal.return_code:
            raise ValueError('missing sealed agent interval')
        identity = await self.assert_isolated()
        process = await asyncio.create_subprocess_exec('docker', 'update',
            '--cpus', str(self.verifier_cpus), '--memory', str(self.verifier_memory_mb) + 'm',
            '--memory-swap', str(self.verifier_memory_mb) + 'm', identity['container_id'],
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        _, stderr = await process.communicate()
        if process.returncode:
            raise RuntimeError('could not allocate native verifier resources: ' + stderr.decode())
        process = await asyncio.create_subprocess_exec('docker', 'inspect', identity['container_id'],
            '--format', '{{json .HostConfig}}', stdout=asyncio.subprocess.PIPE)
        stdout, _ = await process.communicate()
        config = json.loads(stdout)
        if (process.returncode or config['NanoCpus'] != self.verifier_cpus * 10**9
                or config['Memory'] != self.verifier_memory_mb * 1024**2
                or config['MemorySwap'] != self.verifier_memory_mb * 1024**2
                or config['NetworkMode'] != 'none'):
            raise ValueError('native verifier resource or network mismatch')
        self.verifier_resources_active = True
