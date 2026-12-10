"""Build the selected Harbor task images on this Docker host."""
import argparse
from pathlib import Path
import subprocess
import time


def build(context, image, *options):
    command = ["docker", "buildx", "build", "--builder", "default", "--platform",
               "linux/amd64", "--load", "--provenance=false", "-t", image, *options, str(context)]
    for attempt in range(3):
        try:
            subprocess.run(command, check=True)
            return
        except subprocess.CalledProcessError:
            if attempt == 2:
                raise
            time.sleep(10 * (attempt + 1))


def main():
    repo = Path(__file__).resolve().parents[1]
    circuits = sorted(p.parent.name.removeprefix("black-box-").removesuffix("-anonymous")
                      for p in (repo / "tasks").glob("black-box-*-anonymous/task.toml"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operator_build", type=Path, help="Unpacked operator-build directory")
    parser.add_argument("--task", choices=circuits, action="append", help="Build one circuit pair")
    args = parser.parse_args()
    selected = list(dict.fromkeys(args.task or circuits))
    for code in selected:
        for role in ("reference", "verifier"):
            for stage in ("base", "update"):
                if not (args.operator_build / code / role / stage / "Dockerfile").is_file():
                    parser.error(f"Missing build inputs for {code} {role} {stage}")
    build(repo / "runtime/agent-base", "ic-atlas-local/agent-base:20261211")
    for code in selected:
        for role in ("reference", "verifier"):
            path = args.operator_build / code / role
            base = f"ic-atlas-local/{code}-{role}-base:20261211"
            build(path / "base", base)
            build(path / "update", f"ic-atlas-local/{code}-{role}:20261211",
                  "--build-arg", f"BASE_IMAGE={base}")
        for setting in ("anonymous", "anotated"):
            path = repo / "tasks" / f"black-box-{code}-{setting}" / "environment"
            build(path, f"ic-atlas-local/{code}-agent-{setting}:20261211")


if __name__ == "__main__":
    main()
