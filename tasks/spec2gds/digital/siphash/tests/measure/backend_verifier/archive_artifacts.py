#!/usr/bin/env python3
"""Preserve complete verifier workspaces after scoring, including failed runs."""

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import time


GZIP_MIN_BYTES = 2 * 1024 * 1024
KEEP_RAW = {"result.json", "connectivity.json", "trusted_odb.json", "functional.exit"}
COMPRESSED_SUFFIXES = {".gz", ".zip", ".xz", ".bz2", ".zst", ".png", ".webp"}
EXPECTED_ARTIFACTS = {
    "inputs/design.odb": "inputs",
    "inputs/measure.sdc": "inputs",
    "inputs/profile.json": "inputs",
    "bundle/verify.py": "inputs",
    "geometry.json": "geometry_export",
    "power/reference.cdl": "power",
    "lvs/result.json": "lvs",
    "lvs/comparison.lvsdb": "lvs",
    "lvs/extracted.cir": "lvs",
    "lvs/reference.cdl": "lvs",
    "lvs/native_readback.json": "lvs",
    "lvs/port_binding.json": "lvs",
    "lvs/device.lylvs": "lvs",
    "lvs/read_native.py": "lvs",
}


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def report_summary(source):
    try:
        with (source / "result.json").open() as stream:
            report = json.load(stream)
        stages = {}
        for name, stage in report.get("stages", {}).items():
            execution = stage.get("execution", {})
            stages[name] = {key: stage[key] for key in ("complete", "passed", "error", "reasons") if key in stage}
            stages[name]["execution"] = {key: execution[key] for key in
                                         ("returncode", "timed_out", "elapsed_s") if key in execution}
        return {"complete": report.get("complete"), "passed": report.get("passed"),
                "errors": report.get("errors", []), "stages": stages,
                "corners": [corner["name"] for corner in report.get("effective_profile", {}).get("corners", [])]}
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        return {"report_error": str(error), "stages": {}, "corners": []}


def copy_artifact(source, destination, relative, source_names, gzip_min_bytes):
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    temporary = None
    try:
        with os.fdopen(descriptor, "rb") as incoming:
            before = os.fstat(incoming.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise ValueError("source is not a regular file")
            compressed = (before.st_size > gzip_min_bytes and source.name not in KEEP_RAW
                          and source.suffix not in COMPRESSED_SUFFIXES and source.suffix != ".log"
                          and relative + ".gz" not in source_names)
            stored_as = relative + (".gz" if compressed else "")
            if compressed:
                destination = destination.with_name(destination.name + ".gz")
            raw_hash = hashlib.sha256()
            with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".archive-", delete=False) as raw:
                temporary = Path(raw.name)
                if compressed:
                    outgoing = gzip.GzipFile(fileobj=raw, mode="wb", filename="", mtime=0, compresslevel=6)
                else:
                    outgoing = raw
                try:
                    for chunk in iter(lambda: incoming.read(1 << 20), b""):
                        raw_hash.update(chunk)
                        outgoing.write(chunk)
                finally:
                    if compressed:
                        outgoing.close()
            after = os.fstat(incoming.fileno())
            identity = lambda value: (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
            if identity(before) != identity(after):
                raise ValueError("source changed while being archived")
        temporary.chmod(0o644)
        os.replace(temporary, destination)
        temporary = None
        return {"path": relative, "stored_as": stored_as, "bytes": before.st_size,
                "sha256": raw_hash.hexdigest(), "mode": stat.S_IMODE(before.st_mode),
                "mtime_ns": before.st_mtime_ns, "stored_bytes": destination.stat().st_size,
                "stored_sha256": sha256_file(destination), "compression": "gzip" if compressed else "none"}
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def archive_run(source, destination, gzip_min_bytes):
    result = {"name": source.name, "source_dir": str(source), "capture_complete": False,
              "files": [], "directories": [], "errors": [], "skipped": [], "missing_artifacts": []}
    if source.is_symlink() or not source.is_dir():
        result["errors"].append({"path": ".", "reason": "source directory missing or symlinked"})
        return result
    destination.mkdir()
    files = []
    occupied_names = set()

    def walk_error(error):
        result["errors"].append({"path": str(error.filename), "reason": str(error)})

    for root, directories, names in os.walk(source, followlinks=False, onerror=walk_error):
        relative_root = Path(root).relative_to(source)
        (destination / relative_root).mkdir(parents=True, exist_ok=True)
        if relative_root != Path("."):
            result["directories"].append(relative_root.as_posix())
        occupied_names.update((relative_root / name).as_posix() for name in directories + names)
        for name in sorted(directories):
            path = Path(root) / name
            if path.is_symlink():
                result["skipped"].append({"path": str(path.relative_to(source)), "reason": "symlink directory"})
        directories[:] = sorted(name for name in directories if not (Path(root) / name).is_symlink())
        for name in sorted(names):
            path = Path(root) / name
            relative = path.relative_to(source).as_posix()
            if path.is_symlink() or not path.is_file():
                result["skipped"].append({"path": relative, "reason": "symlink or non-regular file"})
            else:
                files.append((relative, path))
    source_names = {relative for relative, _ in files}
    for relative, path in sorted(files):
        try:
            result["files"].append(copy_artifact(path, destination / relative, relative, occupied_names, gzip_min_bytes))
        except (OSError, ValueError) as error:
            result["errors"].append({"path": relative, "reason": str(error)})

                                                                        
    result["verification"] = report_summary(destination)
    expected = dict(EXPECTED_ARTIFACTS)
    expected["result.json"] = "result"
    for corner in result["verification"]["corners"]:
        for filename in ("6_final.gds", "6_final.def", "6_final.v", "6_drc.lyrdb"):
            expected[f"corner_{corner}/{filename}"] = "backend_" + corner
    for relative, stage in sorted(expected.items()):
        if relative not in source_names:
            stage_status = result["verification"]["stages"].get(stage)
            if stage_status is None:
                stage_status = {"status": "NOT_RECORDED", "run_errors": result["verification"].get("errors", [])}
                if "report_error" in result["verification"]:
                    stage_status["report_error"] = result["verification"]["report_error"]
            result["missing_artifacts"].append({"path": relative, "stage": stage,
                                                "reason": "absent in verifier workspace at collection",
                                                "stage_status": stage_status})
    result["capture_complete"] = not result["errors"] and not result["skipped"]
    result["file_count"] = len(result["files"])
    result["raw_bytes"] = sum(row["bytes"] for row in result["files"])
    result["stored_bytes"] = sum(row["stored_bytes"] for row in result["files"])
    return result


def archive(source, output, gzip_min_bytes=GZIP_MIN_BYTES):
    source, output = Path(source).absolute(), Path(output).absolute()
    if gzip_min_bytes < 0:
        raise ValueError("gzip threshold must be nonnegative")
    if source.resolve() in (output.resolve(), *output.resolve().parents):
        raise ValueError("archive destination must not be inside the verifier workspace")
    output.mkdir(parents=True, exist_ok=False)
    result = {"schema": "ic_atlas-backend-archive/1", "source_root": str(source),
              "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
              "not_a_scoring_input": True, "gzip_min_bytes": gzip_min_bytes, "runs": [], "errors": []}
    runs = [source / "backend_final"]
    if source.is_symlink() or not source.is_dir():
        result["errors"].append("verifier workspace missing or symlinked")
    else:
        runs.extend(sorted(path for path in source.iterdir() if path.name.startswith("endorse_snap_")))
        for run in runs:
            try:
                result["runs"].append(archive_run(run, output / run.name, gzip_min_bytes))
            except (OSError, ValueError) as error:
                result["runs"].append({"name": run.name, "capture_complete": False,
                                       "errors": [{"path": ".", "reason": str(error)}], "files": []})
    result["capture_complete"] = not result["errors"] and all(run["capture_complete"] for run in result["runs"])
    result["run_count"] = len(result["runs"])
    result["file_count"] = sum(len(run["files"]) for run in result["runs"])
    result["raw_bytes"] = sum(row["bytes"] for run in result["runs"] for row in run["files"])
    result["stored_bytes"] = sum(row["stored_bytes"] for run in result["runs"] for row in run["files"])
    (output / "MANIFEST.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        result = archive(args.source, args.output)
    except (OSError, ValueError) as error:
        print("backend archive: " + str(error), file=sys.stderr)
        return 1
    print("backend archive: %d runs, %d files, capture_complete=%s" %
          (result["run_count"], result["file_count"], result["capture_complete"]))
    return 0 if result["capture_complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
