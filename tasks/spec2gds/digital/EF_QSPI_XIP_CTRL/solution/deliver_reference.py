"""Install the packaged reference design and verify the delivered ODB."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile


REFERENCE_MANIFEST_SHA256 = "25bdbd691762355ad49c165477111fbbb8fb441689883619f7dc627acc4f20e4"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_relative(name):
    path = PurePosixPath(name)
    require(isinstance(name, str) and str(path) == name and not path.is_absolute()
            and ".." not in path.parts and path.parts,
            "invalid private payload path")
    require(path.parts[0] in ("src", "flow", "out") or name == "constraint.sdc",
            "payload outside design deliverables")
    return Path(*path.parts)


def verify(solution):
    manifest_path = solution / "selected_reference_manifest.json"
    require(manifest_path.is_file() and not manifest_path.is_symlink(), "reference manifest unavailable")
    data = manifest_path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == REFERENCE_MANIFEST_SHA256, "reference manifest hash mismatch")
    manifest = json.loads(data)
    require(manifest["schema"] == "ic-atlas.routed-reference.v1", "unknown reference manifest")
    root = solution / "selected_reference"
    require(root.is_dir() and not root.is_symlink(), "private payload missing or symlinked")
    files = manifest["files"]
    flow_present = ("flow/reference_flow.sh" in files if manifest["flow_format"] == "shell"
                    else "flow/flow.tcl" in files and "flow/synth.tcl" in files)
    require(isinstance(files, dict) and "out/6_final.odb" in files
            and "constraint.sdc" in files and flow_present and any(name.startswith("src/") for name in files),
            "private reference lacks required deliverables")
    actual = {}
    for path in root.rglob("*"):
        require(not path.is_symlink(), "private payload contains a symlink")
        if path.is_dir():
            continue
        require(stat.S_ISREG(path.stat().st_mode), "private payload contains a nonregular file")
        actual[path.relative_to(root).as_posix()] = path
    require(set(actual) == set(files), "private payload membership changed")
    # Git checkout applies the user's umask to group and other access.
    stable_mode_bits = ~(stat.S_IRGRP | stat.S_IWGRP | stat.S_IROTH)
    for name, record in files.items():
        path = root / safe_relative(name)
        require(path.stat().st_size == record["bytes"] and sha(path) == record["sha256"],
                "private payload hash mismatch: " + name)
        actual_mode = stat.S_IMODE(path.stat().st_mode)
        require(((actual_mode ^ record["mode"]) & stable_mode_bits) == 0,
                "private payload mode changed: " + name)
    require(files["out/6_final.odb"]["sha256"] == manifest["odb_sha256"], "reference ODB identity differs")
    evidence = manifest["verification"]
    require(evidence["input_odb_sha256"] == manifest["odb_sha256"]
            and all(type(evidence[field]) is int and evidence[field] > 0
                    for field in ("functional_groups_passed", "physical_groups_passed"))
            and type(evidence["worst_effective_loss_mv"]) in (int, float)
            and math.isfinite(evidence["worst_effective_loss_mv"])
            and 0 <= evidence["worst_effective_loss_mv"] <= evidence["limit_mv"] == 54.0,
            "reference verification does not match the delivered design")
    return manifest


def deliver(solution, app):
    manifest = verify(solution)
    require(app.is_dir() and not app.is_symlink(), "delivery directory must already exist")
    require(not app.resolve().is_relative_to(solution.resolve())
            and not solution.resolve().is_relative_to(app.resolve()),
            "delivery destination overlaps private reference")
    for name in ("src", "flow", "out", "constraint.sdc"):
        target = app / name
        archive = app / (".before-selected-reference-" + name)
        require(not (target.exists() or target.is_symlink()) or not (archive.exists() or archive.is_symlink()),
                "existing reference delivery history")
    previous = {}
    with tempfile.TemporaryDirectory(prefix=".reference-delivery-", dir=app) as temporary:
        prepared = Path(temporary)
        for name in sorted(manifest["files"], key=lambda value: (value == "out/6_final.odb", value)):
            record = manifest["files"][name]
            target = prepared / safe_relative(name)
            target.parent.mkdir(parents=True, exist_ok=True)
            # Import timestamps describe this restore; copying the ODB last keeps
            # checkpoint staleness checks consistent with the restored snapshot.
            shutil.copyfile(solution / "selected_reference" / name, target)
            target.chmod(record["mode"])
            require(sha(target) == record["sha256"], "copied reference payload changed")
        for name in ("src", "flow", "out", "constraint.sdc"):
            target = app / name
            if target.exists() or target.is_symlink():
                archive = app / (".before-selected-reference-" + name)
                require(not archive.exists() and not archive.is_symlink(), "existing reference delivery history")
                os.rename(target, archive)
                previous[name] = archive.name
            os.rename(prepared / name, target)
    require(sha(app / "out/6_final.odb") == manifest["odb_sha256"], "delivered reference ODB changed")
    result = {"schema": "ic-atlas.reference-delivery.v1", "task": manifest["task"],
              "odb_sha256": manifest["odb_sha256"], "delivered_files": len(manifest["files"]),
              "payload_manifest_sha256": REFERENCE_MANIFEST_SHA256, "previous_workspace": previous}
    (app / "reference_delivery.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--app-dir", type=Path, default=Path("/app"))
    args = parser.parse_args()
    solution = Path(__file__).resolve().parent
    if args.validate_only:
        manifest = verify(solution)
        print(json.dumps({"task": manifest["task"], "payload_verified": True,
                          "odb_sha256": manifest["odb_sha256"]}))
    else:
        print(json.dumps(deliver(solution, args.app_dir)))


if __name__ == "__main__":
    main()
