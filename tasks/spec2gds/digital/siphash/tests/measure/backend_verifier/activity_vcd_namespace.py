"""Preserve VCD activity while escaping literal scope dividers for OpenSTA."""
from collections import Counter
import argparse
import hashlib
import io
import json
from pathlib import Path

from vcd.reader import TokenKind, tokenize

from activity_validation import ActivityError, SCOPE_LINE, _IcarusScopeStream


def prepare_namespace(source, destination):
    source, destination = Path(source), Path(destination)
    if source.resolve() == destination.resolve():
        raise ActivityError("VCD namespace transport requires a separate output")
    before = source.stat()
    scopes, edits = [], []
    with source.open("rb") as stream:
        while True:
            offset = stream.tell()
            line = stream.readline(1024 * 1024 + 1)
            if not line or len(line) > 1024 * 1024:
                raise ActivityError("incomplete or oversized normalized VCD header")
            match = SCOPE_LINE.fullmatch(line)
            if match:
                name = match[2].decode("ascii")
                scopes.append(name)
                if "/" in name:
                    transported = name.replace("\\", "\\\\").replace("/", "\\/")
                    replacement = match[1] + transported.encode("ascii") + match[3]
                    edits.append((offset, len(line), replacement, name, transported))
            if line.strip() == b"$enddefinitions $end":
                break
    if not edits:
        return {"schema_version": 1, "vcd_path": str(source), "scope_renames": [],
                "activity_bytes_unchanged": True}

    parsed_scopes = []
    with source.open("rb") as stream:
        for token in tokenize(io.BufferedReader(_IcarusScopeStream(stream))):
            if token.kind == TokenKind.SCOPE:
                parsed_scopes.append(token.scope.ident)
            elif token.kind == TokenKind.ENDDEFINITIONS:
                break
    if parsed_scopes != scopes:
        raise ActivityError("VCD header scope transport disagrees with the parsed hierarchy")
    source_hash, target_hash = hashlib.sha256(), hashlib.sha256()
    with source.open("rb") as stream, destination.open("xb") as target:
        def copy_until(limit=None):
            while limit is None or stream.tell() < limit:
                count = 1024 * 1024 if limit is None else min(1024 * 1024, limit - stream.tell())
                block = stream.read(count)
                if not block:
                    if limit is not None:
                        raise ActivityError("VCD changed during scope transport")
                    break
                source_hash.update(block)
                target_hash.update(block)
                target.write(block)

        for offset, length, replacement, _, _ in edits:
            copy_until(offset)
            original = stream.read(length)
            if len(original) != length:
                raise ActivityError("VCD changed during scope transport")
            source_hash.update(original)
            target_hash.update(replacement)
            target.write(replacement)
        copy_until()
    after = source.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
            after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns):
        raise ActivityError("VCD changed during scope transport")
    counts = Counter((old, new) for _, _, _, old, new in edits)
    return {"schema_version": 1, "vcd_path": str(destination),
            "source_sha256": source_hash.hexdigest(), "transport_sha256": target_hash.hexdigest(),
            "scope_renames": [{"original": old, "opensta": new, "occurrences": count}
                              for (old, new), count in sorted(counts.items())],
            "activity_bytes_unchanged": True}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--report", required=True)
    args = parser.parse_args()
    result = prepare_namespace(args.input, args.output)
    Path(args.report).write_text(json.dumps(result, indent=2) + "\n")
    print(result["vcd_path"])


if __name__ == "__main__":
    main()
