"""Transfer only explicit mapped-JSON init to FF simulation parameters.

The standard cell graph remains unchanged. Unknown init remains X. A second
Yosys read validates every canonical emitted cell connection against the exact
original mapped JSON, without synthesis, mapping or optimization passes.
"""
import collections
import hashlib
import json
from pathlib import Path
import re

SUPPORTED_FF = ('DFF_X1','DFFR_X1','DFFS_X1')
SUPPORTED_LATCH = ('DLH_X1','DLH_X2','DLL_X1','DLL_X2')
SUPPORTED = SUPPORTED_FF + SUPPORTED_LATCH

def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,indent=2,sort_keys=True)+'\n')
def ident(n):
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*',n):raise ValueError('unsupported mapped identifier '+n)
    return n

def sequential_types(liberty_text):
    """Classify every stateful cell in this fixed Liberty, including unsupported ones."""
    starts=list(re.finditer(r'(?m)^\s*cell\s*\(\s*"?([A-Za-z_][A-Za-z0-9_$]*)"?\s*\)\s*\{',liberty_text));result={}
    for index,match in enumerate(starts):
        body=liberty_text[match.end():starts[index+1].start() if index+1<len(starts) else len(liberty_text)]
        state=re.search(r'(?m)^\s*(ff|latch|statetable)\s*\(',body)
        if state:result[match[1]]=state[1]
    if not result:raise ValueError('fixed Liberty declares no recognized stateful cells')
    return result

def declared_states(mod,kinds):
    known={}
    for net in mod['netnames'].values():
        init=net.get('attributes',{}).get('init')
        if init is None:continue
        if len(str(init))!=len(net['bits']):raise ValueError('non-bitstring mapped init')
        for bit,ch in zip(net['bits'],str(init)[::-1]):
            if ch not in '01':continue
            if bit in known and known[bit]!=ch:raise ValueError('conflicting mapped init aliases')
            known[bit]=ch
    states={}
    for index,(old,cell) in enumerate(sorted(mod['cells'].items())):
        typ=cell['type']
        if typ not in kinds:continue
        if typ not in SUPPORTED:raise ValueError('stateful init model unsupported: '+typ+' ('+kinds[typ]+')')
        q=known.get(cell['connections'].get('Q',[None])[0]);qn=known.get(cell['connections'].get('QN',[None])[0])
        if q is not None and qn is not None and q==qn:raise ValueError('Q/QN init contradiction')
        states['c_'+str(index)]=q if q is not None else str(1-int(qn)) if qn is not None else 'x'
    return states

def init_model(source,dest):
    text=Path(source).read_text();counts={}
    for name in SUPPORTED:
        pattern=r'(module\s+'+name+r'\([^;]+;)(.*?)(endmodule)'
        found=list(re.finditer(pattern,text,re.S))
        if len(found)!=1:raise ValueError('ambiguous FF model '+name)
        m=found[0];body=m[2]
        rules=('assign Q = IQ;','assign IQN = ~_0_;')+ (('assign QN = IQN;',) if name in SUPPORTED_FF else ())
        for rule in rules:
            if rule not in body:raise ValueError('unrecognized FF state relation '+name)
        if name in SUPPORTED_LATCH:
            if name.startswith('DLH'):
                if len(re.findall(r'if \(G\) (?:IQ|_0_) = D;',body))!=2:raise ValueError('unrecognized positive latch enable')
            elif 'assign _1_ = ~GN;' not in body or len(re.findall(r'if \(_1_\) (?:IQ|_0_) = D;',body))!=2:raise ValueError('unrecognized negative latch enable')
        body,n=re.subn(r'\breg (IQ|_0_);',r'reg \1 = _POWER_INIT_Q;',body)
        if n!=2:raise ValueError('unrecognized duplicated FF state variables '+name)
        replacement=m[1]+"\n  parameter _POWER_INIT_Q = 1'bx;"+body+m[3]
        text=text[:m.start()]+replacement+text[m.end():];counts[name]=n
    Path(dest).write_text(text)
    return {'source_model_sha256':sha(source),'parameterized_model_sha256':sha(dest),'state_variables_per_type':counts,'default':'X, not zero','meaning':'simulation-only preservation of explicit mapped init, no physical power-on capability claimed'}

def prepare(spec,work,run):
    kinds=sequential_types(Path(spec['liberty']).read_text())
    model=work/'Nangate-functional-explicit-init.v';report={'format':'chip-explicit-mapped-init-transfer-v1','policy':'Only known 0/1 from exact mapped JSON net attributes; QN values inverted to Q; unknown states retain X. No reset/input changes.','model':init_model(spec['cell_model'],model),'roles':{}};netlists={};sidecars={}
    for role in spec.get('implementations', ('oracle','agent')):
        root=work/('prepare-'+role);root.mkdir(exist_ok=False);source=Path(spec['mapped_json'][role]);mod=json.loads(source.read_text())['modules']['dut']
        used={b for p in mod['ports'].values() for b in p['bits'] if isinstance(b,int)}
        used.update(b for c in mod['cells'].values() for bits in c['connections'].values() for b in bits if isinstance(b,int))
        inout_bits={}
        for port,p in mod['ports'].items():
            if p['direction']!='inout':continue
            width=len(p['bits']);offset=p.get('offset',0);upto=p.get('upto',0)
            for i,b in enumerate(p['bits']):
                if not isinstance(b,int) or b in inout_bits:raise ValueError('aliased/constant inout requires an explicit adapter')
                inout_bits[b]=ident(port) if width==1 else ident(port)+'['+str(offset+width-1-i if upto else offset+i)+']'
        def bit(b):
            if isinstance(b,int):return inout_bits.get(b,'n_'+str(b))
            if b in ('0','1','x','z'):return "1'b"+b
            raise ValueError('unsupported mapped bit')
        lines=['module dut('+', '.join(ident(n) for n in mod['ports'])+');']
        for name,p in mod['ports'].items():
            width=len(p['bits']);offset=p.get('offset',0);upto=p.get('upto',0)
            rng='' if width==1 else '['+str(offset if upto else offset+width-1)+':'+str(offset+width-1 if upto else offset)+'] '
            lines.append(p['direction']+' '+rng+ident(name)+';')
        lines += ['wire n_'+str(b)+';' for b in sorted(used) if b not in inout_bits]
        for name,p in mod['ports'].items():
            width=len(p['bits']);offset=p.get('offset',0);upto=p.get('upto',0)
            for i,b in enumerate(p['bits']):
                port=name if width==1 else name+'['+str(offset+width-1-i if upto else offset+i)+']'
                if p['direction']=='input':lines.append('assign '+bit(b)+' = '+port+';')
                elif p['direction']=='output':lines.append('assign '+port+' = '+bit(b)+';')
                elif p['direction']=='inout':pass
                else:raise ValueError('unsupported port direction')
        states=declared_states(mod,kinds)
        desired={};init_lines=[];uninitialized=[];ff_total=0;latch_total=0;init_values=collections.Counter();cell_origin={}
        for index,(old,c) in enumerate(sorted(mod['cells'].items())):
            name='c_'+str(index);typ=ident(c['type']);cell_origin[name]=old
            if c.get('parameters'):raise ValueError('mapped cell parameters require explicit support')
            for p,bits in c['connections'].items():
                if len(bits)!=1:raise ValueError('non-scalar standard-cell pin')
            lines.append(typ+' '+name+' ('+', '.join('.'+ident(pin)+'('+bit(bits[0])+')' for pin,bits in sorted(c['connections'].items()))+');')
            desired[name]={'type':typ,'connections':c['connections']}
            if name in states:
                ff_total+=int(typ in SUPPORTED_FF);latch_total+=int(typ in SUPPORTED_LATCH)
                value=states[name]
                if value=='x':uninitialized.append({'cell':name,'original_cell':old,'type':typ})
                else:init_lines.append('defparam u.'+name+"._POWER_INIT_Q = 1'b"+value+';');init_values[value]+=1
        lines.append('endmodule');netlist=root/'mapped-canonical.v';netlist.write_text('\n'.join(lines)+'\n');sidecar=root/'own-init.vh';sidecar.write_text('\n'.join(init_lines)+'\n')
        yosys=root/'validate.ys';yosys.write_text('read_liberty -lib '+json.dumps(spec['liberty'])+'\nread_verilog '+json.dumps(str(netlist))+'\nhierarchy -check -top dut\ncheck -assert\nwrite_json '+json.dumps(str(root/'roundtrip.json'))+'\n')
        run('validate-graph-'+role,[spec['yosys'],'-Q','-T','-s',str(yosys)],root,timeout=180)
        actual=json.loads((root/'roundtrip.json').read_text())['modules']['dut'];back={}
        for n,v in actual['netnames'].items():
            if re.fullmatch('n_[0-9]+',n):
                if len(v['bits'])!=1:raise ValueError('emitted scalar wire widened')
                b=v['bits'][0]
                if isinstance(b,int) and b in back and back[b]!=int(n[2:]):raise ValueError('emitter merged distinct source bits')
                if isinstance(b,int):back[b]=int(n[2:])
        for port,p in actual['ports'].items():
            for new,old in zip(p['bits'],mod['ports'][port]['bits']):
                if isinstance(new,int):
                    if new in back and back[new]!=old:raise ValueError('port aliases distinct original bits')
                    back[new]=old
        def original_bit(b):return back[b] if isinstance(b,int) else b
        if set(actual['cells'])!=set(desired):raise ValueError('physical cell count/name changed')
        for n,c in actual['cells'].items():
            con={p:[original_bit(b) for b in bs] for p,bs in c['connections'].items()}
            if c['type']!=desired[n]['type'] or con!=desired[n]['connections']:raise ValueError('cell connection/type differs from original mapped graph')
        if set(actual['ports'])!=set(mod['ports']):raise ValueError('physical port set changed')
        for n,p in actual['ports'].items():
            if p['direction']!=mod['ports'][n]['direction'] or [original_bit(b) for b in p['bits']]!=mod['ports'][n]['bits']:raise ValueError('port bit mapping changed')
        role_report={'source_original_mapped_verilog_sha256':sha(spec['netlists'][role]),'source_mapped_json_sha256':sha(source),'canonical_mapped_netlist_sha256':sha(netlist),'init_sidecar_sha256':sha(sidecar),'ff_count':ff_total,'explicit_init_ff_count':len(init_lines),'explicit_init_values':dict(init_values),'remaining_unknown_init_ff':[row for row in uninitialized if row['type'] in SUPPORTED_FF],'physical_graph_roundtrip':'all cells/types/port connections, top ports and bit identities equal exact original mapped JSON; no optimization/remapping','source_model_state_relation':'Q=IQ; QN=~_0_; both IQ and _0_ initialized to mapped Q value','yosys_validation_log':str(root/('validate-graph-'+role+'.log'))}
        role_report.update(stateful_cell_count=len(states),latch_count=latch_total,explicit_init_stateful_count=len(init_lines),declared_stateful_init_sha256=hashlib.sha256(json.dumps(states,sort_keys=True,separators=(',',':')).encode()).hexdigest(),remaining_unknown_init_stateful=uninitialized)
        role_report['explicit_init_ff_count']=sum(name in states and states[name]!='x' and desired[name]['type'] in SUPPORTED_FF for name in desired)
        write(root/'proof.json',role_report);write(root/'cell-origin.json',cell_origin);report['roles'][role]=role_report;netlists[role]=str(netlist);sidecars[role]=str(sidecar)
    write(work/'init-transfer-proof.json',report)
    return {'cell_model':str(model),'netlists':netlists,'init_sidecars':sidecars,'report':report}
