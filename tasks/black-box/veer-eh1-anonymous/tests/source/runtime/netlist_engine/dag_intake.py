"""Preserve submitted module DAGs; count real leaves, never a free macro.

Only hierarchy/constant elaboration and structural exports execute. Per-module
port/alias/driver summaries compose bottom-up without expanding instance paths.
Complete timing-loop/clock coverage is checked by native STA on the actual
hierarchical physical design, not declared complete by this intake summary.
"""
import collections
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path

HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('dag_shared_intake',HERE/'netlist_intake.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)


class Union:
    def __init__(self):self.parent={}
    def find(self,value):
        self.parent.setdefault(value,value);root=value
        while self.parent[root]!=root:root=self.parent[root]
        while self.parent[value]!=value:
            old=self.parent[value];self.parent[value]=root;value=old
        return root
    def join(self,a,b):
        a,b=self.find(a),self.find(b)
        if a==b:return
        if isinstance(a,str) and isinstance(b,str):raise m.CandidateRejected('conflicting literal constants connected through module aliases')
        if isinstance(b,str):a,b=b,a
        self.parent[b]=a


def reachable(document,top,metadata):
    modules=document['modules'];visiting=set();done=set();order=[]
    def visit(name):
        if name in done:return
        if name in visiting:raise m.CandidateRejected('recursive module hierarchy')
        if name not in modules:raise m.CandidateRejected('unknown hierarchical module '+name)
        visiting.add(name);module=modules[name]
        if module.get('memories') or module.get('processes'):raise m.CandidateRejected('behavioral memory/process in structural DAG')
        if any(module.get('attributes',{}).get(k) not in (None,0,'0','00000000000000000000000000000000') for k in ('blackbox','whitebox')):
            raise m.CandidateRejected('user hierarchy cannot be a black/white box')
        for cell in module.get('cells',{}).values():
            typ=cell['type']
            if typ=='$scopeinfo':continue
            if typ not in metadata:visit(typ)
        visiting.remove(name);done.add(name);order.append(name)
    visit(top);return order


def normalize(document,config,metadata,timing):
    top=config.get('top','dut');order=reachable(document,top,metadata)
    rename={name:(top if name==top else '__module_'+str(i)) for i,name in enumerate(order)}
    out={};initial={};origins={};expanded={};states={}
    for old in order:
        source=document['modules'][old];name=rename[old]
        library={n:c for n,c in source.get('cells',{}).items() if c['type'] in metadata}
        local=copy.copy(source);local['cells']=library
        localconfig=copy.copy(config);localconfig['top']=old
        localconfig['ports']=config['ports'] if old==top else {n:{'direction':p['direction'],'width':len(p['bits']),'offset':p.get('offset',0),'upto':p.get('upto',0)} for n,p in source['ports'].items()}
        normalized,init,origin=m.normalize_flat({'modules':{old:local}},localconfig,metadata,timing)
        module=normalized['modules'][old];counter=collections.Counter(c['type'] for c in library.values());statecounter=collections.Counter((v['type'],v['INIT_Q']) for v in init.values())
        prefix='h_';hier=[(n,c) for n,c in sorted(source.get('cells',{}).items()) if c['type'] not in metadata and c['type']!='$scopeinfo']
        while any(prefix+str(i) in module['ports'] or prefix+str(i) in module['cells'] for i in range(len(hier))):prefix+='_' 
        for index,(oldcell,cell) in enumerate(hier):
            if cell.get('parameters'):raise RuntimeError('trusted hierarchy elaboration retained a parameterized nonlibrary instance')
            child=rename[cell['type']];childports=out[child]['ports'];connections={};directions={}
            if set(cell['connections'])-set(childports):raise m.CandidateRejected('unknown hierarchical instance port')
            for pin,port in childports.items():
                bits=cell['connections'].get(pin,[])
                if not bits and port['direction']=='output':continue
                if len(bits)!=len(port['bits']):raise m.CandidateRejected('missing/empty/wrong-width hierarchy input or connected output')
                if cell.get('port_directions',{}).get(pin)!=port['direction']:raise m.CandidateRejected('hierarchy port direction mismatch')
                connections[pin]=bits;directions[pin]=port['direction']
            new=prefix+str(index);module['cells'][new]={'hide_name':0,'type':child,'parameters':{},'attributes':{},'port_directions':directions,'connections':connections};origin[new]=oldcell
            counter.update(expanded[child]);statecounter.update(states[child])
        out[name]=module;initial[name]=init;origins[name]={'original_module':old,'cells':origin};expanded[name]=counter;states[name]=statecounter
    return {'creator':'trusted fixed-library preserve-hierarchy DAG; no flatten/synthesis/remapping','modules':out},initial,origins,expanded[rename[top]],states[rename[top]],order


def boundary_audit(graph,metadata):
    """Compose aliases and actual driver kinds without flattening leaves."""
    modules=graph['modules'];summary={};proof={}
    roots=set(modules)-{c['type'] for v in modules.values() for c in v['cells'].values() if c['type'] in modules}
    # normalize writes definitions in child-before-parent order.
    for module_name,module in modules.items():
        union=Union();drivers=collections.defaultdict(dict);required=set();childgroups=[]
        for cell_name,cell in module['cells'].items():
            if cell['type'] in metadata:continue
            child=summary[cell['type']]
            for group in child:
                values=[]
                for port,index in group['ports']:
                    bits=cell['connections'].get(port,[])
                    if bits:values.append(bits[index])
                if not values:continue
                for bit in values[1:]:union.join(values[0],bit)
                if group.get('literal') is not None:union.join(values[0],group['literal'])
                childgroups.append((cell_name,group,values[0]))
        for port,desc in module['ports'].items():
            for index,bit in enumerate(desc['bits']):
                root=union.find(bit)
                if desc['direction']=='input':
                    if not isinstance(root,int):raise m.CandidateRejected('input-only top/module port tied to a literal constant')
                    drivers[root][('port',port,index)]=('input',1)
                elif desc['direction']=='inout':drivers[root][('port',port,index)]=('external',1)
                elif module_name in roots:required.add(root)
        for cell_name,cell in module['cells'].items():
            if cell['type'] not in metadata:
                for port,bits in cell['connections'].items():
                    if cell['port_directions'][port] in ('input','inout'):required.update(union.find(bit) for bit in bits)
                continue
            meta=metadata[cell['type']]
            for pin,bits in cell['connections'].items():
                direction=meta['pins'][pin]['direction']
                for bit in bits:
                    root=union.find(bit)
                    if direction in ('input','inout'):required.add(root)
                    if direction in ('output','inout'):
                        if not isinstance(root,int):raise m.CandidateRejected('cell output connected to a literal constant through hierarchy')
                        drivers[root][('leaf',cell_name,pin)]=('tri' if meta['pins'][pin].get('three_state') else 'push',1)
        for cell_name,group,bit in childgroups:
            root=union.find(bit)
            if group['push']:
                if not isinstance(root,int):raise m.CandidateRejected('hierarchy output driver connected to literal rail')
                drivers[root][('child-push',cell_name,group['group'])]=('push',group['push'])
            if group['tri']:
                if not isinstance(root,int):raise m.CandidateRejected('hierarchy tristate driver connected to literal rail')
                drivers[root][('child-tri',cell_name,group['group'])]=('tri',group['tri'])
        for bit in required:
            if isinstance(bit,int) and not drivers.get(bit):raise m.CandidateRejected('undriven consumed module net '+module_name+'/'+str(bit))
        totals={}
        for bit,items in drivers.items():
            count=collections.Counter()
            for kind,multiplicity in items.values():count[kind]+=multiplicity
            if count['input']>1 or count['input'] and (count['push'] or count['tri']):raise m.CandidateRejected('input-only port shorted to another driver through hierarchy')
            if count['push']>1 or count['push'] and count['tri']:raise m.CandidateRejected('multiple push-pull/mixed drivers through hierarchy')
            totals[bit]=count
        groups=collections.defaultdict(list)
        for port,desc in module['ports'].items():
            for index,bit in enumerate(desc['bits']):groups[union.find(bit)].append((port,index))
        output=[]
        for root,ports in groups.items():
            count=totals.get(root,{})
            output.append({'group':str(root),'ports':ports,'push':count.get('push',0),'tri':count.get('tri',0),'literal':root if isinstance(root,str) else None})
        summary[module_name]=output
        proof[module_name]={'port_alias_groups':len(output),'connected_nets_with_drivers':len(totals),
                            'no_unknown_or_implicit_drivers':True,'multiple_pushpull_input_shorts_rejected':True,
                            'native_global_comb_loop_check_required_for_AD':True}
    return proof


def write_views(graph,initial,work):
    for mode in ('functional','physical'):
        with (work/(mode+'.v')).open('w') as stream:
            for name,module in graph['modules'].items():
                stream.write(m.render({'modules':{name:module}},initial[name],mode=='functional'))


def export_mapped_oracle(config_path,mapped_json,work,result_path):
    """Preserve a completed mapped hierarchy and declare its actual Q startup."""
    work=Path(work);result={'format':'chip-mapped-oracle-netlist-export-v1','status':'infrastructure_error','mapping_executed':False,'hierarchy_policy':'preserve_dag'}
    try:
        config=json.loads(Path(config_path).read_text());timing=m.trusted(config)
        contract=json.loads(Path(config['model_contract']['path']).read_text());config['init_cells']=contract['INIT_Q_supported_cell_types']
        if contract['simulation_model_sha256']!=config['functional_model']['sha256'] or contract['liberty_sha256']!=config['liberty']['sha256']:raise RuntimeError('fixed model/library contract mismatch')
        metadata=m.external_metadata(config,timing.liberty_metadata(Path(config['liberty']['path']).read_text()));supported=set(contract['supported_cell_types'])
        source_sha=m.sha(mapped_json);document=json.loads(Path(mapped_json).read_text());order=reachable(document,config.get('top','dut'),metadata);transport=[]
        for module_name in order:
            module=document['modules'][module_name];known={}
            for name,net in module.get('netnames',{}).items():
                value=net.get('attributes',{}).get('init')
                if value is not None:
                    if any(ch in '01' for ch in value): raise RuntimeError('mapped source has artificial known initial state; real pin initialization required')
                    if not isinstance(value,str) or len(value)!=len(net['bits']):raise RuntimeError('malformed source init alias')
                    for bit,ch in zip(net['bits'],value[::-1]):
                        if ch not in '01':continue
                        if bit in known and known[bit]!=ch:raise RuntimeError('source init alias conflict')
                        known[bit]=ch
                net['attributes']={}
            for cell_name,cell in module.get('cells',{}).items():
                typ=cell['type']
                if typ not in metadata:continue
                if typ not in supported:raise RuntimeError('completed map leaf lacks the fixed functional model: '+typ)
                if cell.get('parameters'):raise RuntimeError('mapped source library parameters require separate origin audit')
                meta=metadata[typ];state=meta.get('ff',meta.get('latch'))
                if state is None:continue
                evidence=[];values=[]
                for pin,bits in cell['connections'].items():
                    if not bits or meta['pins'][pin]['direction']!='output' or bits[0] not in known:continue
                    expr=meta['pins'][pin].get('function')
                    if not expr:continue
                    def evaluate(value):
                        def lookup(name):
                            if name==state['variables'][0]:return value
                            if len(state['variables'])>1 and name==state['variables'][1]:return not value
                            raise ValueError('not a pure storage output')
                        return timing.bool_function(expr,lookup)
                    try:low,high=evaluate(False),evaluate(True)
                    except ValueError:continue
                    if low==high:continue
                    out=known[bits[0]];q=out if high else str(1-int(out));values.append(q);evidence.append({'pin':pin,'bit':bits[0],'declared_output_init':out,'effective_Q_init':q})
                if len(set(values))>1:raise RuntimeError('mapped Q/QN startup conflict')
                value=values[0] if values else 'x'
                if value!='x' and typ not in config['init_cells']:raise RuntimeError('known state lacks qualified INIT_Q support: '+typ)
                if typ in config['init_cells']:cell['parameters']={'INIT_Q':value}
                transport.append({'original_module':module_name,'original_cell':cell_name,'type':typ,'INIT_Q':value,'source_evidence':evidence,'no_default_zero_fill':True})
        graph,initial,origin,cells,states,order=normalize(document,config,metadata,timing);del document
        driver=boundary_audit(graph,metadata)
        if work.exists():raise RuntimeError('new DAG oracle export work required')
        work.mkdir(parents=True,mode=0o700);write_views(graph,initial,work)
        (work/'oracle.v').write_bytes((work/'functional.v').read_bytes())
        m.dump(work/'migration-hardware.json',graph);m.dump(work/'migration-initial-state.json',{'format':'chip-effective-init-hierarchy-v1','top':config.get('top','dut'),'modules':initial,'expanded_state_counts':[{'type':typ,'INIT_Q':value,'count':count} for (typ,value),count in sorted(states.items())]})
        m.dump(work/'source-init-transport.json',transport);m.dump(work/'cell-origin.json',origin);m.dump(work/'driver-proof.json',driver)
        if m.sha(mapped_json)!=source_sha:raise RuntimeError('completed mapped source changed')
        result.update(status='exported_not_F_qualified',source_mapped_json=m.artifact(mapped_json),oracle_netlist=m.artifact(work/'oracle.v'),source_model_contract=m.artifact(config['model_contract']['path']),
                      exporter_sha256=m.sha(__file__),module_count=len(graph['modules']),definition_cell_count=sum(len(v['cells']) for v in graph['modules'].values()),cell_count=sum(cells.values()),cell_counts=dict(sorted(cells.items())),
                      state_count=sum(states.values()),known_state_count=sum(count for (typ,value),count in states.items() if value!='x'),source_init_transport=m.artifact(work/'source-init-transport.json'),
                      hierarchy_flattened=False,projection='Only per-definition structural aliases/INIT metadata normalized. Repeated instances retain full exact multiplicity and state. No raw RTL, synthesis, optimization, ABC or hierarchy flatten executed.',
                      next='Use oracle.v through the same preserve_dag intake, then actual complete original F. No prior generic F or partial P case extrapolation.')
        code=0
    except Exception as exc:result.update(error_type=type(exc).__name__,error=str(exc));code=3
    m.dump(result_path,result);return code


def intake(config_path,files,work,result_path,source_root=None):
    work=Path(work);result={'format':'chip-fixedlib-netlist-intake-v1','status':'infrastructure_error','mapping_executed':False,'hierarchy_policy':'preserve_dag'}
    try:
        config=json.loads(Path(config_path).read_text());timing=m.trusted(config);metadata=m.external_metadata(config,timing.liberty_metadata(Path(config['liberty']['path']).read_text()))
        contract=json.loads(Path(config['model_contract']['path']).read_text())
        if contract['simulation_model_sha256']!=config['functional_model']['sha256'] or contract['liberty_sha256']!=config['liberty']['sha256']:raise RuntimeError('model/library contract mismatch')
        supported=set(contract['supported_cell_types']);config['init_cells']=contract['INIT_Q_supported_cell_types']
        files=[Path(p).resolve() for p in files];root=Path(source_root).resolve() if source_root else Path(os.path.commonpath([str(p.parent) for p in files]))
        sources=[(p,p.read_bytes()) for p in files]
        if any(not p.is_relative_to(root) for p,data in sources):raise RuntimeError('snapshot member outside root')
        try:modules=m.syntax.validate_sources([(p,data.decode('utf-8')) for p,data in sources],metadata,config.get('top','dut'))
        except (m.syntax.NetlistSyntaxError,UnicodeError) as exc:raise m.CandidateRejected(str(exc))
        for module in modules.values():
            for cell in module['instances']:
                if cell['type'] in metadata:
                    if cell['type'] not in supported:raise m.CandidateRejected('fixed cell lacks model')
                    if cell['parameters'] and (cell['type'] not in config['init_cells'] or len(cell['parameters'])!=1 or cell['parameters'][0][0]!='INIT_Q'):raise m.CandidateRejected('invalid fixed-cell initialization parameter')
        seen=set();visiting=set()
        def visit(name):
            if name in visiting:raise m.CandidateRejected('recursive submitted hierarchy')
            if name in seen:return
            visiting.add(name)
            for child in modules[name]['instances']:
                if child['type'] in modules:visit(child['type'])
            visiting.remove(name);seen.add(name)
        try:
            for name in modules:visit(name)
        except RecursionError as exc:raise m.CandidateRejected('hierarchy nesting exceeds parser limit') from exc
        if work.exists():raise RuntimeError('new DAG intake work required')
        work.mkdir(parents=True,mode=0o700);(work/'submitted').mkdir();records=[]
        for i,(p,data) in enumerate(sources):
            path=work/'submitted'/(str(i)+'.v');path.write_bytes(data);records.append({'member':p.relative_to(root).as_posix(),'transport_member':str(i)+'.v','sha256':m.sha(path)})
        census=m.load(HERE/'source_census.py','fixedlib_dag_source_census')
        census_info=census.prepare(sources,modules,work,m,config.get('top','dut'));reader_records=census_info['reader_records']
        stubs=work/'fixed-library-stubs.v';stubs.write_text(m.blackbox_stubs({n:metadata[n] for n in supported},config['init_cells']))
        commands=['read_verilog -sv -lib '+json.dumps(str(stubs.resolve()))]
        commands.extend('read_verilog -sv '+json.dumps(str((work/'reader'/(str(i)+'.v')).resolve())) for i in range(len(sources)))
        commands+=['hierarchy -check -top '+m.identifier(config.get('top','dut')),'check','write_json hierarchy.json','stat -liberty '+json.dumps(config['liberty']['path'])]
        (work/'intake.ys').write_text('\n'.join(commands)+'\n')
        try:timing.launch([config['yosys']['path'],'-Q','-T','-s','intake.ys'],work,work/'yosys.log',config['limits'])
        except Exception as exc:
            if isinstance(exc,timing.MeasurementError) and 'tool failed (1)' in str(exc):
                import re
                errors=re.findall(r'(?m)^(?:[^\n]+?:\d+: )?ERROR: (.+)$',(work/'yosys.log').read_text(errors='replace'))
                if errors and not any(re.search(r'bad_alloc|out of memory|Assertion[^\n]*failed|Assert[^\n]*failed|internal error|allocation failed',e,re.I) for e in errors):raise m.CandidateRejected(errors[-1])
            raise
        raw=json.loads((work/'hierarchy.json').read_text())
        scalar_queries=census.query(config,work,timing,census_info,m)
        source_proof,source_cells=census.verify(raw,scalar_queries,modules,census_info,metadata,config,work,m)
        m.dump(work/'source-census-proof.json',source_proof)
        graph,initial,origin,cells,states,order=normalize(raw,config,metadata,timing)
        if cells!=source_cells:raise RuntimeError('normalized DAG differs from the independent original source instance census')
        del raw;driver_proof=boundary_audit(graph,metadata)
        m.dump(work/'hardware.json',graph);m.dump(work/'initial-state.json',{'format':'chip-effective-init-hierarchy-v1','top':config.get('top','dut'),'modules':initial,'expanded_state_counts':[{'type':t,'INIT_Q':v,'count':count} for (t,v),count in sorted(states.items())]});m.dump(work/'cell-origin.json',origin);m.dump(work/'driver-proof.json',driver_proof)
        write_views(graph,initial,work);roundtrip={};executed=[[config['yosys']['path'],'-Q','-T','-s','intake.ys'],[config['yosys']['path'],'-Q','-T','-s','source-constant-queries.ys']]
        for mode in ('functional','physical'):
            script=work/(mode+'-roundtrip.ys');script.write_text('read_verilog -sv -lib '+json.dumps(str(stubs.resolve()))+'\nread_verilog -sv '+json.dumps(str((work/(mode+'.v')).resolve()))+'\nhierarchy -check -top '+m.identifier(config.get('top','dut'))+'\ncheck\nwrite_json '+mode+'-roundtrip.json\n')
            argv=[config['yosys']['path'],'-Q','-T','-s',script.name];timing.launch(argv,work,work/(mode+'-roundtrip.log'),config['limits']);executed.append(argv)
            back=json.loads((work/(mode+'-roundtrip.json')).read_text());proof={}
            for name,module in graph['modules'].items():proof[name]=m.roundtrip_check({'modules':{name:module}},back,initial[name],mode=='functional')
            roundtrip[mode]={'all_cells_types_pins_clocks_ports_constants_equal':True,'effective_INIT_Q_equal':mode=='functional','module_proofs':proof,'synthesis_or_remapping_executed':False};del back
        m.dump(work/'projection-proof.json',roundtrip)
        for p,data in sources:
            if m.sha(p)!=hashlib.sha256(data).hexdigest():raise RuntimeError('snapshot source changed')
        names=('intake.ys','yosys.log','fixed-library-stubs.v','hierarchy.json','hardware.json','initial-state.json','cell-origin.json','driver-proof.json','functional.v','physical.v','functional-roundtrip.ys','functional-roundtrip.log','functional-roundtrip.json','physical-roundtrip.ys','physical-roundtrip.log','physical-roundtrip.json','projection-proof.json')
        result.update(status='accepted',submitted_netlist_sha256=hashlib.sha256(m.canonical(records)).hexdigest(),source_files=records,
                      hardware_graph_sha256=m.sha(work/'hardware.json'),initial_state_sha256=m.sha(work/'initial-state.json'),functional_netlist_sha256=m.sha(work/'functional.v'),physical_netlist_sha256=m.sha(work/'physical.v'),
                      library_sha256=config['liberty']['sha256'],functional_model_sha256=config['functional_model']['sha256'],fixed_cell_model_sha256=config['functional_model']['sha256'],functional_model_source_sha256=config['functional_model']['sha256'],model_contract_sha256=config['model_contract']['sha256'],
                      intake_engine_sha256=m.sha(HERE/'netlist_intake.py'),grammar_sha256=m.sha(HERE/'structural_verilog.py'),dag_engine_sha256=m.sha(__file__),config_sha256=m.sha(config_path),
                      ports=graph['modules'][config.get('top','dut')]['ports'],cell_counts=dict(sorted(cells.items())),cell_count=sum(cells.values()),definition_cell_count=sum(len(v['cells']) for v in graph['modules'].values()),module_count=len(graph['modules']),
                      state_count=sum(states.values()),hierarchy_multiplicity_checked=True,hierarchy_flattened=False,driver_check=driver_proof,
                      functional_physical_connection_projection=roundtrip,structural_passes=['read_verilog','hierarchy','check','write_json','stat'],executed_argv=executed,artifacts={name:m.artifact(work/name) for name in names})
        result['source_census_engine_sha256']=m.sha(HERE/'source_census.py')
        result['source_instance_census']=source_proof
        for item in ('source-constant-queries.v','source-constant-queries.ys','source-constant-queries.json','source-constant-queries.log','source-census-input.json','source-census-proof.json'):result['artifacts'][item]=m.artifact(work/item)
        result['reader_projection']={'format':'chip-positive-structural-token-reader-v2','records':reader_records}
        result['artifacts']['reader-projection.json']=m.artifact(work/'reader-projection.json')
        for i in range(len(sources)):
            result['artifacts']['reader/'+str(i)+'.v']=m.artifact(work/'reader'/(str(i)+'.v'))
            result['artifacts']['reader-original-tokens/'+str(i)+'.v']=m.artifact(work/'reader-original-tokens'/(str(i)+'.v'))
            result['artifacts']['submitted/'+str(i)+'.v']=m.artifact(work/'submitted'/(str(i)+'.v'))
        result['intake_id']=hashlib.sha256(m.canonical(result)).hexdigest();code=0
    except m.CandidateRejected as exc:result.update(status='candidate_rejected',error=str(exc));code=2
    except Exception as exc:result.update(status='infrastructure_error',error_type=type(exc).__name__,error=str(exc));code=3
    m.dump(result_path,result);return code
