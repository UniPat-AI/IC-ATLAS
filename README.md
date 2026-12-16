<div align="center">

<img src="docs/media/chip-design-agent-cover.webp" alt="A robot examining a chip under a microscope beside transistor and logic diagrams" width="360">

<h1>IC-ATLAS</h1>

[![Spec-to-GDS paper on arXiv](https://img.shields.io/badge/arXiv-Spec--to--GDS-B91C1C?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/abs/2612.04375v1)
[![Black-box paper on arXiv](https://img.shields.io/badge/arXiv-Black--box-B91C1C?style=for-the-badge&logo=arxiv&logoColor=white)](https://arxiv.org/abs/2611.31082v3)
[![Read the IC-ATLAS blog post](https://img.shields.io/badge/Blog-Read_Post-B45309?style=for-the-badge&logo=substack&logoColor=white)](https://unipat.ai/blog/ic-atlas)
[![Leaderboard results](https://img.shields.io/badge/Leaderboard-Results-2563EB?style=for-the-badge&logo=googleanalytics&logoColor=white)](#leaderboards)

</div>

## Overview

IC-ATLAS evaluates how well AI agents can design digital and analog circuits from a specification or reconstruct a circuit by experimenting with its pins. In the 24 digital Spec-to-GDS tasks, agents choose a microarchitecture, write RTL, and refine the design through synthesis, placement, and routing. In the 9 analog tasks, they choose a topology, size the devices, and use post-layout simulation to check whether the layout meets its electrical targets. The 36 black-box tasks present 18 reference circuits, each with anonymous or annotated pins. Agents choose input sequences to infer what a circuit computes, what state it retains, and when its outputs change, then build a netlist that reproduces that behavior cycle for cycle.

https://github.com/user-attachments/assets/196f5a46-95a4-4c48-aac0-931abd74b1d5

| Track | Tasks | Task format |
| --- | ---: | --- |
| [Digital Spec-to-GDS](tasks/spec2gds/digital) | 24 | Implement the specified behavior and interface in RTL. Synthesize, place and route it on SKY130, then submit the routed OpenDB database. |
| [Analog Spec-to-GDS](tasks/spec2gds/analog) | 9 | Choose a topology and size the devices to meet the electrical specification. Submit a GDS layout for extraction and post-layout simulation. |
| [Black-box reconstruction](tasks/black-box) | 36 | Probe one of 18 reference circuits through anonymous or annotated pins. Submit a Nangate45 netlist that reproduces its outputs bit for bit and cycle for cycle. |

Spec-to-GDS scores the delivered layout against a reference and tracks how early the agent finds better verified checkpoints. Black-box tasks check hidden traces before scoring the netlist's power, delay and area.

## Quickstart

Use Linux amd64, Python 3.12+ and Docker with BuildKit and Compose. Set up Harbor 0.21.0 once, then choose a reference design below. The first build downloads its dependencies.

```sh
git clone https://github.com/UniPat-AI/IC-ATLAS.git
cd IC-ATLAS
python3.12 -m venv ../ic-atlas-venv
. ../ic-atlas-venv/bin/activate
python -m pip install 'harbor==0.21.0'
export PYTHONPATH="$PWD/adapters${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
```

**Digital Spec-to-GDS**

```sh
harbor trials start -p tasks/spec2gds/digital/gcd \
  --env ic_atlas_harbor.digital:GuardedDockerEnvironment \
  -a ic_atlas_harbor.digital:GuardedOracle \
  --trials-dir ../ic-atlas-results --trial-name gcd-oracle
```

**Analog Spec-to-GDS**

```sh
harbor trials start -p tasks/spec2gds/analog/bandgap-reference \
  --env ic_atlas_harbor.analog.agents.analog_environment:AnalogOfflineEnvironment \
  -a ic_atlas_harbor.analog.agents.offline:OfflineOracle \
  --trials-dir ../ic-atlas-results --trial-name bandgap-oracle
```

**Black-box reconstruction**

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
