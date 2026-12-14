"""Copy the exact complete public input/verified-netlist gold into gate exports."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import gzip
import sys


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def rows(path, width):
    count = 0
    with Path(path).open('rb') as stream:
        for line in stream:
            if (len(line) != width + 1 or line[-1:] != b'\n' or
                    set(line[:-1]) - set(b'01xz')):
                raise RuntimeError('invalid complete row in trusted private corpus')
            count += 1
    return count


def main():
    private, output = Path(sys.argv[1]), Path(sys.argv[2])
    runtime = Path(sys.argv[3]) if len(sys.argv) > 3 else Path('/opt/chip')
    settings = json.loads((private / 'functional-settings.json').read_text())
    registry = json.loads((runtime / 'functional_registry/functional-workload-evidence.json').read_text())
    cases, expected = settings['cases'], registry['expected_case_ids']
    if (registry.get('oracle_origin') != 'verified_oracle_netlist' or
            [case['name'] for case in cases] != expected or
            len(expected) != len(set(expected)) or len(expected) < 101):
        raise RuntimeError('complete current verified-netlist corpus required')
    facts = {case['functional_case_id']: case for case in registry['cases']}
    if set(facts) != set(expected):
        raise RuntimeError('current verified-netlist registry is incomplete')
    (output / 'stimulus').mkdir(parents=True)
    (output / 'expected').mkdir()
    for case in cases:
        name = case['name']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+', name):
            raise RuntimeError('invalid private corpus identity')
        fact = facts[name]
        stimulus, gold = Path(case['stimulus']['path']), Path(case['gold']['path'])
        if (sha(stimulus) != case['stimulus']['sha256'] or
                sha(stimulus) != fact['raw_stimulus_sha256'] or
                sha(gold) != case['gold']['sha256'] or
                sha(gold) != fact['oracle_gold_sha256'] or
                rows(stimulus, 2035) != case['samples'] or
                rows(gold, 1914) != case['samples'] or
                case['samples'] != fact['samples']):
            raise RuntimeError('trusted current corpus identity or completeness changed')
        shutil.copyfile(stimulus, output / 'stimulus' / name)
        with (gzip.open(gold,'rb') if gold.suffix=='.gz' else gold.open('rb')) as source, (output/'expected'/name).open('wb') as target:
            shutil.copyfileobj(source,target)


if __name__ == '__main__':
    main()
