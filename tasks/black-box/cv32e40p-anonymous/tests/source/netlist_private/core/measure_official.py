#!/usr/bin/env python3
"""Private fixed-workload orchestrator. No hidden plan, TB or stimulus is bundled."""
import argparse
import copy
import json
from pathlib import Path
import re
import sys
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parent))
from common import HERE,dump,identity,load,pinned,resolve,run,scorer,sha
import power_workload
import prepare_mapped_sim
import power_engine
import existing_replay


class Unavailable(RuntimeError):pass

def merge_ad_owner(raw,owner,score):
    value=dict(raw)
    value.update({key:owner[key] for key in score.POWER_OWNER_FIELDS})
    value['format']='chip-ppa-metrics-v2'
    return value


def selected_config(config,source):
    value=copy.deepcopy(config)
    profiles=value.pop('operating_profiles',None)
    if profiles:
        wanted=source.get('operating_profile_id')
        if wanted is None and len(profiles)==1:wanted=profiles[0]['profile_id']
        found=[p for p in profiles if p['profile_id']==wanted]
        if len(found)!=1:raise Unavailable('fixed case needs an explicit operating_profile_id')
        value['constraints']=found[0]['constraints']
    return value


def measure_official(args):
    output=Path(args.output).resolve()
    if output==Path(args.ad_metrics).resolve():raise ValueError('augmented metric must not overwrite raw AD bytes')
    if args.functional_score<1:
        result={'format':'chip-ppa-metrics-v2','status':'skipped','power_status':'skipped','power':None,'functional_score':args.functional_score,'reason':'F<1: all P/A/D cost work skipped'};dump(output,result);return result
    if args.functional_score!=1:raise ValueError('functional score must be within [0,1]')
    work=Path(args.work).resolve();work.mkdir(parents=True,exist_ok=False);score=scorer();result={'format':'chip-ppa-metrics-v2','status':'failed','power_status':'failed','power':None,'stage':'post_synthesis','configuration_id':args.configuration_id,'failures':[]}
    try:
        workload_path=Path(args.workload).resolve();workload_sha=sha(workload_path);wrapper=power_workload.validate_workload(workload_path);base=workload_path.parent
        if args.configuration_id not in wrapper['configuration_ids']:raise ValueError('configuration not in complete fixed workload')
        registry,expected_F,registry_path=power_workload.functional_inputs(wrapper,base)
        entry=wrapper['configurations'][args.configuration_id];plan=entry['plan'];planned,plan_sha=score.validate_power_plan(plan)
        cfg_path,cfg,ad_cfg_path,ad_cfg,driver=power_workload.configuration_files(base,entry)
        ad_cfg_path=Path(args.ad_config).resolve() if args.ad_config else ad_cfg_path
        engine_path=Path(args.ad_engine).resolve() if args.ad_engine else pinned(cfg_path.parent,cfg['timing_engine'])
        if sha(ad_cfg_path)!=entry.get('ad_config',entry['measurement_config'])['sha256']:raise ValueError('original AD config differs from fixed descriptor')
        bridge=load(HERE/'typed_graph_bridge.py','power_ad_owner_bridge');owner=bridge.ad_owner(args.ad_metrics,ad_cfg_path,engine_path,args.binding)
        if cfg['timing_engine']['sha256']!=owner['ad_engine_sha256']:raise ValueError('P timing engine must equal this original AD engine')
        original=Path(args.mapped_netlist).resolve();mapped_json=Path(args.mapped_json).resolve()
        if sha(original)!=owner['mapped_netlist_sha256'] or sha(mapped_json)!=owner['mapped_json_sha256']:raise ValueError('power must use this exact own A/D mapped graph')
        if owner['ad_library_sha256']!=plan['library_sha256'] or owner['ad_constraints_sha256']!=plan['constraints_sha256']:raise ValueError('P and AD fixed technology/constraints differ')
        raw=json.loads(Path(args.ad_metrics).read_text());result.update(merge_ad_owner(raw,owner,score));result.update(format='chip-ppa-metrics-v2',power=None,power_status='running',power_unit='W',power_quality='actual_mapped_gate_vcd',power_context_id=plan['power_context_id'],library_sha256=plan['library_sha256'],constraints_sha256=plan['constraints_sha256'],workload_sha256=plan_sha,power_workload_file_sha256=workload_sha,configuration_id=args.configuration_id,failures=[])
        if output==Path(args.ad_metrics).resolve():raise ValueError('augmented metric must not overwrite raw AD bytes')
        ancestors=None
        if getattr(args,'ancestors',None):
            ancestors=existing_replay.open_index(args.ancestors,args.ancestors_sha256,args.role,args.submission_id,args.configuration_id,planned)
            simulation=existing_replay.simulation(ancestors,next(iter(planned)))
            if simulation['model_sha256']!=cfg['simulation_model']['sha256']:raise ValueError('new sealed plan must pin the exact original replay model')
        else:simulation=prepare_mapped_sim.prepare_artifacts(cfg,original,mapped_json,work/'mapped-simulation')
        dump(work/'simulation-binding.json',simulation);(work/'model-cache').mkdir();linked=score.validate_power_functional_plan(plan,registry,expected_F,args.configuration_id);case_rows=[];measurements=[]
        for case in plan['cases']:
            cid=case['id'];source=copy.deepcopy(entry['case_sources'][cid]);directory=work/('case-'+identity(cid)[:16]);directory.mkdir();window_sha,duration=score.window_identity(case['window'])
            try:
                source['path']=str(resolve(base,source['path']))
                alignment=source['alignment_reference'];alignment['path']=str(resolve(base,alignment['path']))
                if sha(source['path'])!=case['stimulus_sha256']:raise ValueError('fixed actual input changed')
                req={'format':'chip-power-replay-request-v3','configuration_id':args.configuration_id,'case_id':cid,'case_source':source,'plan_case':case,'functional_case':linked[cid],'canonical_stimulus_policy_sha256':registry['canonical_stimulus_policy_sha256'],'oracle_comparator_sha256':registry['oracle_comparator_sha256'],'window_sha256':window_sha,'duration_s':duration,'work_dir':str(directory),'cache_dir':str(work/'model-cache'),'measurement_config_path':str(cfg_path),'mapped':{'netlist_path':str(original),'netlist_sha256':owner['mapped_netlist_sha256'],'json_path':str(mapped_json),'json_sha256':owner['mapped_json_sha256']},'simulation':simulation,'owner':owner}
                if ancestors:
                    request_path,replay_path,replay,case_simulation,vcd,output_trace=existing_replay.admit(ancestors,cid,configuration_id=args.configuration_id,case=case,source=source,linked=linked[cid],registry=registry,owner=owner,score=score,work=directory,current_driver_sha=entry['driver']['sha256'])
                    if {k:v for k,v in case_simulation.items() if k.endswith('_sha256')}!={k:v for k,v in simulation.items() if k.endswith('_sha256')}:raise Unavailable('fixed cases differ in own simulation graph/model/init')
                else:
                    request_path=directory/'request.json';replay_path=directory/'replay.json';dump(request_path,req)
                    receipt=run([sys.executable,'-B',str(driver),'--request',str(request_path),'--output',str(replay_path)],directory,directory/'driver.log',cfg['limits']);dump(directory/'driver-receipt.json',receipt)
                    replay=json.loads(replay_path.read_text())
                for key,want in [('format','chip-power-replay-result-v3'),('status','ok'),('configuration_id',args.configuration_id),('case_id',cid),('stimulus_sha256',case['stimulus_sha256']),('canonical_stimulus_sha256',case['canonical_stimulus_sha256']),('canonical_stimulus_policy_sha256',registry['canonical_stimulus_policy_sha256']),('window_sha256',window_sha),('power_netlist_sha256',simulation['power_netlist_sha256']),('compiled_netlist_sha256',simulation['netlist_sha256']),('simulation_model_sha256',simulation['model_sha256']),('init_sidecar_sha256',simulation['init_sidecar_sha256'])]:
                    if replay.get(key)!=want:raise Unavailable('replay binding/status differs: '+key)
                aligned=replay['functional_alignment']
                if aligned.get('cycle_exact') is not True or aligned.get('oracle_defined_bits')!=linked[cid]['oracle_defined_bits'] or aligned.get('comparator_sha256')!=registry['oracle_comparator_sha256'] or aligned.get('full_case_completed') is not True or aligned.get('passed') is not True or aligned.get('samples')!=source['full_case_samples'] or aligned.get('reference_sha256')!=alignment['sha256'] or aligned.get('functional_case_id')!=source['functional_case_id']:raise Unavailable('full mapped replay must actually match original oracle-defined outputs')
                if not ancestors:
                    output_trace=resolve(directory,aligned['output_trace_path'])
                    vcd=resolve(directory,replay['vcd']['path'])
                    if not output_trace.is_relative_to(directory) or not vcd.is_relative_to(directory):raise Unavailable('new replay artifacts escaped the own case directory')
                if sha(output_trace)!=aligned['output_trace_sha256']:raise Unavailable('actual full output trace missing or unbound')
                if vcd.is_symlink() or not vcd.is_file() or vcd.stat().st_nlink!=1 or sha(vcd)!=replay['vcd']['sha256'] or replay['vcd']['scope']!=source['scope']:raise Unavailable('VCD is not an independently produced own replay artifact')
                local_cfg=selected_config(cfg,source);local_cfg['simulation_model']={'path':simulation['model_path'],'sha256':simulation['model_sha256']};dump(directory/'measurement-config.json',local_cfg)
                manifest={'format':'chip-power-test-manifest-v1','case_ids':[cid],'netlist_sha256':simulation['power_netlist_sha256'],'vcd_sha256':sha(vcd),'testcase_manifest_sha256':plan_sha,'stimulus_sha256':case['stimulus_sha256'],'scope':source['scope'],'window_ns':[case['window']['start_tick']*case['window']['time_unit_s']*1e9,case['window']['end_tick']*case['window']['time_unit_s']*1e9],'window_exact':case['window'],'simulation_model_sha256':simulation['model_sha256'],'replay_driver_sha256':entry['driver']['sha256'],'original_ad_mapped_netlist_sha256':owner['mapped_netlist_sha256'],'simulation_netlist_sha256':simulation['netlist_sha256'],'init_sidecar_sha256':simulation['init_sidecar_sha256'],'graph_init_binding_sha256':simulation['binding_sha256'],'driver_request_sha256':sha(request_path),'driver_replay_sha256':sha(replay_path),'ad_metric_sha256':owner['ad_metric_sha256']};dump(directory/'manifest.json',manifest)
                own=SimpleNamespace(config=str(directory/'measurement-config.json'),manifest=str(directory/'manifest.json'),netlist=simulation['power_netlist_path'],vcd=str(vcd),scope=source['scope'],start_ns=manifest['window_ns'][0],end_ns=manifest['window_ns'][1],work=str(directory/'native-power'),output=str(directory/'power.json'))
                measured=power_engine.measure(own,mapped_json,simulation['binding_path'],mode='official_case')
                if measured['status']!='ok':raise Unavailable(measured.get('reason','native own-VCD power unavailable'))
                row={'id':cid,'energy_j':measured['power']['total_w']*duration,'duration_s':duration,'vcd_sha256':sha(vcd),'measurement_id':measured['measurement_id'],'stimulus_sha256':case['stimulus_sha256'],'window_sha256':window_sha,'mapped_netlist_sha256':owner['mapped_netlist_sha256'],'ad_metric_sha256':owner['ad_metric_sha256'],'power_netlist_sha256':simulation['power_netlist_sha256'],'compiled_netlist_sha256':simulation['netlist_sha256'],'graph_init_binding_sha256':simulation['binding_sha256'],'native_metric_sha256':sha(directory/'power.json'),'driver_replay_sha256':sha(replay_path),'functional_case_id':source['functional_case_id'],'oracle_alignment_reference_sha256':alignment['sha256']}
                validation={key:aligned[key] for key in ('full_case_completed','passed','cycle_exact','functional_case_id','reference_sha256','samples','oracle_defined_bits','comparator_sha256','output_trace_sha256')}
                validation.update(format='chip-ppa-power-oracle-validation-v1',kind='oracle_reference_defined',canonical_stimulus_sha256=replay['canonical_stimulus_sha256'],canonical_stimulus_policy_sha256=replay['canonical_stimulus_policy_sha256'],driver_request_sha256=sha(request_path),replay_sha256=sha(replay_path),vcd_sha256=sha(vcd),mapped_netlist_sha256=owner['mapped_netlist_sha256']);row['oracle_output_validation']=validation
                case_rows.append(row);measurements.append({'case_id':cid,'status':'measured','metric_path':str(directory/'power.json'),'power':measured['power']})
            except Exception as exc:
                result['failures'].append({'case_id':cid,'error':type(exc).__name__+': '+str(exc)});dump(directory/'failure.json',result['failures'][-1])
            dump(work/'progress.json',{'configuration_id':args.configuration_id,'completed_case_count':len(case_rows),'fixed_case_count':len(planned),'failures':result['failures']})
        evidence={key:owner[key] for key in score.POWER_OWNER_FIELDS};evidence.update(format='chip-ppa-power-evidence-v1',default_activity_used=False,cases=case_rows);result['power_evidence']=evidence;result['power_measurements']=measurements
        if ancestors:result['reanalysis']={'format':'chip-power-existing-replay-analysis-v1','new_compilation':False,'new_replay':False,'reused_power_scalar':False,'actual_new_native_analysis':len(case_rows)==len(planned),'successful_native_case_count':len(case_rows),'ancestor_index':ancestors['_index_ref'],'role':ancestors['role'],'submission_id':ancestors['submission_id']}
        if result['failures']:raise Unavailable('at least one fixed power case is unavailable; no partial aggregate or A/D fallback')
        score.validate_power_functional_evidence(plan,evidence,registry,expected_F)
        summary=score.reduce_power_evidence(plan,evidence,owner);result.update(status='measured',power_status='measured',power=summary['power_w'],power_measurement_ids=summary['measurement_ids'],workload_sha256=summary['workload_sha256'],power_energy_j=summary['energy_j'],power_duration_s=summary['duration_s'],power_case_count=summary['case_count'],functional_workload_evidence_sha256=sha(registry_path),functional_workload_sha256=identity(registry))
        if sha(workload_path)!=workload_sha:raise ValueError('fixed workload changed during replay')
        power_workload.validate_workload(workload_path)
        result.pop('measurement_id',None);result['measurement_id']=identity(result)
    except Exception as exc:
        result.update(format='chip-ppa-metrics-v2',status='unsupported' if isinstance(exc,Unavailable) else 'failed',power_status='unavailable',power=None,error=type(exc).__name__+': '+str(exc))
    dump(output,result);return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--workload',required=True);p.add_argument('--configuration-id',required=True);p.add_argument('--ad-metrics','--ad-metric',dest='ad_metrics',required=True);p.add_argument('--binding','--functional-binding',dest='binding',required=True)
    p.add_argument('--ad-config');p.add_argument('--ad-engine');p.add_argument('--mapped-netlist',required=True);p.add_argument('--mapped-json',required=True);p.add_argument('--work',required=True);p.add_argument('--output',required=True);p.add_argument('--functional-score',type=float,default=1)
    a=p.parse_args()
    if not 0<=a.functional_score<=1:p.error('functional score must be finite within [0,1]')
    result=measure_official(a);print(json.dumps({'status':result['status'],'power_status':result['power_status'],'power':result.get('power'),'error':result.get('error')}));return 0 if result['status'] in ('measured','skipped') else 2

if __name__=='__main__':raise SystemExit(main())
