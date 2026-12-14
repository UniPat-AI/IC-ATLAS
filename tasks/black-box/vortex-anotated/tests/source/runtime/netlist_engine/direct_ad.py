"""Area and STA of the accepted submitted cell graph; no synthesis or ABC."""
import argparse
import ast
import collections
import copy
import hashlib
import importlib.util
import inspect
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('direct_netlist_intake',HERE/'netlist_intake.py')
intake=importlib.util.module_from_spec(spec);spec.loader.exec_module(intake)
METHOD='fixed-liberty-direct-submitted-netlist-opensta-v1'


def sta_generator(core):
    """Extract the unchanged Tcl-producing suffix of the pinned scripts().

    No Yosys recipe, mapping file, latch map or tri-state map is emitted. The
    original timing expressions/statements are compiled without modification.
    Only the first c/library assignment and the Tcl suffix are retained.
    """
    tree=ast.parse(inspect.getsource(core.scripts));function=tree.body[0]
    first=function.body[0]
    if not isinstance(first,ast.Assign) or not any(isinstance(t,ast.Name) and t.id=='c' for t in first.targets):
        raise RuntimeError('unrecognized pinned timing-generator preamble')
    start=next((i for i,node in enumerate(function.body) if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='tcl' for t in node.targets)),None)
    if start is None:raise RuntimeError('pinned timing-generator has no Tcl suffix')
    # The original first source line contains both c= and library=, which are
    # separate AST nodes. Retain exactly those two simple assignments.
    prefix=[]
    for node in function.body[:start]:
        if isinstance(node,ast.Assign) and all(isinstance(t,ast.Name) and t.id in ('c','library') for t in node.targets):prefix.append(node)
    if {t.id for node in prefix for t in node.targets}!={'c','library'}:raise RuntimeError('unexpected timing-generator captured variables')
    derived=copy.deepcopy(function);derived.name='_direct_sta_scripts';derived.body=copy.deepcopy(prefix+function.body[start:])
    module=ast.fix_missing_locations(ast.Module(body=[derived],type_ignores=[]));namespace=dict(core.__dict__)
    exec(compile(module,'<pinned-native-timing-suffix>','exec'),namespace)
    return namespace['_direct_sta_scripts']


def verify_intake(result_path):
    result=json.loads(Path(result_path).read_text())
    if result.get('status')!='accepted' or result.get('mapping_executed') is not False:raise RuntimeError('accepted direct-netlist intake required')
    check=dict(result);measurement_id=check.pop('intake_id',None)
    if hashlib.sha256(intake.canonical(check)).hexdigest()!=measurement_id:raise RuntimeError('intake receipt metadata identity changed')
    for name,ref in result['artifacts'].items():
        if intake.sha(ref['path'])!=ref['sha256']:raise RuntimeError('intake artifact changed: '+name)
    for field,name in (('hardware_graph_sha256','hardware.json'),('initial_state_sha256','initial-state.json'),('physical_netlist_sha256','physical.v'),('functional_netlist_sha256','functional.v')):
        if result[field]!=result['artifacts'][name]['sha256']:raise RuntimeError('intake graph binding field mismatch')
    if not all(value.get('all_cells_types_pins_clocks_ports_constants_equal') for value in result['functional_physical_connection_projection'].values()):raise RuntimeError('intake structural projection incomplete')
    if intake.sha(HERE/'source_census.py')!=result.get('source_census_engine_sha256') or not result.get('source_instance_census',{}).get('passed'):raise RuntimeError('independent original source instance census missing/changed')
    if result.get('hierarchy_policy')=='preserve_dag' and intake.sha(HERE/'dag_intake.py')!=result.get('dag_engine_sha256'):raise RuntimeError('DAG intake producer changed')
    return result


def context_document(config):
    normalized=copy.deepcopy(config)
    for key in ('yosys','abc','sta','liberty','functional_model','model_contract','timing_core'):
        if key in normalized:normalized[key]={'sha256':normalized[key]['sha256']}
    normalized['pinned_files']=[{'sha256':r['sha256']} for r in normalized.get('pinned_files',[])]
    return {'method':METHOD,'runner_sha256':intake.sha(__file__),'config':normalized,
            'source_hashes':{name:intake.sha(HERE/name) for name in (('netlist_intake.py','structural_verilog.py','source_census.py','dag_intake.py') if config.get('hierarchy_policy')=='preserve_dag' else ('netlist_intake.py','structural_verilog.py','source_census.py'))},
            'measurement':'Direct sum of actual submitted library leaf cells and native STA on their exact structure. No synthesis/optimization/remapping.'}


def generate_sta_header(config_path,physical_json,physical_verilog,work):
    config=json.loads(Path(config_path).read_text());core=intake.trusted(config);core.validate(config);work=Path(work)
    if work.exists():raise RuntimeError('new timing-header directory required')
    work.mkdir(parents=True,mode=0o700)
    graph=json.loads(Path(physical_json).read_text());module=graph['modules'][config.get('top','dut')]
    execution=copy.deepcopy(config);metadata=intake.external_pin_metadata(core.liberty_metadata(Path(config['liberty']['path']).read_text()))
    if len(graph['modules'])>1 and config['constraints'].get('internal_dividers'):raise core.UnsupportedDesign('hierarchical autonomous divider inference not yet qualified; do not guess a period')
    resolved=core.resolve_toggle_dividers(execution,module,metadata)
    sta_generator(core)(execution,work,Path(physical_json))
    text=(work/'measure.tcl').read_text()
    text=text.replace('read_verilog mapped.v','read_verilog '+core.tquote(str(Path(physical_verilog).resolve())),1)
    marker='set f [open sta.tsv w]'
    if text.count(marker)!=1:raise RuntimeError('unrecognized native timing-header boundary')
    header=text.split(marker,1)[0]
    if not header.startswith('if {[catch {\n'):raise RuntimeError('unrecognized native timing envelope')
    header=header[len('if {[catch {\n'):]
    (work/'header.tcl').write_text(header)
    result={'format':'chip-direct-netlist-native-header-v1','header_tcl':intake.artifact(work/'header.tcl'),
            'physical_json':intake.artifact(physical_json),'physical_verilog':intake.artifact(physical_verilog),
            'resolved_constraints':execution['constraints'],'resolved_generated_clocks':resolved,
            'timing_core_sha256':config['timing_core']['sha256'],'header_generator_sha256':intake.sha(__file__),
            'mapping_executed':False,'tools_executed':[]}
    intake.dump(work/'header-result.json',result);return result


def measure_direct(config_path,intake_result_path,work,result_path):
    work=Path(work);config_path=Path(config_path)
    result={'format':'chip-ppa-metrics-v1','status':'failed','stage':'post_synthesis','input_stage':'submitted_fixed_library_gate_netlist',
            'area':None,'delay':None,'area_unit':'um^2','delay_unit':'ns','mapping_executed':False,'power':{'status':'not_measured'},'warnings':[]}
    try:
        config=json.loads(config_path.read_text());core=intake.trusted(config);core.validate(config);accepted=verify_intake(intake_result_path)
        if accepted['library_sha256']!=config['liberty']['sha256'] or accepted['functional_model_sha256']!=config['functional_model']['sha256']:
            raise RuntimeError('A/D configuration differs from accepted library/model')
        if work.exists():raise RuntimeError('new direct A/D work required')
        work.mkdir(parents=True,mode=0o700)
        graph=json.loads(Path(accepted['artifacts']['hardware.json']['path']).read_text());module=graph['modules'][config.get('top','dut')]
        (work/'mapped.v').write_bytes(Path(accepted['artifacts']['physical.v']['path']).read_bytes())
        (work/'mapped.json').write_bytes(Path(accepted['artifacts']['hardware.json']['path']).read_bytes())
        dag=accepted.get('hierarchy_policy')=='preserve_dag'
        cells=collections.Counter(accepted['cell_counts']) if dag else collections.Counter(c['type'] for c in module['cells'].values());areas=core.liberty_cells(Path(config['liberty']['path']).read_text())
        if set(cells)-set(areas):raise RuntimeError('accepted graph contains unknown area cell')
        constants=[]
        for name,port in module['ports'].items():
            if port['direction'] not in ('output','inout'):continue
            for i,bit in enumerate(port['bits']):
                if bit in ('0','1'):
                    index=port.get('offset',0)+(len(port['bits'])-1-i if port.get('upto') else i)
                    constants.append({'port':name if len(port['bits'])==1 else name+'['+str(index)+']','value':bit,'proof':'actual accepted structural graph literal0/1'})
        document=context_document(config)
        result.update(design_sha256=accepted['hardware_graph_sha256'],hardware_graph_sha256=accepted['hardware_graph_sha256'],
                      submitted_netlist_sha256=accepted['submitted_netlist_sha256'],initial_state_sha256=accepted['initial_state_sha256'],
                      functional_netlist_sha256=accepted['functional_netlist_sha256'],mapped_netlist_sha256=accepted['physical_netlist_sha256'],mapped_json_sha256=accepted['hardware_graph_sha256'],
                      intake_id=accepted['intake_id'],intake_result_sha256=intake.sha(intake_result_path),
                      library_sha256=config['liberty']['sha256'],functional_model_sha256=config['functional_model']['sha256'],
                      context_document=document,context_id=hashlib.sha256(intake.canonical(document)).hexdigest(),
                      constraints=config['constraints'],cell_counts=dict(sorted(cells.items())),area=sum(areas[t]*count for t,count in cells.items()),
                      area_definition='Exact fixed-Liberty area sum over every expanded submitted leaf instance; no remapping.',
                      memory_policy='No implicit memories or uncharacterized cells; submitted explicit standard cells only.')
        pure_scripts=sta_generator(core)
        def graph_scripts(cfg,w,src):
            pure_scripts(cfg,w,src)
            if dag:
                path=w/'measure.tcl';text=path.read_text();marker='set f [open sta.tsv w]'
                audit='\nset native_counts {}\nforeach inst [get_cells -hierarchical *] {\n set lc [get_property $inst liberty_cell]\n if {$lc ne "NULL" && $lc ne ""} {dict incr native_counts [get_property $inst ref_name]}\n}\ndict for {typ count} $native_counts {puts $f "native_leaf_count\t$typ\t$count"}\n'
                if text.count(marker)!=1:raise RuntimeError('unrecognized native hierarchy audit insertion')
                path.write_text(text.replace(marker,marker+audit,1))
        core.scripts=graph_scripts
        if dag and len(graph['modules'])>1 and config['constraints'].get('internal_dividers'):raise core.UnsupportedDesign('DAG autonomous divider inference is not qualified; no fabricated same-frequency domains')
        if config.get('measurement_profile',{}).get('name')=='maximum_register_segment_delay_ns':
            if dag and len(graph['modules'])>1:raise core.UnsupportedDesign('hierarchical register segment view is not yet qualified')
            core.segment_time_mapped(config,work,work/'mapped.json',module,cells,constants,result)
        elif not cells and len(constants)==sum(len(p['bits']) for p in module['ports'].values() if p['direction'] in ('output','inout')):
            result.update(delay=0.0,delay_metric='proven_constant_empty_graph',coverage={'status':'complete_proven_no_cells_all_outputs_constant','constant_outputs':constants})
        else:
            core._time_mapped(config,work,work/'mapped.json',module,cells,constants,result)
        if dag:
            native=collections.Counter()
            for row in (work/'sta.tsv').read_text().splitlines():
                parts=row.split('\t')
                if parts[0]=='native_leaf_count':native[parts[1]]=int(parts[2])
            if native!=cells:raise RuntimeError('actual native STA hierarchy leaf counts differ from accepted DAG multiplicities')
            result['native_hierarchy_leaf_count_verified']=True
            result['hierarchy_flattened']=False
        if (work/'map.ys').exists():raise RuntimeError('direct STA unexpectedly emitted a mapping recipe')
        if intake.sha(work/'mapped.v')!=accepted['physical_netlist_sha256'] or intake.sha(work/'mapped.json')!=accepted['hardware_graph_sha256']:
            raise RuntimeError('native timing modified accepted graph')
        result['artifacts']={p.name:intake.artifact(p) for p in work.iterdir() if p.is_file()}
        result['executed_argv']=[] if result['delay_metric']=='proven_constant_empty_graph' else [[config['sta']['path'],'-no_init','-exit','measure.tcl']]
        result['limitations']=['Fixed-library direct-netlist estimate only; no placement/routing/extracted interconnect.','Complete native timing/clock coverage remains required; unsupported clocks and unreported paths do not receive zero delay.']
        result['status']='measured';result['measurement_id']=hashlib.sha256(intake.canonical(result)).hexdigest();code=0
    except Exception as exc:
        result.update(status='unsupported' if 'core' in locals() and isinstance(exc,core.UnsupportedDesign) else 'failed',error_type=type(exc).__name__,error=str(exc),area=None,delay=None);code=3
    intake.dump(result_path,result);return code


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--intake',required=True);p.add_argument('--work',required=True);p.add_argument('--result',required=True)
    a=p.parse_args();sys.exit(measure_direct(a.config,a.intake,a.work,a.result))
