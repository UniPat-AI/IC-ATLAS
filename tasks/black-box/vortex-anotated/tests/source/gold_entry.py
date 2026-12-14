"""Unchanged outer entry and original numerical core, with two explicit guards.

The ordinary163 report and current gold stay on the original API. A separate
five-child P portfolio binds only power validation and numerical PPA inputs.
"""
import argparse
import hashlib
import importlib.util
from pathlib import Path
import sys
import types

import gold_production as gold
import baseline_rebind as rebind


class Reader:
    def __init__(self):self.visited={}
    def path(self,ref,expected=None):
        path=rebind._path(ref)
        if expected is not None:gold.require(ref['sha256']==expected,'exact warm dependency differs')
        digest=ref['sha256']
        gold.require(path not in self.visited or self.visited[path]==digest,'warm file has conflicting identities')
        self.visited[path]=digest
        return path
    def doc(self,ref):return gold._json(self.path(ref))
    def finish(self):
        for path,digest in self.visited.items():gold.require(gold.sha(path)==digest,'warm dependency changed during grading')


def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m


def run(settings_path,config_path,*,log_root=Path('/logs/verifier')):
    settings=gold._json(Path(settings_path).resolve())
    gold.require(settings.get('format')=='chip-verified-oracle-real-warm-entry-settings-v1',
                 'explicit cold-F and P-warm entry settings required')
    entry_ref,core_ref=settings['entry'],settings['scorer']
    entry_path=rebind._path(entry_ref);rebind._path(core_ref)
    gold.require(entry_ref['sha256']=='cd9878c76ab5148c4d4ec0be3e5e64d3e7e9a897fabaab124e887ea66ddbf893',
                 'original unchanged163 outer entry required')
    kwargs=dict(settings['producer_guard']);kwargs.pop('output',None)
    check=gold.validate_current(**kwargs)
    bindings=settings['power_warm'];reader=Reader()
    factory=load(reader.path(bindings['entry_api']),'_exact_coldF_realwarmP_entry_api')
    api=factory.entry_api(rebind,core_ref,check,reader,
        cold_registry_ref=bindings['original_F_registry'],warm_guard_ref=bindings['guard_module'],
        warm_manifest_ref=bindings['target_manifest'],power_registry_ref=bindings['validation_registry'])
    injected=types.ModuleType('ppa_scoring');injected.__dict__.update(vars(api))
    injected.__name__='ppa_scoring';injected.__file__=str(rebind._path(core_ref))
    previous=sys.modules.get('ppa_scoring');sys.modules['ppa_scoring']=injected
    sys.path.insert(0,str(entry_path.parent))
    try:
        outer=load(entry_path,'_unchanged_F163_outer_with_realwarmP_binding')
        from cycle_weighting import install
        install(outer)
        return outer.main(config_path,log_root=Path(log_root))
    finally:
        reader.finish();sys.path.remove(str(entry_path.parent))
        if previous is None:sys.modules.pop('ppa_scoring',None)
        else:sys.modules['ppa_scoring']=previous


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--settings',required=True)
    p.add_argument('--config',required=True);p.add_argument('--log-root',default='/logs/verifier')
    a=p.parse_args();raise SystemExit(run(a.settings,a.config,log_root=Path(a.log_root)))
