"""CST-origin instance census; native constant queries only evaluate range/INIT metadata.

The independent positive grammar decides which source instances exist. A
separate gate-free query keeps exact typed parameter/local declarations and
per-edge overrides, asking the pinned native elaborator only for their original range
range bounds and INIT values. It never supplies the hardware instance list.
"""
import collections
import itertools
import json
from pathlib import Path

MODULE_TAG='__chip_intake_source_module'
DECL_TAG='__chip_intake_source_declaration'


def number(value):
    if isinstance(value,int):return value
    if not isinstance(value,str) or not value or set(value)-set('01'):
        raise RuntimeError('missing/unknown private source-origin tag')
    return int(value,2)


def expr(node):
    kind=node[0]
    if kind=='number':return node[1]
    if kind=='name':return '\\'+node[1]+' '
    if kind=='unary':return '('+node[1]+' '+expr(node[2])+')'
    if kind=='binary':return '('+expr(node[2])+' '+node[1]+' '+expr(node[3])+')'
    if kind=='ternary':return '('+expr(node[1])+' ? '+expr(node[2])+' : '+expr(node[3])+')'
    if kind=='call':return node[1]+'('+expr(node[2])+')'
    if kind=='concat':return '{'+','.join(expr(n) for n in node[1])+'}'
    if kind=='repeat':return '{'+expr(node[1])+'{'+expr(node[2])+'}}'
    if kind=='select':return expr(node[1])+'['+''.join(n if isinstance(n,str) else expr(n) for n in node[2])+']'
    raise RuntimeError('unrecognized already-positive constant expression')


def prepare(sources,modules,work,m,top):
    """Generate native-only metadata tags and independent scalar query source."""
    work=Path(work);(work/'reader').mkdir();(work/'reader-original-tokens').mkdir()
    names=list(modules);ids={name:i+1 for i,name in enumerate(names)};by_id={i:n for n,i in ids.items()}
    declarations={};serial=0;injections=collections.defaultdict(dict)
    query_names={name:'__chip_scalar_query_'+str(ids[name]) for name in names};query=[];descriptors={};reader=[]
    for name,module in modules.items():
        file_index=module['source_file_index'];tag=['(*',MODULE_TAG,'=',str(ids[name]),'*)']
        injections[file_index][module['module_token_index']]=tag
        local={}
        for inst in module['instances']:
            pos=inst['declaration_token_index']
            if pos not in local:
                serial+=1;local[pos]=serial
                injections[file_index][pos]=['(*',DECL_TAG,'=',str(serial),'*)']
        declarations[name]=local
        prefix='__chip_query_'
        while any(n.startswith(prefix) for n in module['parameters']):prefix+='_' 
        live=prefix+'alive';qname=query_names[name]
        headers=[' '.join(d['tokens']) for d in module['parameter_declarations'] if d['header']]
        query.append('(* '+MODULE_TAG+'='+str(ids[name])+' *) module '+qname+(' #('+','.join(headers)+')' if headers else '')+'(output '+live+');')
        query.extend(' '.join(d['tokens']) for d in module['parameter_declarations'] if not d['header'])
        query.append('assign '+live+" = 1'b0;")
        records=[];scalar_cache={}
        for i,inst in enumerate(module['instances']):
            item={'source_instance_index':i,'name':inst['name'],'type':inst['type'],'declaration_id':local[inst['declaration_token_index']],'bounds':[],'link':None,'init_query':None,'original_array_ranges_AST':inst['array_ranges'],'original_parameter_override_tokens':inst['parameter_tokens']}
            for j,dim in enumerate(inst['array_ranges']):
                key=('range',tuple(dim['left_tokens']),tuple(dim['right_tokens']))
                if key not in scalar_cache:
                    wire=prefix+'range_'+str(len(scalar_cache))
                    # Preserve original range context. Converting an unbased
                    # literal via an integer parameter can propagate fill bits
                    # and differs from native instance-array range evaluation.
                    query.append('(* keep = 1 *) wire ['+' '.join(dim['left_tokens'])+':'+' '.join(dim['right_tokens'])+'] '+wire+';')
                    scalar_cache[key]=wire
                item['bounds'].append({'range_wire':scalar_cache[key]})
            if inst['type'] in modules:
                link=prefix+'link_'+str(i);item['link']=link
                query.append(query_names[inst['type']]+' '+' '.join(inst['parameter_tokens'])+' '+link+'();')
            else:
                for key,value in inst['parameters']:
                    if key=='INIT_Q':
                        key=('init',json.dumps(value,separators=(',',':')))
                        if key not in scalar_cache:
                            q=prefix+'init_'+str(len(scalar_cache));query.append('parameter '+q+' = '+expr(value)+';');scalar_cache[key]=q
                        item['init_query']=scalar_cache[key]
            records.append(item)
        query.append('endmodule')
        descriptors[name]={'original_parameter_declarations':module['parameter_declarations'],'module_id':ids[name],'query_module':qname,'source_parameters':[n for d in module['parameter_declarations'] if d['kind']!='localparam' for n in d['names']],'instances':records}
    for index,(path,data) in enumerate(sources):
        tokens=m.syntax.lex(data.decode('utf-8'),str(path));plain=' '.join(tokens)+'\n'
        if m.syntax.lex(plain,'source-census-plain')!=tokens:raise RuntimeError('positive source tokens changed')
        tagged=[]
        for i,token in enumerate(tokens):tagged.extend(injections[index].get(i,[]));tagged.append(token)
        text=' '.join(tagged)+'\n'
        if m.syntax.lex(text,'source-census-tagged')!=tagged:raise RuntimeError('native source annotation changed a token')
        dest=work/'reader'/(str(index)+'.v');dest.write_bytes(text.encode());original=work/'reader-original-tokens'/(str(index)+'.v');original.write_bytes(plain.encode())
        reader.append({'index':index,'source_sha256':m.sha(work/'submitted'/(str(index)+'.v')),'reader_source':m.artifact(dest),'unannotated_tokens':m.artifact(original),'token_count':len(tokens),'positive_grammar_token_sequence_equal_except_private_origin_attributes':True,'injected_attributes_only':[MODULE_TAG,DECL_TAG]})
    (work/'source-constant-queries.v').write_text('\n'.join(query)+'\n')
    info={'format':'chip-independent-source-instance-census-v1','source_modules':descriptors,'module_ids':by_id,'query_top':query_names[top],'reader_records':reader,'constant_queries_only':'No fixed-library cells or gate behavior. Original wire-range contexts avoid unsized-fill integer casts. Exact typed param/local declarations and per-edge overrides; one representative user-hierarchy link per source instance record, without physical arrays.'}
    m.dump(work/'source-census-input.json',info);m.dump(work/'reader-projection.json',{'format':'chip-positive-structural-token-reader-v2','records':reader,'source_census':m.artifact(work/'source-census-input.json'),'private_attributes_nonfunctional':True})
    return info


def query(config,work,core,info,m):
    lines=['read_verilog -sv -noautowire '+json.dumps(str((work/'source-constant-queries.v').resolve())), 'hierarchy -check -top '+info['query_top'],'write_json source-constant-queries.json']
    (work/'source-constant-queries.ys').write_text('\n'.join(lines)+'\n')
    core.launch([config['yosys']['path'],'-Q','-T','-s','source-constant-queries.ys'],work,work/'source-constant-queries.log',config['limits'])
    return json.loads((work/'source-constant-queries.json').read_text())


def verify(actual,queries,modules,info,metadata,config,work,m):
    """Match every independently listed source instance to one native cell."""
    source=info['source_modules'];actual_modules=actual['modules'];query_modules=queries['modules'];memo={};rows=[]
    def integer(value):
        if not isinstance(value,str) or len(value)!=32 or set(value)-set('01'):
            raise m.CandidateRejected('source instance array bound is not a known supported native integer')
        n=int(value,2);return n-(1<<32) if n&(1<<31) else n
    def visit(real_name,query_name,source_name):
        key=(real_name,query_name,source_name)
        if key in memo:return memo[key].copy()
        real=actual_modules[real_name];query=query_modules[query_name];record=source[source_name]
        if number(real.get('attributes',{}).get(MODULE_TAG))!=record['module_id'] or number(query.get('attributes',{}).get(MODULE_TAG))!=record['module_id']:
            raise RuntimeError('untrusted source-module specialization association')
        rp=real.get('parameter_default_values',{});qp=query.get('parameter_default_values',{})
        for name in record['source_parameters']:
            if name not in rp or name not in qp or rp[name]!=qp[name]:raise RuntimeError('source/native typed parameter specialization differs: '+source_name+'/'+name)
        expected={};counter=collections.Counter();query_links=set()
        for inst in record['instances']:
            dims=[]
            for bound in inst['bounds']:
                net=query.get('netnames',{}).get(bound['range_wire'])
                if not isinstance(net,dict) or not isinstance(net.get('bits'),list) or not net['bits']:
                    raise RuntimeError('native constant-range query omitted its original range')
                width=len(net['bits']);offset=net.get('offset',0);upto=net.get('upto',0)
                if not isinstance(offset,int) or upto not in (0,1):raise RuntimeError('invalid native range metadata')
                lo,hi=(offset,offset+width-1) if upto else (offset+width-1,offset)
                dims.append(range(lo,hi+(1 if hi>=lo else -1),1 if hi>=lo else -1))
            indices=itertools.product(*dims) if dims else [()]
            for index in indices:
                # Build the native encoding from the complete source identifier
                # and evaluated tuple; never split/guess native names or hdlname.
                name=inst['name']+''.join('['+str(i)+']' for i in index)
                if name in expected:raise m.CandidateRejected('source instance names collide in the fixed native array representation')
                expected[name]=(inst,index)
            if inst['link']:query_links.add(inst['link'])
        if set(query.get('cells',{}))!=query_links:raise RuntimeError('constant-only source query lost or added a hierarchy link')
        cells={name:cell for name,cell in real.get('cells',{}).items() if cell['type']!='$scopeinfo' or DECL_TAG in cell.get('attributes',{})}
        if set(cells)!=set(expected):
            missing=sorted(set(expected)-set(cells));extra=sorted(set(cells)-set(expected));raise RuntimeError('native hardware differs from explicit source instance census: '+source_name+' missing='+str(missing[:8])+' extra='+str(extra[:8]))
        for name,(inst,index) in expected.items():
            cell=cells[name]
            if number(cell.get('attributes',{}).get(DECL_TAG))!=inst['declaration_id']:raise RuntimeError('native instance declaration origin mismatch')
            if inst['type'] in modules:
                child=query['cells'][inst['link']]
                if cell['type'] not in actual_modules or child['type'] not in query_modules:raise RuntimeError('source user hierarchy became an unknown/opaque leaf')
                counter.update(visit(cell['type'],child['type'],inst['type']))
            else:
                if cell['type']!=inst['type'] or cell['type'] not in metadata:raise RuntimeError('native leaf type differs from explicit source')
                if 'ff' in metadata[cell['type']] or 'latch' in metadata[cell['type']]:
                    expected_init=m.effective_init(qp[inst['init_query']]) if inst['init_query'] else 'x';actual_init=m.effective_init(cell.get('parameters',{}).get('INIT_Q','x'))
                    if expected_init!=actual_init:raise RuntimeError('native INIT_Q differs from original typed source expression')
                counter[cell['type']]+=1
        rows.append({'native_module':real_name,'query_specialization':query_name,'source_module_id':record['module_id'],'direct_source_instances_after_arrays':len(expected),'native_direct_cells':len(cells),'expanded_library_leaf_counts':dict(sorted(counter.items())),'all_named_instances_indices_types_effective_INIT_Q_and_parameter_contexts_match':True})
        memo[key]=counter;return counter.copy()
    counter=visit(config.get('top','dut'),info['query_top'],config.get('top','dut'))
    proof={'format':'chip-independent-source-instance-census-proof-v1','passed':True,'source_census_input':m.artifact(Path(work)/'source-census-input.json'),'rows':rows,'expanded_library_leaf_counts':dict(sorted(counter.items())),'expanded_library_leaf_count':sum(counter.values()),'constant_elaboration_scope':'Pinned native evaluator only solves original range metadata/typed contexts from a separate source-CST-generated gate-free query. It does not decide the original hardware instance list.','original_source_origin_uses_private_nonspellable_attributes':True,'source_hdlname_and_src_not_trusted_for_association':True}
    return proof,counter
