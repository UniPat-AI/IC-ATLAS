"""Install checksummed Volare release assets without a GitHub API request."""

import hashlib
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import tarfile
import tempfile

import zstandard
from volare.manage import enable


VERSION = "c6d73a35f524070e85faff4a6a9eef49553ebc2b"
ROOT = Path("/root/.volare")
LIBRARIES = ("sky130_fd_pr", "sky130_fd_sc_hd", "sky130_fd_sc_hvl")
ASSETS = {
    "common.tar.zst": "8a7f06212c6d9fa5a1da6145f559f48a903434a5c5b6cd5352363700b6cadb94",
    "sky130_fd_pr.tar.zst": "dcb49c7450dfb55c91ce315d258563895df1ed75d4a9090064aade8290030a87",
    "sky130_fd_sc_hd.tar.zst": "d99597664379c9b73176858b19c47cb5dc217d478124ae0d64c9bf1145cb3e4a",
    "sky130_fd_sc_hvl.tar.zst": "f32ef88df30e0de61d67a2e5f76eaa80160f09fb5528aba4d8e7291384cde993",
}
BASE_URL = f"https://github.com/chipfoundry/volare/releases/download/sky130-{VERSION}"


def install():
    destination = ROOT / "volare" / "sky130" / "versions" / VERSION
    destination.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="pdk-download-") as scratch:
        for name, expected in ASSETS.items():
            archive = Path(scratch) / name
            subprocess.run([
                "curl", "--fail", "--location", "--silent", "--show-error",
                "--retry", "2", "--connect-timeout", "30", "--max-time", "600",
                f"{BASE_URL}/{name}", "--output", str(archive),
            ], check=True)
            digest = hashlib.sha256()
            with archive.open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise RuntimeError(f"PDK archive checksum mismatch: {name}")
            print(f"Verified {name}: {expected}", flush=True)
            with zstandard.open(archive, "rb") as stream:
                with tarfile.open(fileobj=stream, mode="r|") as members:
                    for member in members:
                        path = PurePosixPath(member.name)
                        if (path.is_absolute() or ".." in path.parts or
                                not path.parts or path.parts[0] not in ("sky130A", "sky130B")):
                            raise RuntimeError(f"Unexpected PDK archive path: {member.name}")
                        if member.isdir():
                            continue
                        if not member.isfile():
                            raise RuntimeError(f"Unexpected PDK archive entry: {member.name}")
                        target = destination.joinpath(*path.parts)
                        target.parent.mkdir(parents=True, exist_ok=True)
                        with members.extractfile(member) as source, target.open("xb") as output:
                            shutil.copyfileobj(source, output)
            archive.unlink()
    for variant in ("sky130A", "sky130B"):
        source = destination / variant / "SOURCES"
        if source.parent.is_dir() and not source.exists():
            source.write_text(f"open_pdks {VERSION}\n")
    enable(str(ROOT), "sky130", VERSION, include_libraries=LIBRARIES)


if __name__ == "__main__":
    install()
