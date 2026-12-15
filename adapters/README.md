# IC-ATLAS on Harbor

The Spec-to-GDS adapters record checkpoint timing and run the verifier after the agent finishes. Use Harbor 0.21.0 on Linux amd64 with Python 3.12+, Docker Engine, BuildKit and Compose. For installation and a first digital run, see the [quickstart](../README.md#quickstart).

Run these examples from the repository root. Choose a new trial name on each run.

```sh
export PYTHONPATH="$PWD/adapters${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
OUT="$(cd .. && pwd)/ic-atlas-results"
mkdir -p "$OUT"
```

## Digital Oracle and No-Op

To test the empty-submission path, run the AES task with the guarded no-op agent. Use `ic_atlas_harbor.digital:GuardedOracle` to submit the packaged reference.

```sh
harbor trials start -p tasks/spec2gds/digital/aes \
  --env ic_atlas_harbor.digital:GuardedDockerEnvironment \
  -a ic_atlas_harbor.digital:GuardedNop \
  --trials-dir "$OUT" --trial-name aes-noop
```

## Analog Oracle and No-Op

Run the Bandgap reference through layout extraction and electrical simulation. To test an empty submission, select `ic_atlas_harbor.analog.agents.offline:OfflineNop`.

```sh
harbor trials start -p tasks/spec2gds/analog/bandgap-reference \
  --env ic_atlas_harbor.analog.agents.analog_environment:AnalogOfflineEnvironment \
  -a ic_atlas_harbor.analog.agents.offline:OfflineOracle \
  --trials-dir "$OUT" --trial-name bandgap-oracle
```

If the image build needs host networking, append `--environment-kwarg build_network=host`. The agent and verifier containers still run offline.

## Black-box tasks

Use Harbor's built-in `oracle` or `nop`. Harbor starts the reference service, then grades the submitted netlist in a separate verifier. Both image builds need working Docker networking. The NVDLA verifier requests 32 CPUs and 100 GiB of RAM.

```sh
harbor trials start -p tasks/black-box/nvdla-anonymous -a oracle \
  --trials-dir "$OUT" --trial-name nvdla-oracle
```

For a model trial, select your configured Harbor agent and model. Each circuit has an `-anonymous` and an `-anotated` directory. The latter includes descriptions of the circuit and its ports.

## Model trials

**Digital.** Use a host-side Harbor agent that can operate the offline container. Create `$OUT/trial.json` and replace the example agent import path and model ID with your own.

```json
{
  "task": {"path": "tasks/spec2gds/digital/gcd"},
  "agent": {"import_path": "your_agent_package:YourAgent", "model_name": "provider/model-id"},
  "trials_dir": "../ic-atlas-results",
  "trial_name": "gcd-model"
}
```

```sh
python -m ic_atlas_harbor.digital.runner --config "$OUT/trial.json"
```

**Analog.** Set `IC_ATLAS_MODEL_BASE_URL` and `IC_ATLAS_MODEL_API_KEY` on the host. The offline agent reaches inference through the adapter's relay. Set `CLAUDE_BIN` to your local Linux amd64 Claude Code executable and `MODEL` to your model ID.

```sh
python -m ic_atlas_harbor.analog.run_analog tasks/spec2gds/analog/bandgap-reference \
  --agent claude-code --runtime "$CLAUDE_BIN" --model "$MODEL" \
  --jobs-dir "$OUT/jobs" --job-name bandgap-model --run
```

Omit `--run` to preview the command. For Codex, use `--agent codex` and point `--runtime` to a vendor directory containing `bin/codex`. `--validate-only` checks the task without starting a model or Docker.

## Results

Open `$OUT/<trial-name>/result.json` for the trial outcome and `verifier/` in the trial directory for individual checks. A completed trial has `exception_info: null`. A Spec-to-GDS oracle reports final quality under `reward` (digital) or `final_score` (analog). The reference scores 1. A better qualified design can score higher.

For digital tasks, `verifier/rubric_result.json` records `final_quality_available` and `otq_available`. A history-clock failure leaves the verified final reward intact. If the final measurement fails, Harbor writes a zero reward and the report records `final_quality_score: null`. For analog tasks, `verifier/grade_result.json` records `final_score_available` and `otq_score_available`; a history-only failure leaves the verified final in `verifier/reward.json` and omits OTQ.

For black-box tasks, `verifier/wlm-stage.json` records functional progress and the PPA stage status. If PPA measurement fails after functional testing completes, the report retains the functional score and the passed and total case counts.

Optimization Trajectory Quality (OTQ) averages the best verified checkpoint quality over the agent's actual CPU time, then multiplies it by the fraction of admitted unique checkpoints that qualified. The adapters seal the single-step agent interval before grading. Keep the task's resource limits and mounts when using these adapters.
