#!/usr/bin/env python3
"""Read-only hash proof of physical graph and declared FF initial state.

Only object names and generated JSON bit IDs are normalized. Port directions,
all cell types/parameters and every physical pin connection remain in the hash.
No synthesis, simulator, hidden stimulus or expected value is invoked.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from mapped_init import declared_states,sequential_types,SUPPORTED_FF,SUPPORTED_LATCH


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def proof(spec, work, role):
    original=json.loads(Path(spec['mapped_json'][role]).read_text())['modules']['dut']
    prepared=work/('prepare-'+role)
    actual=json.loads((prepared/'roundtrip.json').read_text())['modules']['dut']
    reverse={}
    for name,net in actual['netnames'].items():
        if re.fullmatch('n_[0-9]+',name):
            bit=net['bits'][0]
            if isinstance(bit,int):
                value=int(name[2:])
                if bit in reverse and reverse[bit]!=value:raise ValueError('distinct original bits aliased')
                reverse[bit]=value
    for name,port in actual['ports'].items():
        for new,old in zip(port['bits'],original['ports'][name]['bits']):
            if isinstance(new,int):
                if new in reverse and reverse[new]!=old:raise ValueError('port aliases distinct source bits')
                reverse[new]=old
    def bit(value):return reverse[value] if isinstance(value,int) else value
    before={'ports':{},'cells':{}}
    after={'ports':{},'cells':{}}
    for name,port in original['ports'].items():
        before['ports'][name]={'direction':port['direction'],'bits':port['bits']}
    for name,port in actual['ports'].items():
        after['ports'][name]={'direction':port['direction'],'bits':[bit(v) for v in port['bits']]}
    expected_init=declared_states(original,sequential_types(Path(spec['liberty']).read_text()))
    for index,(name,cell) in enumerate(sorted(original['cells'].items())):
        key='c_'+str(index)
        before['cells'][key]={'type':cell['type'],'parameters':cell.get('parameters',{}),'connections':cell['connections']}
    for name,cell in actual['cells'].items():
        after['cells'][name]={'type':cell['type'],'parameters':cell.get('parameters',{}),'connections':{p:[bit(b) for b in bs] for p,bs in cell['connections'].items()}}
    applied=dict.fromkeys(expected_init,'x')
    for line in (prepared/'own-init.vh').read_text().splitlines():
        if not line:continue
        m=re.fullmatch(r"defparam u\.(c_[0-9]+)\._POWER_INIT_Q = 1'b([01]);",line)
        if not m or m[1] not in applied or applied[m[1]]!='x':raise ValueError('unsupported/duplicate initialization sidecar')
        applied[m[1]]=m[2]
    value={'physical_graph_sha256_before':digest(before),'physical_graph_sha256_after':digest(after),'logical_ff_init_sha256_before':digest(expected_init),'logical_ff_init_sha256_after':digest(applied),'mapped_cell_count':len(before['cells']),'ff_count':len(expected_init),'preserved_unknown_initial_ff_count':sum(x=='x' for x in expected_init.values()),'normalization':'Physical object names and re-read bit IDs only; initial attributes are independently hashed as declared Q-state.'}
    value['physical_graph_equal']=before==after
    value['logical_initial_state_equal']=expected_init==applied
    value.update(stateful_cell_count=len(expected_init),latch_count=sum(c['type'] in SUPPORTED_LATCH for c in original['cells'].values()),logical_stateful_init_sha256_before=digest(expected_init),logical_stateful_init_sha256_after=digest(applied),preserved_unknown_initial_stateful_count=sum(x=='x' for x in expected_init.values()))
    value['ff_count']=sum(c['type'] in SUPPORTED_FF for c in original['cells'].values())
    ff_keys={'c_'+str(i) for i,(_,cell) in enumerate(sorted(original['cells'].items())) if cell['type'] in SUPPORTED_FF}
    value['logical_ff_init_sha256_before']=digest({k:v for k,v in expected_init.items() if k in ff_keys})
    value['logical_ff_init_sha256_after']=digest({k:v for k,v in applied.items() if k in ff_keys})
    value['preserved_unknown_initial_ff_count']=sum(expected_init[k]=='x' for k in ff_keys)
    if not value['physical_graph_equal'] or not value['logical_initial_state_equal']:raise ValueError('graph or declared initial state differs')
    return value


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--spec',required=True);p.add_argument('--work',required=True);p.add_argument('--output',required=True);a=p.parse_args();spec=json.loads(Path(a.spec).read_text());result={'format':'chip-mapped-graph-init-hash-proof-v1','roles':{role:proof(spec,Path(a.work),role) for role in ('oracle','agent')}};Path(a.output).write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');print(json.dumps(result))
