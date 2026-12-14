# IC-ATLAS

IC-ATLAS is a benchmark for chip design agents. Agents turn circuit specifications into layouts or reconstruct a working chip by probing its pins. The collection has [69 Harbor tasks](tasks/INDEX.json).

<p align="center">
  <a href="tasks/spec2gds/digital/jpeg/instruction.md"><img src="docs/images/jpeg-signal-routes.webp" width="440" alt="Signal routing in the JPEG encoder layout"></a><br>
  <em>Signal routing in the JPEG encoder.</em>
</p>

| Track | Tasks | What the agent builds |
| --- | ---: | --- |
| [Digital Spec-to-GDS](tasks/spec2gds/digital) | 24 | Write RTL and take it through synthesis, placement and routing on SKY130. [JPEG encoder](tasks/spec2gds/digital/jpeg/instruction.md) |
| [Analog Spec-to-GDS](tasks/spec2gds/analog) | 9 | Choose the topology, size the devices and draw a layout that meets its electrical specs after extraction. [High-bandwidth op-amp](tasks/spec2gds/analog/opamp-high-gbw/instruction.md) |
| [Black-box reconstruction](tasks/black-box) | 36 | Probe one of 18 circuits and reproduce its behavior cycle by cycle in a Nangate45 netlist. Each circuit comes with anonymous or annotated pins. [1,024-point FFT](tasks/black-box/fft-anonymous/instruction.md) |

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
