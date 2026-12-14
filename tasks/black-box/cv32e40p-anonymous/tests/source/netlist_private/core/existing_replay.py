"""Private exact replay-ancestry checks; no simulator or power scalar cache."""
import json
import math
from pathlib import Path
import re
from common import dump,identity,sha

class AncestryError(ValueError):pass

FILE_KEYS={'request','replay','driver_receipt','manifest','vcd','output_trace',
           'power_netlist','simulation_netlist','simulation_model','init_sidecar',
           'graph_init_binding','compiled_model','testbench','compile_receipt'}


def checked(ref):
    if type(ref) is not dict or set(ref)!={'path','sha256'} or not re.fullmatch('[0-9a-f]{64}',str(ref.get('sha256',''))):raise AncestryError('invalid exact artifact descriptor')
    path=Path(ref['path'])
    if not path.is_absolute() or path.is_symlink() or path.resolve()!=path or not path.is_file() or path.stat().st_nlink!=1 or sha(path)!=ref['sha256']:raise AncestryError('missing, linked or changed original artifact: '+str(path))
    return path


def read(ref):return json.loads(checked(ref).read_text())


def open_index(path,expected_sha,role,submission_id,configuration_id,case_ids):
    if role not in ('oracle_baseline','candidate') or not re.fullmatch('[0-9a-f]{64}',str(submission_id)):raise AncestryError('independent trusted role/submission identity required')
    value=read({'path':str(Path(path).resolve()),'sha256':expected_sha})
    if value.get('format')!='chip-power-analysis-ancestors-v1' or value.get('role')!=role or value.get('submission_id')!=submission_id:raise AncestryError('original waveform role/submission differs from independent trusted execution identity')
    if value.get('configuration_id')!=configuration_id or set(value.get('cases',{}))!=set(case_ids):raise AncestryError('complete fixed configuration/case ancestry required')
    value['_index_ref']={'path':str(Path(path).resolve()),'sha256':expected_sha}
    return value


def simulation(index,cid):
    row=index['cases'][cid];files=row.get('files',{})
    if set(files)!=FILE_KEYS:raise AncestryError('complete original replay artifact closure required')
    request=read(files['request']);value=dict(request['simulation'])
    fields={'power_netlist':'power_netlist','simulation_netlist':'netlist','simulation_model':'model','init_sidecar':'init_sidecar','graph_init_binding':'binding'}
    for name,prefix in fields.items():
        path=checked(files[name])
        if files[name]['sha256']!=value[prefix+'_sha256']:raise AncestryError('simulation artifact differs from original real request: '+name)
        value[prefix+'_path']=str(path)
    return value


def admit(index,cid,*,configuration_id,case,source,linked,registry,owner,score,work,current_driver_sha):
    row=index['cases'][cid];files=row['files'];paths={key:checked(ref) for key,ref in files.items()}
    # These independently pinned original records remain the authority for the
    # original compiler/backend/runtime/transport. They are never re-minted.
    evidence=row.get('producer_evidence');runtime=row.get('tool_runtime_files')
    if not isinstance(evidence,list) or not evidence or not isinstance(runtime,list) or len(runtime)<2:raise AncestryError('original execution and compiler/runtime ancestry must be independently pinned')
    for ref in evidence+runtime:checked(ref)
    request=json.loads(paths['request'].read_text());replay=json.loads(paths['replay'].read_text());manifest=json.loads(paths['manifest'].read_text());receipt=json.loads(paths['driver_receipt'].read_text())
    if request.get('format')!='chip-power-replay-request-v3' or request.get('configuration_id')!=configuration_id or request.get('case_id')!=cid:raise AncestryError('original actual request/configuration differs')
    for key in score.POWER_OWNER_FIELDS:
        if request.get('owner',{}).get(key)!=owner[key]:raise AncestryError('own graph/F/compiler/A-D ancestor differs: '+key)
    oldsource=request['case_source']
    for key in ('sha256','scope','format','full_case_samples','functional_stimulus_sha256','functional_case_id'):
        if oldsource.get(key)!=source.get(key):raise AncestryError('original full stimulus/driver experiment changed: '+key)
    if {k:v for k,v in oldsource.items() if k not in ('path','alignment_reference')}!={k:v for k,v in source.items() if k not in ('path','alignment_reference')}:raise AncestryError('original capture/timing/source metadata changed')
    if {k:v for k,v in oldsource['alignment_reference'].items() if k!='path'}!={k:v for k,v in source['alignment_reference'].items() if k!='path'}:raise AncestryError('original oracle gold/comparison source changed')
    if request.get('plan_case')!=case or request.get('functional_case')!=linked or request.get('canonical_stimulus_policy_sha256')!=registry['canonical_stimulus_policy_sha256'] or request.get('oracle_comparator_sha256')!=registry['oracle_comparator_sha256']:raise AncestryError('original fixed case/window/functional registry proof changed')
    window_sha,duration=score.window_identity(case['window'])
    if request.get('window_sha256')!=window_sha or request.get('duration_s')!=duration:raise AncestryError('original fixed window changed')
    if receipt.get('exit_code')!=0 or receipt.get('owned_process_group_reaped') is not True or not isinstance(receipt.get('argv'),list) or not receipt['argv'] or not isinstance(receipt.get('seconds'),(int,float)) or not math.isfinite(receipt['seconds']) or receipt['seconds']<0:raise AncestryError('original actual replay driver did not complete cleanly')
    # Original manifest was written by the shared trusted orchestrator after
    # successful full replay. Its hashes bind the immutable original request.
    expected={'format':'chip-power-test-manifest-v1','case_ids':[cid],'driver_request_sha256':files['request']['sha256'],'driver_replay_sha256':files['replay']['sha256'],'vcd_sha256':files['vcd']['sha256'],'netlist_sha256':files['power_netlist']['sha256'],'simulation_model_sha256':files['simulation_model']['sha256'],'simulation_netlist_sha256':files['simulation_netlist']['sha256'],'init_sidecar_sha256':files['init_sidecar']['sha256'],'graph_init_binding_sha256':files['graph_init_binding']['sha256'],'original_ad_mapped_netlist_sha256':owner['mapped_netlist_sha256'],'ad_metric_sha256':owner['ad_metric_sha256'],'stimulus_sha256':case['stimulus_sha256'],'scope':source['scope'],'replay_driver_sha256':current_driver_sha}
    for key,want in expected.items():
        if manifest.get(key)!=want:raise AncestryError('original manifest binding changed: '+key)
    if replay.get('vcd',{}).get('sha256')!=files['vcd']['sha256'] or replay.get('functional_alignment',{}).get('output_trace_sha256')!=files['output_trace']['sha256']:raise AncestryError('original waveform or complete observed trace changed')
    # The actual old compile invocation must name this exact simulation/model/TB,
    # and its output must identify the retained compiled artifact. No new compile.
    compile_receipt=json.loads(paths['compile_receipt'].read_text())
    compile_commands=[x for x in replay.get('commands',[]) if x.get('name')=='compile']
    if compile_commands:
        command=compile_commands[-1]
        if command.get('exit_code')!=0:raise AncestryError('original mapped compilation failed')
        argv=command.get('argv',[])
        expected_sources=[request['simulation']['netlist_path'],request['simulation']['model_path']]
        if not all(path in argv for path in expected_sources):raise AncestryError('original actual compiler did not consume own netlist/model')
        if '-o' not in argv or argv.index('-o')+1>=len(argv):raise AncestryError('original actual compiled output absent')
        if row.get('testbench_producer_path') not in argv:raise AncestryError('original actual testbench transport identity differs')
        if row.get('compiled_model_producer_path')!=argv[argv.index('-o')+1]:raise AncestryError('original compiled image transport identity differs')
    elif row.get('compiled_model_sha256')!=files['compiled_model']['sha256'] or not compile_receipt:
        raise AncestryError('original native mapped compiler receipt is not bound')
    for command in replay.get('commands',[]):
        if command.get('exit_code')!=0:raise AncestryError('original mapped command failed')
    result={'format':'chip-power-existing-replay-admission-v1','qualified_for_new_analysis':True,'new_synthesis':False,'new_compilation':False,'new_replay':False,'reused_power_scalar':False,'role':index['role'],'submission_id':index['submission_id'],'configuration_id':configuration_id,'case_id':cid,'trusted_ancestor_index':index['_index_ref'],'original_artifacts':files,'original_producer_evidence':evidence,'original_tool_runtime_files':runtime,'admission_code_sha256':sha(__file__)}
    dump(Path(work)/'existing-replay-admission.json',result)
    return paths['request'],paths['replay'],replay,simulation(index,cid),paths['vcd'],paths['output_trace']
