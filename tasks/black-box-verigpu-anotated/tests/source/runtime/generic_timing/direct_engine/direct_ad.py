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

def inline_combinational_children(graph, top, metadata, UnsupportedDesign):
    modules = graph['modules']
    root = modules[top]
    result = copy.deepcopy(root)
    result['cells'] = {}
    result.setdefault('netnames', {})
    integers = [b for p in root.get('ports', {}).values() for b in p['bits'] if isinstance(b,int)]
    integers += [b for c in root['cells'].values() for bs in c['connections'].values() for b in bs if isinstance(b,int)]
    integers += [b for n in root.get('netnames',{}).values() for b in n['bits'] if isinstance(b,int)]
    next_bit = max(integers, default=1)+1
    expanded = []

    def fresh():
        nonlocal next_bit
        value = next_bit
        next_bit += 1
        return value

    def visit(module_name, prefix, mapping, active):
        if module_name in active:
            raise UnsupportedDesign('Recursive module in divider analysis')
        module = modules[module_name]
        if module.get('memories') or module.get('processes'):
            raise UnsupportedDesign('Non-structural child in divider analysis')

        def bit(value):
            if not isinstance(value,int):
                return value
            if not prefix:
                return value
            if value not in mapping:
                mapping[value] = fresh()
            return mapping[value]

        for name, cell in module.get('cells', {}).items():
            path = prefix+name
            typ = cell['type']
            if typ in modules:
                child = modules[typ]
                ports = child.get('ports', {})
                if set(ports) != set(cell['connections']):
                    raise UnsupportedDesign('Incomplete structural child port map')
                local = {}
                for port, spec in ports.items():
                    actual = cell['connections'][port]
                    if len(actual) != len(spec['bits']):
                        raise UnsupportedDesign('Child port width differs')
                    for formal, actual_bit in zip(spec['bits'],actual):
                        resolved = bit(actual_bit)
                        if not isinstance(formal,int):
                            if formal != resolved:
                                raise UnsupportedDesign('Constant formal needs an explicit alias proof')
                        elif formal in local and local[formal] != resolved:
                            raise UnsupportedDesign('Aliased child ports need an explicit alias proof')
                        else:
                            local[formal] = resolved
                expanded.append(path)
                visit(typ,path+'/',local,active|{module_name})
                continue
            if typ not in metadata:
                raise UnsupportedDesign('Unknown divider-analysis leaf: '+typ)
            meta = metadata[typ]
            if prefix and ('ff' in meta or 'latch' in meta):
                raise UnsupportedDesign('Sequential child clock inference remains unqualified')
            if path in result['cells']:
                raise UnsupportedDesign('Child instance-name collision')
            new = copy.deepcopy(cell)
            new['connections'] = {p:[bit(b)for b in bits]for p,bits in cell['connections'].items()}
            result['cells'][path] = new
        if prefix:
            for name, net in module.get('netnames',{}).items():
                new = copy.deepcopy(net)
                new['bits'] = [bit(b)for b in net['bits']]
                result['netnames'][prefix+name] = new

    visit(top,'',{},set())
    # Every top-level sequential cell retains its original instance name and
    # exact pins. Generated-clock targets therefore name the original STA DAG.
    for name, cell in root['cells'].items():
        meta = metadata.get(cell['type'], {})
        if 'ff' in meta or 'latch' in meta:
            assert result['cells'][name] == cell
    proof = {'policy':'combinational_children_inlined_for_divider_analysis_only',
             'expanded_instances':expanded,'leaf_counts':dict(collections.Counter(c['type']for c in result['cells'].values())),
             'top_level_sequential_pins_unchanged':True,'sequential_child_modules_allowed':False,
             'native_STA_reads_original_hierarchical_physical_netlist':True,
             'synthesis_optimization_or_remapping_executed':False}
    return result, proof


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


ENVELOPE_POLICY='maximum_latch_propagation_envelope_ns'
def is_envelope(config):
    return config.get('timing_policy')==ENVELOPE_POLICY


def context_document(config):
    normalized=copy.deepcopy(config)
    for key in ('yosys','abc','sta','liberty','functional_model','model_contract','timing_core'):
        if key in normalized:normalized[key]={'sha256':normalized[key]['sha256']}
    normalized['pinned_files']=[{'sha256':r['sha256']} for r in normalized.get('pinned_files',[])]
    if is_envelope(config):
        core=intake.trusted(config);core.latch_profile_source_hashes(config)
        normalized=core._portable_profile_refs(normalized)
    document={'method':METHOD,'runner_sha256':intake.sha(__file__),'config':normalized,
            'source_hashes':{name:intake.sha(HERE/name) for name in (('netlist_intake.py','structural_verilog.py','source_census.py','dag_intake.py') if config.get('hierarchy_policy')=='preserve_dag' else ('netlist_intake.py','structural_verilog.py','source_census.py'))},
            'measurement':'Direct sum of actual submitted library leaf cells and native STA on their exact structure. No synthesis/optimization/remapping.'}
    if is_envelope(config):
        document['source_hashes']['latch_propagation_profile']=core.latch_profile_source_hashes(config)
        document['measurement']='Original submitted fixed-library leaf area plus explicit characterized latch propagation envelope. No synthesis/optimization/remapping; timing-only views are recursively audited, not Fmax.'
    return document


def generate_sta_header(config_path,physical_json,physical_verilog,work):
    config=json.loads(Path(config_path).read_text());core=intake.trusted(config);core.validate(config);work=Path(work)
    if work.exists():raise RuntimeError('new timing-header directory required')
    work.mkdir(parents=True,mode=0o700)
    graph=json.loads(Path(physical_json).read_text());module=graph['modules'][config.get('top','dut')]
    execution=copy.deepcopy(config);metadata=core.liberty_metadata(Path(config['liberty']['path']).read_text())
    analysis_proof = None
    if len(graph['modules'])>1 and config['constraints'].get('internal_dividers'):
        module, analysis_proof = inline_combinational_children(graph,config.get('top','dut'),metadata,core.UnsupportedDesign)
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
    if analysis_proof is not None:result['divider_analysis_view']=analysis_proof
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
        if not is_envelope(config) and dag and len(graph['modules'])>1 and config['constraints'].get('internal_dividers'):
            metadata=core.liberty_metadata(Path(config['liberty']['path']).read_text())
            module, analysis_proof=inline_combinational_children(graph,config.get('top','dut'),metadata,core.UnsupportedDesign)
            if collections.Counter(analysis_proof['leaf_counts'])!=cells:raise RuntimeError('Divider analysis changed native leaf multiplicities')
            result['divider_analysis_view']=analysis_proof
        if is_envelope(config):
            core.time_mapped(config,work,work/'mapped.json',module,cells,constants,result)
        elif config.get('measurement_profile',{}).get('name')=='maximum_register_segment_delay_ns':
            if dag and len(graph['modules'])>1:raise core.UnsupportedDesign('hierarchical register segment view is not yet qualified')
            core.segment_time_mapped(config,work,work/'mapped.json',module,cells,constants,result)
        elif not cells and len(constants)==sum(len(p['bits']) for p in module['ports'].values() if p['direction'] in ('output','inout')):
            result.update(delay=0.0,delay_metric='proven_constant_empty_graph',coverage={'status':'complete_proven_no_cells_all_outputs_constant','constant_outputs':constants})
        else:
            core._time_mapped(config,work,work/'mapped.json',module,cells,constants,result)
        if dag and not is_envelope(config):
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
        if is_envelope(config):
            result['executed_argv']=[r['argv'] for r in result['latch_envelope_executions']]
            result['executed_processes']=result['latch_envelope_executions']
            result['artifacts'].update({str(Path(r['path']).relative_to(work)):r for r in result['latch_envelope_artifacts']})
            result['hierarchy_flattened']=False
            result['timing_only_structural_view']=result['coverage']['timing_only_structural_expansion']
            result['limitations']=['Fixed-slew/full-RF-load characterized propagation envelope on explicit timing-only views; not latch closure, borrowing, Fmax or functional waiting/latency bounds.','Original area, physical mapped graph, initial state and F/P graph remain unchanged. Root Tcl/SDC are indexes; only executed_processes list actual native argv/cwd/receipts. Unsupported feedback/unknown cells/missing coverage never receive zero.']
        result['status']='measured';result['measurement_id']=hashlib.sha256(intake.canonical(result)).hexdigest();code=0
    except Exception as exc:
        result.update(status='unsupported' if 'core' in locals() and isinstance(exc,core.UnsupportedDesign) else 'failed',error_type=type(exc).__name__,error=str(exc),area=None,delay=None);code=3
    intake.dump(result_path,result);return code


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--config',required=True);p.add_argument('--intake',required=True);p.add_argument('--work',required=True);p.add_argument('--result',required=True)
    a=p.parse_args();sys.exit(measure_direct(a.config,a.intake,a.work,a.result))
