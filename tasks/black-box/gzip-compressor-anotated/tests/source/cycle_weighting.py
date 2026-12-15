"""Private cycle-weighted aggregation; never changes per-case verdicts or PPA."""
import hashlib
import json
import math
from pathlib import Path


def aggregate(result, config, policy):
    ids=config['case_ids']; rows=policy['cases']
    if policy['format']!='chip-cycle-weighted-functional-v1':
        raise ValueError('unknown cycle weighting policy')
    weights={c['id']:c for c in rows}
    if len(weights)!=len(rows) or set(weights)!=set(ids):
        raise ValueError('cycle weights differ from complete fixed case set')
    if any(type(c['cycles']) is not int or c['cycles']<=0 for c in rows):
        raise ValueError('invalid fixed cycle count')
    total=sum(c['cycles'] for c in rows)
    if total!=policy['total_cycles']:raise ValueError('cycle denominator mismatch')
    cases=result.get('cases'); nk=config.get('case_name_key','name');pk=config.get('case_pass_key','passed')
    if cases is None and result.get('status') in {'candidate_failure','candidate_rejected','candidate_resource_excess'}:
        cases=[{nk:n,pk:False} for n in ids]
    if type(cases)is not list or len(cases)!=len(ids):raise ValueError('incomplete case results')
    names=[c.get(nk)for c in cases]
    if len(set(names))!=len(names)or set(names)!=set(ids):raise ValueError('duplicate/missing case result')
    passed=0;good=0
    for c in cases:
        if type(c.get(pk))is not bool:raise ValueError('nonboolean verdict')
        expected=weights[c[nk]].get('canonical_stimulus_sha256')
        if expected is not None and 'canonical_stimulus_sha256'in c and c['canonical_stimulus_sha256']!=expected:
            raise ValueError('weight bound to a different stimulus')
        if c[pk]:passed+=weights[c[nk]]['cycles'];good+=1
    score=passed/total
    # Missing a short case must never unlock PPA through float rounding.
    if good!=len(ids)and score==1:score=math.nextafter(1.,0.)
    return {'format':policy['format'],'score':score,'passed_cycles':passed,
            'total_cycles':total,'passed_cases':good,'total_cases':len(ids),
            'all_cases_passed':good==len(ids),'unweighted_fraction':good/len(ids)}


def install(outer, policy_path='/tests/cycle_weights.json'):
    path=Path(policy_path);raw=path.read_bytes();policy=json.loads(raw)
    original=outer.evaluate
    save_original=getattr(outer,"save_entry_audit",None)
    audit_original=outer._audit
    latest={}
    def evaluate(result,config):
        unweighted=original(result,config)  # keep all original validation/error handling
        audit=aggregate(result,config,policy)
        if abs(unweighted-audit['unweighted_fraction'])>1e-6:
            raise ValueError('backend and case verdicts disagree')
        audit['policy_sha256']=hashlib.sha256(raw).hexdigest()
        summary = dict(functional_score=audit['score'], passed=audit['passed_cases'], total=audit['total_cases'])
        Path('/logs/verifier/functional-summary.json').write_text(json.dumps(summary, allow_nan=False))
        latest.clear();latest.update(audit)
        return audit['score']
    def save(path,record,*args,**kwargs):
        if latest:record['functional_weighting']=dict(latest)
        return save_original(path,record,*args,**kwargs)
    def audit(record,inputs):
        if latest:record['functional_weighting']=dict(latest)
        return audit_original(record,inputs)
    outer.evaluate=evaluate;outer._audit=audit
    if save_original is not None:outer.save_entry_audit=save
