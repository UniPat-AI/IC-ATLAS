"""Exact physical A/D cache with explicit retained original measurement identity.

Only functional model/catalog metadata and three rejection-message strings are
nonconsumers here. Every numerical timing producer, asset, constraint, cell,
connection and physical byte must equal the original accepted measurement.
The portable headroom successor admits one exact reviewed context pair. Its
complete context digests include every numerical dependency; this is not a
general exclusion of execution policy or resource fields.
"""
import copy,hashlib,json
from pathlib import Path
from netlist_verify import checked,load
FORMAT='chip-direct-netlist-AD-dependency-reuse-v1'
PORTABLE_HEADROOM_BRIDGE = {
    'format': 'chip-exact-portable-headroom-AD-context-bridge-v1',
    'original_physical_context_sha256': 'ef5faf4eb8f3714e529493392dff1a42a535562c924d161107304e14a78f243b',
    'current_physical_context_sha256': '010b6fbea70c403410903e94771202462e4ad4e4e65375d35103f4be0da17e6f',
    'source_guard_delta_receipt_sha256': '327e81c1c4c142136e5570b1b5c931ffb53f1228e42fa815bac33d215769df93',
    'scope': 'Exact reviewed guard/profile/allocation metadata only; numeric STA sources, tools, Liberty, constraints and physical graph remain identical.'
}
# Exact reviewed external-pin/state-catalog validation deltas. Numerical STA
# and every actual physical dependency remain unchanged. Any other hash misses.
VERIFICATION_BRIDGES = {'netlist_intake.py': {'original_sha256': 'ba1abe618a378115bc6f55632532abffab1cd830eb75c15c82234b5d5f830efe', 'current_sha256': 'c5995440ca4bc9a0613046626bfe6c4966c4c99c56bd47347e54c29a867dd03d'}, 'structural_verilog.py': {'original_sha256': 'b31b3d39c5932ced64e5182ef88068721ae443154f512b958b55c923d454f7e0', 'current_sha256': '5fa4af41f94fc341b48a6625937221176c96fc5c4a32a24138c650234ab230b5'}, 'dag_intake.py': {'original_sha256': 'b5fe1bbefb33a9ed2c04c594509482b4de5176a7e4b2a6e415e047fa32c6e18b', 'current_sha256': '1d75f67257a67839aab99f476a23dba723dc9bc85a5a0fa136d48b0bdfc08d96'}}
MESSAGES={
 'module init attribute is not an instance INIT_Q declaration':'initial-state attributes are not accepted',
 'declare initial state using explicit library instance INIT_Q, not net attributes':'initial-state attributes are not accepted',
 'use instance INIT_Q; submitted net init attributes are not accepted':'submitted initial-state attributes are not accepted'}
def sha(path):
    with Path(path).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def stable(value):return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def identity(value):return hashlib.sha256(stable(value)).hexdigest()
def ref(path):
    path=Path(path).resolve(strict=True);return dict(path=str(path),sha256=sha(path))
def require(value,why):
    if not value:raise ValueError(why)
def _refs(value):
    if isinstance(value,dict):
        if isinstance(value.get('path'),str)and isinstance(value.get('sha256'),str):yield value
        for v in value.values():yield from _refs(v)
    elif isinstance(value,list):
        for v in value:yield from _refs(v)
def _physical_context(context):
    value=copy.deepcopy(context)
    for key in ['functional_model','model_contract']:value['config'].pop(key,None)
    for key in ['netlist_intake.py','structural_verilog.py','dag_intake.py']:value['source_hashes'].pop(key,None)
    return value
def _matching_contexts(current,original):
    now,old=_physical_context(current),_physical_context(original)
    if now==old:return True,None
    if (identity(old)==PORTABLE_HEADROOM_BRIDGE['original_physical_context_sha256']
            and identity(now)==PORTABLE_HEADROOM_BRIDGE['current_physical_context_sha256']):
        return True,copy.deepcopy(PORTABLE_HEADROOM_BRIDGE)
    return False,None
def _source(cache):
    metric=json.loads(checked(cache['source_metric']).read_text())
    require(metric.get('status')=='measured'and metric.get('mapping_executed')is False,'original actual measured direct A/D required')
    require(identity({k:v for k,v in metric.items()if k!='measurement_id'})==metric['measurement_id'],'original AD identity does not reproduce')
    require(identity(metric['context_document'])==metric['context_id'],'original AD context differs')
    require(metric['mapped_netlist_sha256']==cache['source_physical']['sha256']and metric['hardware_graph_sha256']==cache['source_graph']['sha256'],'source graph/physical metric differs')
    return metric
def _eligibility(config,intake,cache,timing,engine_path):
    source=_source(cache);current=json.loads(checked(intake['artifacts']['hardware.json']).read_text());prior=json.loads(checked(cache['source_graph']).read_text())
    if checked(intake['artifacts']['physical.v']).read_bytes()!=checked(cache['source_physical']).read_bytes():return None,'physical bytes differ'
    if set(current['modules'])!=set(prior['modules']):return None,'physical module set differs'
    for name,module in current['modules'].items():
        old=prior['modules'][name]
        if module['cells']!=old['cells']or module['ports']!=old['ports']:return None,'physical cells/ports/connections differ'
    # Verify actual current consumed tool/library bytes, not just metadata labels.
    for item in _refs(config):checked(item)
    context=timing.context_document(config)
    for name in ['netlist_intake.py','structural_verilog.py','dag_intake.py']:
        old=checked(cache['verification_sources'][name]).read_bytes()
        require(hashlib.sha256(old).hexdigest()==source['context_document']['source_hashes'][name],'original verification-source hash differs')
        new=(Path(engine_path).parent/name).read_bytes()
        if new!=old:
            normalized=old.decode('utf-8')
            for a,b in MESSAGES.items():normalized=normalized.replace(a,b)
            if normalized.encode()!=new:
                bridge=VERIFICATION_BRIDGES.get(name,{})
                if sha(checked(cache['verification_sources'][name]))!=bridge.get('original_sha256')or hashlib.sha256(new).hexdigest()!=bridge.get('current_sha256'):
                    return None,'verification source changed beyond exact reviewed external-pin/state-catalog validation'
    matching,guard_bridge=_matching_contexts(context,source['context_document'])
    if not matching:return None,'consumed library/constraints/timing producer context differs'
    return dict(source=source,context=context,guard_bridge=guard_bridge),'exact physical dependency hit'
def construct(config_path,intake_path,cache_ref,*,timing,engine_path):
    config=json.loads(Path(config_path).read_text());cache=json.loads(checked(cache_ref).read_text());accepted=timing.verify_intake(intake_path)
    match,reason=_eligibility(config,accepted,cache,timing,engine_path)
    if match is None:return None,reason
    source,context=match['source'],match['context'];row=copy.deepcopy(source)
    row.update(format=FORMAT,status='dependency_reused',context_document=context,context_id=identity(context),executed_argv=[],
        intake_result_sha256=sha(intake_path),intake_id=accepted['intake_id'],submitted_netlist_sha256=accepted['submitted_netlist_sha256'],
        hardware_graph_sha256=accepted['hardware_graph_sha256'],mapped_json_sha256=accepted['hardware_graph_sha256'],
        mapped_netlist_sha256=accepted['physical_netlist_sha256'],functional_netlist_sha256=accepted['functional_netlist_sha256'],
        initial_state_sha256=accepted['initial_state_sha256'],functional_model_sha256=accepted['fixed_cell_model_sha256'],
        artifacts={'mapped.json':accepted['artifacts']['hardware.json'],'mapped.v':accepted['artifacts']['physical.v'],
                   'source_original_AD':cache['source_metric'],'source_original_physical':cache['source_physical'],'source_original_graph':cache['source_graph']})
    row['dependency_reuse']=dict(format='chip-native-model-nonconsumer-AD-context-bridge-v1',cache=cache_ref,source_actual_AD=cache['source_metric'],
        source_actual_context_id=source['context_id'],source_actual_measurement_id=source['measurement_id'],source_actual_executed_argv=source['executed_argv'],
        actual_original_record_retained=True,new_synthesis_or_STA_execution=False,same_physical_bytes_cells_ports_Liberty_constraints_timing_tools=True,
        allowed_nonconsumer_changes=['functional model/catalog','exact rejection-message and external-pin/state-catalog validation source deltas'],verification_source_bridges=VERIFICATION_BRIDGES,new_context_id=identity(context))
    if match['guard_bridge'] is not None:
        row['dependency_reuse']['portable_headroom_bridge']=match['guard_bridge']
        row['dependency_reuse']['allowed_nonconsumer_changes'].append('one exact reviewed portable-headroom/profile/allocation context pair')
    # Keep the actual original measurement ID; this is a dependency bridge, not
    # a new numerical measurement, and its format/status make that explicit.
    require(row['measurement_id']==source['measurement_id'],'source AD identity changed')
    return row,reason
def materialize(config_path,intake_path,cache_ref,output,*,timing,engine_path):
    row,reason=construct(config_path,intake_path,cache_ref,timing=timing,engine_path=engine_path)
    if row is None:return False,reason
    with Path(output).open('x')as f:f.write(json.dumps(row,sort_keys=True,indent=2)+'\n')
    return True,reason
def verify(receipt_ref,config_path,intake_path,*,timing,engine_path):
    actual=json.loads(checked(receipt_ref).read_text());require(actual.get('format')==FORMAT,'explicit reused AD receipt required')
    expected,reason=construct(config_path,intake_path,actual['dependency_reuse']['cache'],timing=timing,engine_path=engine_path)
    require(expected is not None and actual==expected,'AD dependency-reuse receipt does not reproduce: '+reason)
    return actual
