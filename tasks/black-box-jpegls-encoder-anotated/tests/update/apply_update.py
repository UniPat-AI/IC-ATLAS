import json
from pathlib import Path
import shutil
import subprocess

here = Path(__file__).resolve().parent
for name in json.loads((here/'remove.json').read_text()):
    path = Path('/') / name
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)
subprocess.run(['tar', '--numeric-owner', '-xpf', str(here/'files.tar'), '-C', '/'], check=True)
