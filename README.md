<div align="center">

<img src="docs/media/chip-design-agent-cover.webp" alt="A robot examining a chip under a microscope beside transistor and logic diagrams" width="360">

<h1>IC-Atlas: Exploring the Frontiers of Agentic Autonomous Chip Design</h1>

[![Spec-to-GDS paper on arXiv](https://img.shields.io/badge/arXiv-Spec--to--GDS-B91C1C?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/abs/2612.04375v1)
[![Black-box paper on arXiv](https://img.shields.io/badge/arXiv-Black--box-B91C1C?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/abs/2611.31082v3)
[![Read the IC-ATLAS blog post](https://img.shields.io/badge/Blog-Read_Post-B45309?style=for-the-badge&logo=substack&logoColor=white)](https://unipat.ai/blog/ic-atlas)
[![Leaderboard results](https://img.shields.io/badge/Leaderboard-Results-2563EB?style=for-the-badge&logo=googleanalytics&logoColor=white)](#leaderboards)

[Task distribution](#task-distribution) · [Task formats](#task-formats) · [Quick Start](#quick-start)

</div>

## Overview

IC-Atlas asks two questions about autonomous chip design. Can an agent turn a specification into a working digital or analog layout? Can it reconstruct a circuit by experimenting with its pins? Across 69 tasks, agents choose what to build, run experiments, and submit layouts or gate-level netlists for independent verification.

https://github.com/user-attachments/assets/196f5a46-95a4-4c48-aac0-931abd74b1d5

## Task distribution

| Track | Tasks | Task format |
| --- | ---: | --- |
| [Digital Spec-to-GDS](tasks/spec2gds/digital) | 24 | Implement the specified behavior and interface in RTL. Synthesize, place and route it on SKY130, then submit the routed OpenDB database. |
| [Analog Spec-to-GDS](tasks/spec2gds/analog) | 9 | Choose a topology and size the devices to meet the electrical specification. Submit a GDS layout for extraction and post-layout simulation. |
| [Black-box reconstruction](tasks/black-box) | 36 | Probe one of 18 reference circuits through anonymous or annotated pins. Submit a Nangate45 netlist that reproduces its outputs bit for bit and cycle for cycle. |

<p align="center">
  <img src="docs/media/spec-to-gds-domains.png" alt="Distribution of the 33 Spec-to-GDS designs across six digital and five analog domains" width="48%">
  <img src="docs/media/black-box-domains.png" alt="Distribution of the 18 black-box reference circuits across six digital domains" width="48%">
</p>

The charts count circuit designs. Each of the 18 black-box circuits appears in two tasks, one with anonymous pins and one with annotated pins.

## Task formats

### From specification to layout

Digital agents choose a microarchitecture, write RTL, and carry it through synthesis, placement, and routing. Analog agents choose a circuit topology, size devices, and refine the layout using post-layout simulation. Both can submit checkpoints as they work. Final quality compares the delivered design with its reference. Optimization Trajectory Quality (OTQ) rewards finding better verified designs earlier.

![Digital and analog design flows from the specification through the agent workspace to layout checkpoints and verification](docs/media/spec-to-gds-workflow.png)

### From pin traces to a netlist

An agent drives input pins and observes outputs over time. It chooses each experiment to infer what the circuit computes, what state it retains, and when its outputs change. It then submits a Nangate45 netlist. Hidden traces test whether the reconstruction reproduces the reference's behavior cycle for cycle. Power, delay, and area measure its implementation cost.

![Black-box reconstruction from a pin interface and probe experiments to a mapped netlist, hidden tests, and hardware cost](docs/media/black-box-workflow.png)

<a id="quickstart"></a>

## Quick Start

These steps run a bundled reference design (the Harbor `oracle`) and score it with the task verifier.

### 1. Check the prerequisites

Run the examples on Linux amd64 with Python 3.12 or later and Docker with BuildKit and the Compose plugin. The examples use Python 3.12. Docker needs network access for the first image build.

```sh
python3.12 --version
docker info
docker compose version
```

### 2. Clone the repository and install Harbor

```sh
git clone https://github.com/UniPat-AI/IC-ATLAS.git
cd IC-ATLAS
python3.12 -m venv ../ic-atlas-venv
. ../ic-atlas-venv/bin/activate
python -m pip install 'harbor==0.21.0'
harbor --version
```

### 3. Load the IC-Atlas adapters

Run these commands from the repository root. Keep the virtual environment active and use the same shell for the trial.

```sh
export PYTHONPATH="$PWD/adapters${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
```

### 4. Run a reference trial

Choose one command below. Each runs one reference solution and writes the trial to a named subdirectory of `../ic-atlas-results/`. Reference trials run locally without a model API key.

**Digital Spec-to-GDS.** Run the greatest common divisor circuit.

```sh
harbor trials start -p tasks/spec2gds/digital/gcd \
  --env ic_atlas_harbor.digital:GuardedDockerEnvironment \
  -a ic_atlas_harbor.digital:GuardedOracle \
  --trials-dir ../ic-atlas-results --trial-name gcd-oracle
```

**Analog Spec-to-GDS.** Run the bandgap voltage reference.

```sh
harbor trials start -p tasks/spec2gds/analog/bandgap-reference \
  --env ic_atlas_harbor.analog.agents.analog_environment:AnalogOfflineEnvironment \
  -a ic_atlas_harbor.analog.agents.offline:OfflineOracle \
  --trials-dir ../ic-atlas-results --trial-name bandgap-oracle
```

**Black-box reconstruction.** Run the NVDLA reference with anonymous pins.

```sh
harbor trials start -p tasks/black-box/nvdla-anonymous -a oracle \
  --trials-dir ../ic-atlas-results --trial-name nvdla-oracle
```

## Leaderboards

### Spec-to-GDS

Each model ran twice on each design. The table reports means over 48 digital runs and 18 analog runs per model. Final quality compares the delivered design to its reference (1.0). Optimization Trajectory Quality (OTQ) measures how early the agent found improvements that passed verification.

| Model | Digital final quality | Digital OTQ | Analog final quality | Analog OTQ |
| --- | ---: | ---: | ---: | ---: |
| Claude Opus 5.5 | **0.4554** | **0.2110** | **0.6343** | **0.3700** |
| GPT-6 Astra | 0.2600 | 0.1962 | 0.4929 | 0.2497 |
| GLM-5.3 | 0.0293 | 0.0116 | 0.1130 | 0.0380 |
| Kimi K3.1 Pro | 0.0268 | 0.0137 | 0.1133 | 0.0761 |
| DeepSeek V4.1 Flash | 0.0249 | 0.0113 | 0.0676 | 0.0101 |
| Qwen4-Max | 0.0000 | 0.0005 | 0.0518 | 0.0186 |

### Black-box reconstruction

Each model ran twice on 18 circuits in each pin setting. Scores are mean overall rewards. A full pass means the submitted netlist passed every hidden functional test in that run.

| Model | Anonymous score | Full passes / 36 | Annotated score | Full passes / 36 |
| --- | ---: | ---: | ---: | ---: |
| GPT-6 Astra | **0.4859** | 13 | 0.4800 | **17** |
| Claude Opus 5.5 | 0.4540 | **14** | **0.4838** | 13 |
| Kimi K3.1 Pro | 0.1129 | 5 | 0.0619 | 1 |
| DeepSeek V4.1 Flash | 0.0375 | 2 | 0.0935 | 2 |
| Qwen4-Max | 0.0336 | 1 | 0.0331 | 0 |
| GLM-5.3 | 0.0081 | 0 | 0.0178 | 0 |

## License

IC-Atlas licenses its original benchmark software, including the Harbor adapters, task runners, test drivers and scoring code, under the [MIT License](LICENSE).

Original IC-Atlas task descriptions, documentation and illustrations are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). When reusing them, credit the IC-Atlas contributors and any named creators, link to the license and indicate any changes. Third-party logos and trademarks belong to their respective owners. [Full license text](LICENSES/CC-BY-4.0.txt)

Upstream RTL, netlists, layouts, process libraries, tools and other third-party material retain their respective terms. The [third-party notices](THIRD_PARTY_NOTICES.md) identify sources and the components each notice covers.
