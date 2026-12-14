"""Native Codex/Claude Code with offline tools and sealed agent CPU intervals."""

import asyncio
import hashlib
import json
import logging
import os
from pathlib import Path
import shlex

from harbor.agents.installed.claude_code import ClaudeCode
from harbor.agents.installed.codex import Codex
from harbor.agents.base import BaseAgent
from harbor.agents.nop import NopAgent
from harbor.agents.oracle import OracleAgent
from harbor.models.task.task import Task

from .model_proxy import ModelProxy
from .offline_environment import OfflineDockerEnvironment

HERE = Path(__file__).resolve().parent
LOCAL_API = 'http://127.0.0.1:8765'


def command_failure(result):
    detail = result.stderr or result.stdout or 'command returned no output'
    return f'exit={result.return_code}: {detail}'


def validate_recovered_end(start_stdout, end_stdout, trial_id, reason):
    start, end = json.loads(start_stdout), json.loads(end_stdout)
    if (type(start) is not dict or type(end) is not dict
            or set(end) != set(start) | {'end', 'reason', 'state'}
            or any(end.get(key) != value for key, value in start.items())
            or type(start.get('schema_version')) is not int or start['schema_version'] != 1
            or type(start.get('allocated_cpus')) is not int or start['allocated_cpus'] < 1
            or type(start.get('boot_id')) is not str or not start['boot_id']
            or type(start.get('start')) is not dict or type(end.get('end')) is not dict
            or start.get('trial_id') != trial_id
            or end.get('state') != 'complete' or end.get('reason') != reason):
        raise ValueError('recovered seal does not match the recorded start')
    for key in ('cpu_ns', 'mono_ns'):
        first, last = start.get('start', {}).get(key), end.get('end', {}).get(key)
        if type(first) is not int or type(last) is not int or not 0 <= first <= last:
            raise ValueError('recovered seal has an invalid clock')
    return end


class OfflineMixin:
    def __init__(self, *args, **kwargs):
        if any(kwargs.get(key) for key in ('config', 'mcp_servers', 'skills_dir', 'extra_env',
                                           'load_trajectory', 'prompt_template_path')):
            raise ValueError('external config, MCP, skills, env, and trajectory injection are disabled')
        super().__init__(*args, **kwargs)

    def _env_sources(self):
        # Harbor model/config resolution must never pick up host credentials.
        return (getattr(self, '_extra_env', {}),)

    async def install(self, environment):
        if not isinstance(environment, OfflineDockerEnvironment):
            raise ValueError('use the IC Atlas offline Docker environment')
        binary = 'codex' if isinstance(self, Codex) else 'claude'
        if environment.runtime_kind != ('codex' if binary == 'codex' else 'claude-code'):
            raise ValueError('runtime and harness do not match')
        if self.mcp_servers or self.skills_dir or self._extra_env:
            raise ValueError('external MCP, skills, and injected agent env are disabled')
        identity = await environment.assert_isolated()
        await environment.prepare_agent_logs()
        model = self.model_name.split('/')[-1]
        self._extra_env = {
            'OPENAI_API_KEY': 'ic-atlas-local-relay', 'OPENAI_BASE_URL': LOCAL_API + '/v1',
            'ANTHROPIC_API_KEY': 'ic-atlas-local-relay', 'ANTHROPIC_BASE_URL': LOCAL_API,
            'ANTHROPIC_MODEL': model, 'ANTHROPIC_DEFAULT_SONNET_MODEL': model,
            'ANTHROPIC_DEFAULT_OPUS_MODEL': model, 'ANTHROPIC_DEFAULT_HAIKU_MODEL': model,
            'CLAUDE_CODE_SUBAGENT_MODEL': model,
            'CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC': '1',
            'DISABLE_AUTOUPDATER': '1',
            'PATH': '/opt/ic-atlas-agent/bin:/opt/ic-atlas-agent/codex-path:'
                    '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
        }
        self._resolved_env_vars = {}
        if isinstance(self, Codex):
            self._resolved_flags['web_search'] = 'disabled'
        result = await environment.exec(
            command='/opt/ic-atlas-agent/bin/' + binary + ' --version', user='ic_atlas')
        if result.return_code:
            raise RuntimeError('native agent runtime cannot execute offline: ' + command_failure(result))
        self._version = self.parse_version(result.stdout)
        await environment.upload_file(HERE / 'model_relay.py', '/run/ic-atlas-relay.py')
        proxy = ModelProxy(environment.proxy_dir / 'model.sock',
                           os.environ['IC_ATLAS_MODEL_BASE_URL'],
                           os.environ['IC_ATLAS_MODEL_API_KEY'], model)
        environment.model_proxy = proxy
        proxy.start()
        result = await environment.exec(
            command='nohup python3 -I /run/ic-atlas-relay.py '
                    '--socket /run/ic-atlas-model/model.sock '
                    '> /run/ic-atlas-relay.log 2>&1 < /dev/null &', user='root')
        if result.return_code:
            raise RuntimeError('could not start local model relay')
        # A local health check cannot spend a model call or reach a remote URL.
        command = "python3 -I -c " + shlex.quote(
            "import http.client,time\n"
            "for i in range(50):\n"
            " try:\n"
            "  c=http.client.HTTPConnection('127.0.0.1',8765,timeout=1)\n"
            "  c.request('GET','/health'); r=c.getresponse(); assert r.status==403; break\n"
            " except OSError: time.sleep(.1)\n"
            "else: raise RuntimeError('relay unavailable')")
        result = await environment.exec(command=command, user='ic_atlas')
        if result.return_code:
            raise RuntimeError('local model transport failed preflight')
        self.logs_dir.parent.joinpath('offline_environment.json').write_text(
            json.dumps(dict(identity, harness=self.name(), version=self._version), indent=2) + '\n')

    def _resolve_auth_json_path(self):
        return None

    def _is_bedrock_mode(self):
        return False

    async def _exec(self, environment, command, user=None, env=None, **kwargs):
        env = dict(env or {})
        for key in list(env):
            if ('KEY' in key or 'TOKEN' in key or key.startswith('AWS_')
                    or key.endswith('_BASE_URL')):
                env.pop(key)
        env.update(self._extra_env)
        if isinstance(self, Codex) and 'codex exec ' in command:
            settings = {
                'web_search': 'disabled',
                'model_provider': 'ic_atlas_offline',
                'model_providers.ic_atlas_offline.name': 'IC Atlas local relay',
                'model_providers.ic_atlas_offline.base_url': LOCAL_API + '/v1',
                'model_providers.ic_atlas_offline.env_key': 'OPENAI_API_KEY',
                'model_providers.ic_atlas_offline.wire_api': 'responses',
                'model_providers.ic_atlas_offline.supports_websockets': False,
            }
            flags = ' '.join('-c ' + shlex.quote(key + '=' + json.dumps(value))
                             for key, value in settings.items())
            command = command.replace('codex exec ', 'codex exec ' + flags + ' ', 1)
        elif isinstance(self, ClaudeCode) and 'claude --verbose ' in command:
            command = command.replace('claude --verbose ',
                                      'claude --verbose --disallowedTools WebSearch,WebFetch ', 1)
        return await super()._exec(environment, command, user=user, env=env, **kwargs)


class SealedIntervalMixin:
    async def run(self, instruction, environment, context):
        trial_id = environment.session_id
        start = 'python3 -I /etc/ic_atlas/session_clock.py start --trial-id ' + shlex.quote(trial_id)
        start += ' --cpus ' + str(environment.task_env_config.cpus)
        result = await environment.exec(command=start, user='root')
        if result.return_code:
            raise RuntimeError('could not establish trusted agent interval: ' + command_failure(result))
        start_stdout = result.stdout
        self.logs_dir.parent.joinpath('agent_start.json').write_text(result.stdout)
        reason = 'finished'
        agent_error = None
        seal_error = None
        cleanup_error = None
        execution = asyncio.create_task(super().run(instruction, environment, context))
        try:
            await asyncio.shield(execution)
        except asyncio.CancelledError as error:
            agent_error = error
            reason = 'cancelled'
            environment.agent_phase_closed = True
            execution.cancel()
            raise
        except BaseException as error:
            agent_error = error
            reason = 'failed'
            raise
        finally:
            # Close exec admission before cancelling native cleanup. Timeout
            # cannot grant more tool time while a CLI's finally block runs.
            environment.agent_phase_closed = True
            try:
                result = await environment.exec(
                    command='python3 -I /etc/ic_atlas/session_clock.py end --reason ' + reason,
                    user='root', timeout_sec=30)
                if result.return_code:
                    raise RuntimeError(command_failure(result))
                self.logs_dir.parent.joinpath('agent_end.json').write_text(result.stdout)
            except Exception as error:
                seal_error = error
                recovery = {'initial_error': {'type': type(error).__name__, 'message': str(error)},
                            'state': 'unavailable'}
                try:
                    # A lost exec response may follow an already committed seal.
                    # Read it once; never sample the clock or call end again.
                    recovered = await environment.exec(
                        command='python3 -I /etc/ic_atlas/session_clock.py read-end --trial-id '
                                + shlex.quote(trial_id) + ' --reason ' + reason,
                        user='root', timeout_sec=10)
                    if recovered.return_code:
                        raise RuntimeError(command_failure(recovered))
                    validate_recovered_end(start_stdout, recovered.stdout, trial_id, reason)
                    self.logs_dir.parent.joinpath('agent_end.json').write_text(recovered.stdout)
                    recovery.update(state='recovered',
                        start_sha256=hashlib.sha256(start_stdout.encode()).hexdigest(),
                        end_sha256=hashlib.sha256(recovered.stdout.encode()).hexdigest())
                    seal_error = None
                except Exception as recovery_error:
                    recovery['read_error'] = {'type': type(recovery_error).__name__,
                                              'message': str(recovery_error)}
                try:
                    self.logs_dir.parent.joinpath('agent_seal_recovery.json').write_text(
                        json.dumps(recovery, indent=2) + '\n')
                except OSError:
                    logging.getLogger(__name__).exception('Could not save seal recovery diagnostics')
            finally:
                if not execution.done():
                    execution.cancel()
                await asyncio.gather(execution, return_exceptions=True)
                proxy = environment.model_proxy
                if proxy is not None:
                    try:
                        await asyncio.to_thread(proxy.close)
                    except Exception as error:
                        cleanup_error = error
                    finally:
                        environment.model_proxy = None
            if (seal_error is not None or cleanup_error is not None
                    or (agent_error is not None and reason != 'cancelled')):
                failure = await environment.record_agent_failure(agent_error, seal_error, cleanup_error)
                if seal_error is not None:
                    detail = 'could not seal agent termination: ' + str(seal_error)
                    if failure.get('container_state', {}).get('OOMKilled') is True:
                        detail += '; Docker reports OOMKilled=true'
                    if agent_error is not None:
                        detail += '; agent error: ' + type(agent_error).__name__ + ': ' + str(agent_error)
                    # A failed seal is not a normal agent exit: Harbor must not
                    # grade it through its recoverable nonzero-exit path.
                    raise RuntimeError(detail) from (agent_error or seal_error)
                if cleanup_error is not None and agent_error is None:
                    raise RuntimeError('could not close model relay: ' + str(cleanup_error)) from cleanup_error


class OfflineCodex(SealedIntervalMixin, OfflineMixin, Codex):
    _REMOTE_CODEX_HOME = Path('/home/ic_atlas/.codex-runtime')
    @staticmethod
    def name():
        return 'ic-atlas-offline-codex'


class OfflineClaudeCode(SealedIntervalMixin, OfflineMixin, ClaudeCode):
    @staticmethod
    def name():
        return 'ic-atlas-offline-claude-code'


class ReferenceMixin(SealedIntervalMixin):
    SUPPORTS_WINDOWS = False

    async def setup(self, environment):
        if not isinstance(environment, OfflineDockerEnvironment):
            raise ValueError('use the IC Atlas offline Docker environment')
        if environment.runtime_kind is not None or environment.proxy_dir is not None:
            raise ValueError('reference agents do not use a native runtime or model proxy')
        if self.mcp_servers or self.skills_dir or self._extra_env or self.load_trajectory:
            raise ValueError('reference agents do not accept injected MCP, skills, env, or trajectories')
        identity = await environment.assert_isolated()
        await environment.prepare_agent_logs()
        self.logs_dir.parent.joinpath('offline_environment.json').write_text(
            json.dumps(dict(identity, harness=self.name(), version=self.version()), indent=2) + '\n')
        await super().setup(environment)


class OfflineNop(ReferenceMixin, NopAgent):
    @staticmethod
    def name():
        return 'ic-atlas-offline-nop'


class OfflineOracle(ReferenceMixin, OracleAgent):
    def __init__(self, logs_dir, **kwargs):
        # Harbor injects task paths only for its built-in oracle name. Custom
        # agents obtain the authoritative paths when their environment exists.
        self._requested_task_dir = kwargs.pop('task_dir', None)
        self._requested_trial_paths = kwargs.pop('trial_paths', None)
        self._agent_timeout_sec = kwargs.pop('agent_timeout_sec', None)
        self._step_index = 0
        BaseAgent.__init__(self, logs_dir=logs_dir, **kwargs)

    async def setup(self, environment):
        task_dir = environment.environment_dir.resolve().parent
        if (self._requested_task_dir is not None
                and Path(self._requested_task_dir).resolve() != task_dir):
            raise ValueError('oracle task must match its environment')
        if (self._requested_trial_paths is not None
                and self._requested_trial_paths != environment.trial_paths):
            raise ValueError('oracle trial paths must match its environment')
        self._task = Task(task_dir)
        self._trial_paths = environment.trial_paths
        if self._agent_timeout_sec is None:
            self._agent_timeout_sec = self._task.config.agent.timeout_sec
        await super().setup(environment)
        environment._oracle_final_only = True

    @staticmethod
    def name():
        return 'ic-atlas-offline-oracle'
