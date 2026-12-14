# IC-ATLAS

IC-ATLAS is a benchmark for chip design agents. Agents turn circuit specifications into layouts or reconstruct a working chip by probing its pins. The collection has [69 Harbor tasks](tasks/INDEX.json).

<p align="center">
  <a href="docs/media/IC-Atlas-Tasks-and-Evaluation-v5.mp4"><img src="docs/media/tasks-and-evaluation-preview.webp" width="720" alt="Video overview of Spec-to-GDS and black-box reconstruction"></a><br>
  <a href="docs/media/IC-Atlas-Tasks-and-Evaluation-v5.mp4">Watch the IC-ATLAS tasks and evaluation overview (1:06)</a>
</p>

| Track | Tasks | Task format |
| --- | ---: | --- |
| [Digital Spec-to-GDS](tasks/spec2gds/digital) | 24 | Implement the specified behavior and interface in RTL. Synthesize, place and route it on SKY130, then submit the routed OpenDB database. |
| [Analog Spec-to-GDS](tasks/spec2gds/analog) | 9 | Choose a topology and size the devices to meet the electrical specification. Submit a GDS layout for extraction and post-layout simulation. |
| [Black-box reconstruction](tasks/black-box) | 36 | Probe one of 18 reference circuits through anonymous or annotated pins. Submit a Nangate45 netlist that reproduces its outputs bit for bit and cycle for cycle. |

Spec-to-GDS scores the delivered layout against a reference and tracks how early the agent finds better verified checkpoints. Black-box tasks check hidden traces before scoring the netlist's power, delay and area.

## Quickstart

Run the packaged GCD reference with Harbor 0.21.0. It needs Linux amd64, Python 3.12+, Docker with BuildKit and Compose, 16 CPUs and 24 GiB of RAM. The first build downloads its dependencies.

```sh
git clone https://github.com/UniPat-AI/IC-ATLAS.git
cd IC-ATLAS
python3.12 -m venv ../ic-atlas-venv
. ../ic-atlas-venv/bin/activate
python -m pip install 'harbor==0.21.0'
export PYTHONPATH="$PWD/adapters${PYTHONPATH:+:$PYTHONPATH}"
export PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True

harbor trials start -p tasks/spec2gds/digital/gcd \
  --env ic_atlas_harbor.digital:GuardedDockerEnvironment \
  -a ic_atlas_harbor.digital:GuardedOracle \
  --trials-dir ../ic-atlas-results --trial-name gcd-oracle
```

The expected reward is `1.0` in `../ic-atlas-results/gcd-oracle/result.json`. For an empty submission, use `GuardedNop` and a fresh trial name. Its expected reward is `0.0`.

[Run an analog task](adapters/README.md#analog-oracle-and-no-op) · [Run a black-box task](adapters/README.md#black-box-tasks) · [Run a model](adapters/README.md#model-trials)
