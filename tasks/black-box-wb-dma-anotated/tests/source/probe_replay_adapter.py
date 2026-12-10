#!/usr/bin/env python3
"""Split authenticated native sample rows into public stimulus and four-state expected rows."""
import json,re,sys
from pathlib import Path
private,out=Path(sys.argv[1]),Path(sys.argv[2]);runtime=Path(sys.argv[3])if len(sys.argv)>3 else Path('/opt/chip')
sys.path.insert(0,str(runtime))
from integrity_trace_io import output_bits,trace_rows
from sim import INPUTS,INTERFACE
suite=json.loads((private/'cases.json').read_text());names=[x['name']for x in suite]
if len(set(names))!=len(names)or not all(re.fullmatch(r'[A-Za-z0-9_.-]+',n)for n in names):raise SystemExit('invalid case IDs')
if len(sys.argv)<=3 and Path('/tests/entry.json').is_file() and json.loads(Path('/tests/entry.json').read_text())['case_ids']!=names:raise SystemExit('graded case IDs differ')
(out/'stimulus').mkdir(parents=True);(out/'expected').mkdir()
for case in suite:
    with(out/'stimulus'/case['name']).open('w')as stimulus,(out/'expected'/case['name']).open('w')as expected:
        for values,fields in trace_rows(private,case['trace'],INTERFACE,input_pins=INPUTS):
            stimulus.write(' '.join(map(str,values))+'\n')
            expected.write(' '.join(output_bits(fields[2*i],fields[2*i+1],w)for i,w in enumerate(INTERFACE['outputs'].values()))+'\n')
print(json.dumps({'cases':len(suite),'rows':sum(c['trace']['cycles']for c in suite)}))
