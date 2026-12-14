# IC-ATLAS Harbor Adapter

This directory adds IC-ATLAS lifecycle support to an existing **Harbor 0.21.0**
installation. It does not patch Harbor, install a replacement executable, or
require installing this adapter as a Python package. Use Linux amd64, Python
3.12 or newer, and Docker Engine with Compose. Task image dependencies remain
the responsibility of each task's Dockerfile.

Keep this directory alongside the task collection when publishing the repository:

```text
adapters/
  ic_atlas_harbor/
digital/
analog/
```

The task directories may instead live under `tasks/`; pass their actual paths
to `--path`. The adapter does not depend on a particular checkout location.

## Select Harbor and Load the Adapter

From the repository root, with the existing Harbor 0.21.0 environment active:

```sh
harbor --version
export PYTHONPATH="$PWD/adapters${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
export LITELLM_LOCAL_MODEL_COST_MAP=True
```

The version must be `0.21.0`. If multiple Harbor installations exist, activate
the intended environment or use its executable's full path. No change to the
system-wide `harbor` command is needed.

The adapters preserve the task's CPU and memory limits. Resource overrides,
disabled limit enforcement, extra host mounts, and additional Compose files
are rejected. Keep trial outputs outside this collection.

## Digital Oracle and No-Op

Set `OUT` to a writable results directory outside the task collection. Use a new
trial name for each invocation.

```sh
TASK=digital/aes
OUT=/path/to/rollout-results
harbor trials start -p "$TASK" \
  --env ic_atlas_harbor.digital:GuardedDockerEnvironment \
  -a ic_atlas_harbor.digital:GuardedNop \
  --trials-dir "$OUT" --trial-name aes-noop
```

For the packaged reference, select `ic_atlas_harbor.digital:GuardedOracle` and
a new trial name. Oracle explicitly makes the reference solution available to
the reference agent.

## Analog Oracle and No-Op

```sh
TASK=analog/bandgap-reference
OUT=/path/to/rollout-results
harbor trials start -p "$TASK" \
  --env ic_atlas_harbor.analog.agents.analog_environment:AnalogOfflineEnvironment \
  -a ic_atlas_harbor.analog.agents.offline:OfflineNop \
  --trials-dir "$OUT" --trial-name bandgap-noop
```

For the packaged reference, select
`ic_atlas_harbor.analog.agents.offline:OfflineOracle` and a new trial name.
The adapter reads the target task's verifier CPU and memory allocation and
applies it after sealing the agent's execution interval.

Oracle reports only final design quality to Harbor. Digital tasks expose
`reward`; analog tasks expose `final_score`. Oracle does not publish an OTQ
reward. Native verification, checkpoint evaluation and detailed audit records
are retained. Model and no-op reward reporting is unchanged.

For an analog Dockerfile build that needs host networking, append
`--environment-kwarg build_network=host` to the Harbor command. This optional
setting accepts `default`, `host`, or `none` and affects only Docker build steps;
the agent and verifier containers still run with `network_mode: none`. Omit it
to retain Docker's normal build networking. It does not apply to prebuilt images
and does not change the shared Docker daemon configuration.

## Model Trials

The digital launcher accepts a Harbor `TrialConfig` JSON for a host-side agent:

```sh
python -m ic_atlas_harbor.digital.runner --config /path/to/trial.json
```

For analog native Claude Code or Codex, keep the model endpoint and API key in
the host environment as `IC_ATLAS_MODEL_BASE_URL` and `IC_ATLAS_MODEL_API_KEY`.
Only the fixed inference relay is reachable from the offline agent container.
The agent executable must already be available locally; the adapter does not
download it.

```sh
python -m ic_atlas_harbor.analog.run_analog analog/bandgap-reference \
  --agent claude-code --runtime /path/to/claude --model MODEL \
  --jobs-dir /path/to/rollout-results/jobs --job-name bandgap-model --run
```

For Codex, use `--agent codex` and a vendor directory containing `bin/codex` as
`--runtime`. Omitting `--run` previews the command. `--validate-only` checks the
task without a model executable, credentials, or Docker execution.

## Lifecycle and Scoring

Use the paired adapter environment and agent shown above. The built-in
`-a nop` or `-a oracle` alone does not establish IC-ATLAS timing evidence.

The adapter records and seals the agent CPU interval, closes agent execution
before grading, and preserves the existing offline and hidden-test policies.
An unsuccessful interval seal aborts grading and produces no reward.
Digital tasks additionally bind the staged tests and root manifest to the
trusted guard. Analog tasks retain the existing shared-container resource
transition. The `otq_score` and `final_score` definitions, reference designs,
checkpoint budgets, and task timeouts are unchanged.

This adapter targets single-step task execution. It does not add regrading,
resuming a sealed trial, or a separate-verifier migration. A successful import
or command preview is not a substitute for full image and EDA validation.
