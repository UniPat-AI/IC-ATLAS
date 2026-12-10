"""Copy hash-checked private boundary traces for the public replay gate."""
import hashlib
import json
from pathlib import Path
import shutil
import sys

private, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
corpus = json.loads((private / 'full-corpus.json').read_text())
cases = corpus['cases']
names = [case['name'] for case in cases]
if not names or len(set(names)) != len(names):
    raise ValueError('invalid private case identity set')
(out / 'stimulus').mkdir(parents=True)
(out / 'expected').mkdir()
for case in cases:
    name = case['name']
    if Path(name).name != name or name in ('.', '..'):
        raise ValueError('unsafe private case identity')
    for field, kind in (('input', 'stimulus'), ('expected', 'expected')):
        source = private / case[field]
        if source.is_symlink() or not source.resolve(strict=True).is_relative_to(private):
            raise ValueError('private trace outside corpus')
        if hashlib.sha256(source.read_bytes()).hexdigest() != case[field + '_sha256']:
            raise ValueError('private trace identity changed')
        shutil.copyfile(source, out / kind / name)
print(json.dumps({'cases': len(cases)}))
