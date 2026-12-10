"""Private complete functional phase under the source-pinned host guard.

The structural intake, compiler, event driver and original comparator retain
their own APIs. This file supplies no hardware transformation or scoring rule.
"""
import json
from pathlib import Path
import sys

sys.path.insert(0, '/opt/circuit_verifier')
from netlist_verify import checked, load

CONFIG = Path('/opt/circuit_private/functional-stage.json')
WORK = Path('/logs/verifier')


def main():
    cfg = json.loads(CONFIG.read_text())
    verifier_config = checked(cfg['verifier_config'])
    if sys.argv[1:] == ['--guarded-functional']:
        grader = load(cfg['grader'], '_production_complete_functional')
        code, result = grader.grade('/app/submission', verifier_config,
                                    WORK / 'full-primary')
        print(json.dumps(dict(status=result['status'], functional_score=result['functional_score'])), flush=True)
        return code
    if sys.argv[1:]:
        raise ValueError('unsupported private functional-stage argv')
    guard = load(cfg['runtime_policy'], '_production_whole_functional_guard')
    WORK.mkdir(parents=True, exist_ok=True)
    guard.run([sys.executable, '-I', '-B', str(Path(__file__).resolve()),
               '--guarded-functional'], WORK, WORK / 'functional-whole-stage.log', cfg['limits'])
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
