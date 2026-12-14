# IC-ATLAS

IC-ATLAS tests how well an agent can design a chip from a specification or reconstruct a working circuit by experimenting with its pins. The repository contains **69 runnable Harbor tasks**. There are 24 digital and 9 analog Spec-to-GDS tasks, plus 18 black-box circuits with two levels of interface information each. [Task index](tasks/INDEX.json)

| Track | What the agent does | Example |
| --- | --- | --- |
| Digital Spec-to-GDS | Write RTL from a functional specification and build a Yosys and OpenROAD flow on SKY130. Submit the final routed OpenDB database. The verifier checks gate-level behavior and physical implementation, then measures performance, die area and workload energy. | Choose how much arithmetic to share in a [JPEG encoder](tasks/spec2gds/digital/jpeg/instruction.md). |
| Analog Spec-to-GDS | Choose a circuit topology, size devices and route a SKY130 layout. Submit GDS. The verifier extracts the circuit and tests its electrical behavior under the loads and operating conditions in the specification. | Balance gain, bandwidth and stability in a [high-bandwidth op-amp](tasks/spec2gds/analog/opamp-high-gbw/instruction.md). |
| Black-box reconstruction | Drive a reference circuit through a stateful probe, observe its outputs and submit a Nangate45 gate-level Verilog netlist. Hidden tests check bit- and cycle-accurate behavior before the verifier evaluates power, delay and area. | Infer the latency and rounding behavior of a [1,024-point FFT](tasks/black-box/fft-anonymous/instruction.md). |

Each black-box circuit has an anonymous variant with a pin interface and an annotated variant with additional circuit and port descriptions. The directory suffixes are `-anonymous` and `-anotated`. Compare the FFT probe instructions in the [anonymous task](tasks/black-box/fft-anonymous/environment/public/OBSERVE.md) and the [annotated task](tasks/black-box/fft-anotated/environment/public/OBSERVE.md).

## Run a reference design

Start with the digital GCD task. Its packaged reference, called the *oracle*, exercises the full verifier without a model or an API key. Use a Linux amd64 host with Python 3.12 or newer, Docker Engine, BuildKit and Docker Compose. Docker needs network access for the first image build. GCD requests 16 CPUs and 24 GiB of memory.

```sh
git clone https://github.com/UniPat-AI/IC-ATLAS.git
cd IC-ATLAS
```

Activate a Python environment with **Harbor 0.21.0**. To create one from scratch, run these commands.

```sh
python3.12 -m venv ../ic-atlas-venv
. ../ic-atlas-venv/bin/activate
python -m pip install 'harbor==0.21.0'
```

Run the remaining commands from the repository root. The Spec-to-GDS adapters load directly from the checkout. Use a fresh trial name each time.

```sh
harbor --version  # 0.21.0
export PYTHONPATH="$PWD/adapters${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1
export LITELLM_LOCAL_MODEL_COST_MAP=True
OUT="$(cd .. && pwd)/ic-atlas-results"
mkdir -p "$OUT"

harbor trials start -p tasks/spec2gds/digital/gcd \
  --env ic_atlas_harbor.digital:GuardedDockerEnvironment \
  -a ic_atlas_harbor.digital:GuardedOracle \
  --trials-dir "$OUT" --trial-name gcd-oracle

python -m json.tool "$OUT/gcd-oracle/result.json"
```

A successful GCD reference run has `exception_info: null` and `verifier_result.rewards.reward: 1.0`. For an empty-submission control, change `GuardedOracle` to `GuardedNop` and use `--trial-name gcd-noop`. Its expected reward is 0. The trial's `verifier/` directory contains the detailed checks.

## Run the other tracks

**Analog.** Run the Bandgap reference with the analog environment and oracle. Its final GDS is extracted and simulated; the expected `final_score` is 1. For an empty submission, use `OfflineNop` and a fresh trial name.

```sh
harbor trials start -p tasks/spec2gds/analog/bandgap-reference \
  --env ic_atlas_harbor.analog.agents.analog_environment:AnalogOfflineEnvironment \
  -a ic_atlas_harbor.analog.agents.offline:OfflineOracle \
  --trials-dir "$OUT" --trial-name bandgap-oracle
```

**Black-box.** Use Harbor's built-in `oracle` or `nop` agent. Harbor starts a reference service for probing and grades the submitted netlist in a separate verifier. The NVDLA verifier requests 32 CPUs and 100 GiB of memory.

```sh
harbor trials start -p tasks/black-box/nvdla-anonymous -a oracle \
  --trials-dir "$OUT" --trial-name nvdla-oracle
```

If Docker reports `bridge docker0 failed: Device does not exist` during a build, check the host's Docker bridge. The analog adapter also accepts `--environment-kwarg build_network=host` for build steps. Black-box tasks build a separate verifier image, so build networking must work for both environments.

## Run a model

For a digital Spec-to-GDS trial, configure a host-side Harbor agent that can operate the offline task container. Create `$OUT/trial.json` using the example below. Replace the agent import path and model ID with those of your installed agent and provider. The runner records the agent's CPU interval and seals the checkpoint history before verification.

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

For analog Claude Code, set `IC_ATLAS_MODEL_BASE_URL` and `IC_ATLAS_MODEL_API_KEY` on the host, set `CLAUDE_BIN` to the local Linux amd64 executable and `MODEL` to your model ID. Omit `--run` to preview the command. For black-box tasks, select your configured Harbor agent and model with the standard `harbor trials start` command. [Adapter setup and model options](adapters/README.md#model-trials)

```sh
python -m ic_atlas_harbor.analog.run_analog tasks/spec2gds/analog/bandgap-reference \
  --agent claude-code --runtime "$CLAUDE_BIN" --model "$MODEL" \
  --jobs-dir "$OUT/jobs" --job-name bandgap-model --run
```

## Reading the scores

Spec-to-GDS reports the quality of the **final delivered design** relative to a qualified reference. The reference scores 1, and a better qualified design can exceed 1. **Optimization Trajectory Quality (OTQ)** averages the best verified checkpoint quality over the agent's actual CPU time, rewarding earlier improvements. It scales that average by the fraction of admitted unique checkpoints that qualify. Oracle trials report final quality only.

Black-box reconstruction scores functional agreement on hidden traces. Once all functional cases pass, the verifier measures the submitted netlist against the reference under the task's fixed power, area and timing conditions. Each task's `instruction.md` gives its submission format, resource limits and scoring rules.
