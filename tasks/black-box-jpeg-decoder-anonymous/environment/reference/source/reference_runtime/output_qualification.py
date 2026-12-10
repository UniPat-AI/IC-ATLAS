"""Private output qualification; callers retain their original sample times.
Two rule kinds, applied to one complete sample: 'known_zero' masks the data fields when the qualifier is a known 0
(an x/z qualifier keeps them); 'enable_one_only' masks the data fields unless the qualifier is exactly 1."""
import json
from pathlib import Path
SPEC=json.loads(Path(__file__).with_name('output-qualification.json').read_text())
ORDER=list(SPEC['outputs']);WIDTHS=SPEC['outputs'];INDEX={n:i for i,n in enumerate(ORDER)}
GROUPS=[(g['when'],INDEX[g['qualifier']],[INDEX[n]for n in g['data']])for g in SPEC['groups']]
def _masks(value,when):
    if when=='known_zero':return value in (0,'0')
    if when=='enable_one_only':return value not in (1,'1')
    raise ValueError('unknown qualification rule')
def qualify_outputs(values):
    if set(values)!=set(ORDER):raise ValueError('complete output snapshot required')
    result=dict(values)
    for g in SPEC['groups']:
        if _masks(values[g['qualifier']],g['when']):
            for n in g['data']:result[n]='x'*WIDTHS[n]
    return result

def qualify_words(words):
    if len(words)!=len(ORDER):raise ValueError('complete output row required')
    result=list(words);masked=0
    for when,q,fields in GROUPS:
        if _masks(words[q],when):
            for i in fields:
                value=result[i];masked+=value.count('0')+value.count('1');result[i]='x'*WIDTHS[ORDER[i]]
    return result,masked
