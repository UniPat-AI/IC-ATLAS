"""Exact authenticated original F3 -> P4 compiler relation for official UDP clones."""
from pathlib import Path
def verify_compile_relation(functional_receipt, power_receipt, functional_view, power_view, validator, *, power_cells, power_driver):
    def fail(s): raise ValueError('official P compile relation: '+s)
    if functional_receipt.get('format') != power_receipt.get('format'): fail('format differs')
    fs=[validator.check_step(s,i)for i,s in enumerate(functional_receipt.get('steps',[functional_receipt]))]
    ps=[validator.check_step(s,i)for i,s in enumerate(power_receipt.get('steps',[power_receipt]))]
    if len(fs)!=1 or len(ps)!=1: fail('single actual compile step required')
    f,p=fs[0],ps[0]
    for key in ('tools','runtime_dependencies','compiler_uid'):
        if f[key]!=p[key]:fail(key+' differs')
    fi,pi=f['inputs'],p['inputs']
    if len(fi)!=3 or len(pi)!=4:fail('exact original3 plus clone1 inputs required')
    if fi[0]['sha256']!=functional_view['sha256'] or pi[0]['sha256']!=power_view['sha256'] or Path(pi[0]['path']).resolve()!=Path(power_view['path']).resolve():fail('accepted F replacement differs')
    if fi[1]['sha256']!=pi[1]['sha256']:fail('original model differs')
    if pi[2]['sha256']!=power_driver['sha256'] or Path(pi[2]['path']).resolve()!=Path(power_driver['path']).resolve():fail('independently regenerated P startup driver differs')
    if pi[3]['sha256']!=power_cells['sha256'] or Path(pi[3]['path']).resolve()!=Path(power_cells['path']).resolve():fail('clone source differs')
    def argv(step,inputs,extra):
        a=list(step['argv'])
        if a.count('-o')!=1:fail('exact output option required')
        oi=a.index('-o')+1
        if oi>=len(a):fail('output missing')
        for r in inputs:
            if a.count(r['argv_path'])!=1:fail('missing or duplicate source argument')
        if extra:
            if a[-1]!=inputs[3]['argv_path']:fail('clone must be the sole appended input')
            a.pop()
        for i,r in enumerate(inputs[:3]):a[a.index(r['argv_path'])]='<source:'+str(i)+'>'
        a[oi]='<output>'
        return a
    if argv(f,fi,False)!=argv(p,pi,True):fail('options/root/source order differs')
    for key in ('official_functional_profile','official_model_authority_sha256'):
        if functional_receipt.get(key)!=power_receipt.get(key):fail('official authority differs')
    return {'qualified':True,'original_source_count':3,'extra_clone_sources':1,'same_tools_uid_profile_flags_root_and_original_model':True,'only_startup_driver_replaced':True}
