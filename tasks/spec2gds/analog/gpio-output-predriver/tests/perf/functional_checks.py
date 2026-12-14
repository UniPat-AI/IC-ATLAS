"""Common functional predicates, independent of score axes and policy."""
import math
from pathlib import Path


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def declared_gates():
    result = []
    for raw in Path(__file__).with_name('functional_gates.txt').read_text().splitlines():
        row = raw.split('#', 1)[0].split()
        if not row:
            continue
        if row[0] != 'gate' or not (len(row) == 3 and row[2] == 'positive' or len(row) == 5 and row[2] == 'range'):
            raise ValueError('Malformed canonical GPIO gate')
        result.append((row[1], row[2], [float(x) for x in row[3:]]))
    if len(result) != 1249 or len({r[0] for r in result}) != len(result):
        raise ValueError('Canonical GPIO gate set is incomplete or ambiguous')
    return result


def require_gate_contract(gates):
    if gates != declared_gates():
        raise ValueError('Score adapter GPIO gates differ from the canonical functional contract')


def check_gates(vals, gates):
    ok, report = True, []
    for key, kind, nums in gates:
        value = vals.get(key)
        if not finite(value):
            good = False
        elif kind == 'range':
            good = nums[0] <= value <= nums[1]
        elif kind == 'abs':
            good = abs(value - nums[0]) <= nums[1]
        elif kind == 'positive':
            good = value > 0
        else:
            good = abs(value / nums[0] - 1) <= nums[1]
        ok = ok and good
        report.append(f'function {key}: {value!r}, {kind} {nums} -> {"pass" if good else "FAIL"}')
    return ok, report
