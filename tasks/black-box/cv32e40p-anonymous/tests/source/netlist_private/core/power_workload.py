#!/usr/bin/env python3
"""Seal/validate private fixed workloads before oracle validation; no EDA or scoring."""
import argparse
import copy
import json
import re
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import HERE,dump,identity,pinned,resolve,scorer,sha


def constraints_object(config):
    if config.get('operating_profiles'):
        return {'operating_profiles':[{'profile_id':p['profile_id'],'constraints':p['constraints']} for p in config['operating_profiles']]}
    return config['constraints']


def configuration_files(base,entry,verify_runtime=True):
    cfg_path=pinned(base,entry['measurement_config']);cfg=json.loads(cfg_path.read_text())
    ad_path=pinned(base,entry.get('ad_config',entry['measurement_config']));ad=json.loads(ad_path.read_text())
    driver=pinned(base,entry['driver'])
    for path,want in entry['driver'].get('dependency_sha256',{}).items():
        if not re.fullmatch('[0-9a-f]{64}',want):raise ValueError('invalid driver dependency SHA')
        if (verify_runtime or not Path(path).is_absolute()) and sha(resolve(base,path))!=want:raise ValueError('driver dependency changed: '+path)
    for key in ('yosys','abc','sta','liberty','simulation_model','timing_engine'):
        if not re.fullmatch('[0-9a-f]{64}',cfg[key]['sha256']):raise ValueError('invalid runtime descriptor SHA')
        if verify_runtime:pinned(cfg_path.parent,cfg[key])
    if verify_runtime and cfg.get('power_base_model'):pinned(cfg_path.parent,cfg['power_base_model'])
    payload=cfg.get('sta_payload',{})
    if not re.fullmatch('[0-9a-f]{64}',payload.get('sha256','')):raise ValueError('independent native STA payload pin required')
    if not any(x.get('sha256')==payload['sha256'] for x in cfg.get('pinned_files',[])):raise ValueError('native STA payload must be sealed in dependencies')
    if verify_runtime:pinned(cfg_path.parent,payload)
    if cfg['liberty']['sha256']!=ad['liberty']['sha256'] or identity(constraints_object(cfg))!=identity(constraints_object(ad)):raise ValueError('power and A/D use different technology/constraints')
    return cfg_path,cfg,ad_path,ad,driver


def context_id(configuration_id,entry,config):
    files=['literal_chunks.py','ppa_scoring.py','typed_graph_bridge.py','common.py','power_engine.py','power_core.py','mapped_init.py','graph_proof.py','prepare_mapped_sim.py','power_workload.py','measure_official.py','existing_replay.py','analyze_existing.py']
    model=config['simulation_model']['sha256'];base=config.get('power_base_model',{}).get('sha256',sha(HERE/'base-cells.v'))
    def content_only(value):
        if isinstance(value,dict):return {k:content_only(v) for k,v in value.items() if k!='path'}
        if isinstance(value,list):return [content_only(v) for v in value]
        return value
    payload={'format':'chip-power-context-v3','configuration_id':configuration_id,'engine_files':{n:sha(HERE/n) for n in files},'tools':{k:config[k]['sha256'] for k in ('yosys','abc','sta','liberty','timing_engine')},'dependencies':[x['sha256'] for x in config.get('pinned_files',[])],'model_sha256':model,'base_model_sha256':base,'constraints_sha256':identity(constraints_object(config)),'driver_sha256':entry['driver']['sha256'],'driver_dependencies':sorted(entry['driver'].get('dependency_sha256',{}).values()),'case_source_metadata':content_only(entry['case_sources']),'init_policy':'declared_known_only_unknown_x','activity_policy':'every_physical_pin_independent_VCD_raw_annotation_actual_native_consumption_v1'}
    return identity(payload)


def functional_inputs(workload,base):
    registry_path=pinned(base,workload['functional_workload_evidence']);registry=json.loads(registry_path.read_text());expected=None
    for entry in workload['configurations'].values():
        source=pinned(base,entry['functional_case_manifest']);raw=json.loads(source.read_text())
        ids=raw.get('case_ids') if isinstance(raw,dict) else None
        if ids is None:
            rows=raw.get('cases',[]) if isinstance(raw,dict) else raw
            ids=[r.get('id',r.get('name')) for r in rows]
        if expected is None:expected=ids
        elif set(expected)!=set(ids):raise ValueError('all configurations must use the same global final F denominator')
    scorer().validate_functional_workload_evidence(registry,expected,workload['configuration_ids'])
    return registry,expected,registry_path


def validate_workload(path,check_files=True):
    path=Path(path).resolve();workload=json.loads(path.read_text());base=path.parent;score=scorer()
    if workload.get('format')!='chip-power-workload-v3':raise ValueError('unsupported workload wrapper')
    ids=workload.get('configuration_ids')
    if not isinstance(ids,list) or not ids or len(set(ids))!=len(ids) or set(ids)!=set(workload.get('configurations',{})):raise ValueError('every fixed configuration requires exactly one plan')
    registry,expected_F,_=functional_inputs(workload,base)
    for cid in ids:
        entry=workload['configurations'][cid];plan=entry['plan'];planned,_=score.validate_power_plan(plan)
        linked=score.validate_power_functional_plan(plan,registry,expected_F,cid)
        if set(planned)!=set(entry['case_sources']):raise ValueError('case sources and complete fixed plan differ')
        if not entry.get('private_rationale'):raise ValueError('private active-mode coverage rationale required')
        cfg_path,cfg,ad_path,ad,driver=configuration_files(base,entry,verify_runtime=check_files)
        if plan['library_sha256']!=cfg['liberty']['sha256'] or plan['constraints_sha256']!=identity(constraints_object(cfg)) or plan['power_context_id']!=context_id(cid,entry,cfg):raise ValueError('plan technology/constraints/context not sealed with this framework')
        for case in plan['cases']:
            source=entry['case_sources'][case['id']]
            if source['sha256']!=case['stimulus_sha256'] or not source.get('scope') or not source.get('format') or type(source.get('full_case_samples')) is not int or source['full_case_samples']<=0:raise ValueError('invalid fixed full-case source')
            if sha(resolve(base,source['path']))!=source['sha256']:raise ValueError('fixed stimulus changed')
            if source.get('functional_stimulus_sha256')!=case['canonical_stimulus_sha256'] or source.get('functional_case_id')!=case['functional_case_id'] or source['full_case_samples']!=linked[case['id']]['samples']:raise ValueError('power input must bind this complete existing functional case input')
            alignment=source.get('alignment_reference',{})
            if alignment.get('kind')!='oracle_reference_defined' or alignment.get('functional_case_id')!=source['functional_case_id']:raise ValueError('alignment must use original oracle reference-defined bits')
            if alignment.get('sha256')!=case['oracle_gold_sha256']:raise ValueError('alignment must use this independently registered oracle gold')
            pinned(base,alignment)
            f_manifest=pinned(base,entry['functional_case_manifest']);raw=json.loads(f_manifest.read_text())
            ids=raw.get('case_ids') if isinstance(raw,dict) else None
            if ids is None:
                rows=raw.get('cases',[]) if isinstance(raw,dict) else raw
                ids=[r.get('id',r.get('name')) for r in rows]
            if source['functional_case_id'] not in ids:raise ValueError('power-only behavior is absent from fixed F denominator')
            if source.get('initialization_prefix'):
                prefix=pinned(base,source['initialization_prefix']);receipt=pinned(base,source['functional_case_binding']);proof=json.loads(receipt.read_text())
                if proof.get('functional_case_id')!=source['functional_case_id'] or proof.get('stimulus_sha256')!=source['sha256'] or proof.get('functional_suite_manifest_sha256')!=sha(f_manifest) or proof.get('reference_gold_sha256')!=alignment['sha256'] or proof.get('probe_replay_passed') is not True:raise ValueError('new prefixed case must be reference-validated, in F and probe-reachable')
    return workload


def seal_workload(path,output):
    path=Path(path).resolve();out=Path(output).resolve()
    if out.exists():raise ValueError('seal output must be a new file')
    if out.parent!=path.parent:raise ValueError('seal beside draft so relative private paths retain identity')
    value=json.loads(path.read_text());base=path.parent;registry,expected_F,_=functional_inputs(value,base)
    trusted,_=scorer().validate_functional_workload_evidence(registry,expected_F,value['configuration_ids'])
    for cid,entry in value['configurations'].items():
        _,cfg,_,_,_=configuration_files(base,entry,verify_runtime=False);plan=entry['plan'];plan.update(configuration_id=cid,functional_workload_sha256=identity(registry),power_context_id=context_id(cid,entry,cfg),library_sha256=cfg['liberty']['sha256'],constraints_sha256=identity(constraints_object(cfg)))
    for cid,entry in value['configurations'].items():
        for case in entry['plan']['cases']:
            source=entry['case_sources'][case['id']];fcase=trusted[source['functional_case_id']]
            case.update(functional_case_id=fcase['functional_case_id'],canonical_stimulus_sha256=fcase['canonical_stimulus_sha256'],oracle_gold_sha256=fcase['oracle_gold_sha256'])
    dump(out,value);validate_workload(out,check_files=False);return value


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['seal','validate']);p.add_argument('--workload',required=True);p.add_argument('--output');p.add_argument('--static',action='store_true');a=p.parse_args()
    value=seal_workload(a.workload,a.output) if a.action=='seal' else validate_workload(a.workload,check_files=not a.static)
    print(json.dumps({'status':'sealed' if a.action=='seal' else 'valid','configuration_ids':value['configuration_ids'],'workload_file_sha256':sha(a.output if a.action=='seal' else a.workload)}))

if __name__=='__main__':main()
