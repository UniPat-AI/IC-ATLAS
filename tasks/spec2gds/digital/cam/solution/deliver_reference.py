"""Deliver the private, hash-bound reference; never an agent capability."""

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile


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
    manifest = json.loads((solution / "selected_reference_manifest.json").read_bytes())
    require(manifest["schema"] == "ic-atlas.private-selected-reference.v1", "unknown payload schema")
    root = solution / "selected_reference"
    require(root.is_dir() and not root.is_symlink(), "private payload missing or symlinked")
    files = manifest["files"]
    flow_present = ("flow/reference_flow.sh" in files if manifest.get("reference_kind") == "retained_existing_baseline"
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
    return manifest


def require_approved(manifest):
    admission = manifest["admission"]
    audit = admission["candidate_audit"]
    require(audit["approved_before_ir"] is True and audit["selected_odb_sha256"] == manifest["odb_sha256"],
            "reference candidate audit unavailable")
    require(manifest["status"] in ("CANDIDATE_STAGED_PENDING_IR", "QUALIFIED_SELECTED_REFERENCE"),
            "unknown reference admission status")
    # A staged private control must be runnable to obtain its native qualification.
    if manifest["status"] == "CANDIDATE_STAGED_PENDING_IR":
        return
    ir = admission["ir"]
    require(ir["passed"] is True and ir["odb_sha256"] == manifest["odb_sha256"]
            and ir["threshold_mv"] == 54 and len(ir["policy_sha256"]) == 64
            and len(ir["result_sha256"]) == 64, "reference IR admission unavailable")
    native = admission["current_native"]
    require(native["passed"] is True and native["input_odb_sha256"] == manifest["odb_sha256"]
            and native["ir_policy_sha256"] == ir["policy_sha256"]
            and len(native["qualification_sha256"]) == 64,
            "reference current native qualification unavailable")


def deliver(solution, app):
    manifest = verify(solution)
    require_approved(manifest)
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
    result = {"schema": "ic-atlas.private-reference-delivery.v1", "task": manifest["task"],
              "odb_sha256": manifest["odb_sha256"], "payload_manifest_sha256": sha(solution / "selected_reference_manifest.json"),
              "delivered_files": len(manifest["files"]), "previous_workspace": previous,
              "new_synthesis": False, "new_place_and_route": False,
              "runtime_timestamps": "payload restored in full; ODB copied last",
              "packaged_admission_status": manifest["status"],
              "hidden_qualification_in_this_run": "pending", "otq_score": None}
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
                          "status": manifest["status"], "odb_sha256": manifest["odb_sha256"]}))
    else:
        print(json.dumps(deliver(solution, args.app_dir)))


if __name__ == "__main__":
    main()
