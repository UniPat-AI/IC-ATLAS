"""Private qualification of values at the unchanged native sample points."""
from functools import lru_cache
NAMES = ['output10', 'output19', 'output2', 'output21', 'output0', 'output9', 'output3', 'output7', 'output23', 'output15', 'output13', 'output11', 'output5', 'output8', 'output18', 'output12', 'output20', 'output6', 'output1', 'output16', 'output22', 'output4', 'output17', 'output14']
WIDTHS = [1, 1, 1, 2, 4, 1, 1, 32, 2, 4, 1, 15, 3, 1, 1, 1, 1, 1, 1, 1, 32, 1, 4, 1]
GROUPS = [(2, (3, 4)), (6, (7, 8, 9, 10)), (21, (20, 22))]
@lru_cache(maxsize=4096)
def qualify_row(row):
    binary=isinstance(row,bytes)
    fields=row.split()
    if len(fields)!=len(WIDTHS):raise ValueError('invalid native output field count')
    zero=b'0' if binary else '0';unknown=b'x' if binary else 'x'
    for qualifier, data in GROUPS:
        if fields[qualifier]==zero:
            for index in data:fields[index]=unknown*WIDTHS[index]
    return (b' ' if binary else ' ').join(fields)+(b'\n' if binary else '\n')
def qualify_outputs(outputs):
    result=dict(outputs)
    for qualifier,data in GROUPS:
        if result[NAMES[qualifier]] in (0,'0'):
            for index in data:result[NAMES[index]]='x'*WIDTHS[index]
    return result
