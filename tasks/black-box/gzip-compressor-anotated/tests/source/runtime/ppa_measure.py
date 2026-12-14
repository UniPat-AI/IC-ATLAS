#!/usr/bin/env python3
"""Trusted post-synthesis measurement. Run with python3 -B; never candidate config."""
import argparse

def _container_memory_bytes(fallback):
    """Container memory limit (cgroup v2 / v1), set by the harness from task.toml; sealed value only as fallback."""
    for _path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            _value = open(_path).read().strip()
        except OSError:
            continue
        if _value.isdigit() and 0 < int(_value) < (1 << 60):
            return int(_value)
    return fallback

import collections
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import subprocess
import sys

FORMAT = "chip-ppa-metrics-v1"
METHOD = "fixed-liberty-yosys-abc-opensta-domain-v2"

class MeasurementError(Exception):
    pass

class UnsupportedDesign(MeasurementError):
    pass

def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1048576), b""):
            h.update(block)
    return h.hexdigest()

def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def number(value, name, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise MeasurementError("invalid " + name)
    return value

def quote(value):
    # Tcl/Yosys braced literals, restricted to safe file and public identifier text.
    value = str(value)
    if any(c in value for c in '{}\\\n\r\x00'):
        raise MeasurementError("unsupported character in trusted path/identifier")
    return '{' + value + '}'

def yquote(value):
    return json.dumps(str(value))

def launch(argv, cwd, log, limits):
    def child_limits():
        resource.setrlimit(resource.RLIMIT_AS, (_container_memory_bytes(limits['memory_mb'] * 1048576),) * 2)
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        if hasattr(os, 'sched_setaffinity'):
            allowed = sorted(os.sched_getaffinity(0))
            os.sched_setaffinity(0, allowed[:limits['cpus']])
    env = {'PATH': '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin', 'HOME': str(cwd), 'LANG': 'C', 'LC_ALL': 'C', 'YOSYS_MAX_THREADS': str(limits['cpus']), 'OMP_NUM_THREADS': '1', 'OPENBLAS_NUM_THREADS': '1', 'PYTHONDONTWRITEBYTECODE': '1'}
    with open(log, 'wb') as out:
        process = subprocess.Popen(argv, cwd=cwd, stdout=out, stderr=subprocess.STDOUT, env=env, start_new_session=True, preexec_fn=child_limits)
        try:
            code = process.wait(timeout=limits['timeout_sec'])
        except BaseException:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()
            raise
    if code:
        raise MeasurementError(f"tool failed ({code}), see {log.name}")
    return log.read_text(errors='replace')

def liberty_cells(text):
    # Balanced-token scan: comments and quoted strings cannot change cell scopes.
    token = re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|[A-Za-z_][A-Za-z0-9_.$/\-]*|[{}():;]|[^\s]', re.S)
    tokens = [m.group() for m in token.finditer(text) if not m.group().startswith(('/*', '//'))]
    result = {}
    i = 0
    while i < len(tokens) - 4:
        if tokens[i] != 'cell' or tokens[i+1] != '(':
            i += 1
            continue
        name = tokens[i+2].strip('"')
        if tokens[i+3:i+5] != [')', '{']:
            raise MeasurementError('unsupported Liberty cell declaration')
        level, j, area = 1, i+5, None
        while j < len(tokens) and level:
            t = tokens[j]
            if t == '{': level += 1
            elif t == '}': level -= 1
            elif level == 1 and t == 'area' and tokens[j+1] == ':':
                k = j+2
                value = []
                while tokens[k] != ';':
                    value.append(tokens[k]); k += 1
                area = float(''.join(value))
            j += 1
        if level or name in result or area is None or not math.isfinite(area) or area < 0:
            raise MeasurementError('missing/invalid/duplicate Liberty cell area: ' + name)
        result[name] = area
        i = j
    if not result:
        raise MeasurementError('Liberty contains no standard cells')
    return result

def liberty_metadata(text):
    token=re.compile(r'/\*.*?\*/|//[^\n]*|"(?:\\.|[^"\\])*"|[A-Za-z_][A-Za-z0-9_.$/\-]*|[^\s]',re.S)
    tokens=[m.group() for m in token.finditer(text) if not m.group().startswith(('/*','//'))]
    def groups(ts):
        i=0
        while i+2<len(ts):
            if ts[i+1]!='(':
                i+=1;continue
            j=i+2;depth=1
            while j<len(ts) and depth:
                depth+=(ts[j]=='(')-(ts[j]==')');j+=1
            if j>=len(ts) or ts[j]!='{':i=j;continue
            k=j+1;depth=1
            while k<len(ts) and depth:
                depth+=(ts[k]=='{')-(ts[k]=='}');k+=1
            if depth:raise MeasurementError('invalid Liberty group')
            yield ts[i],[x.strip('"') for x in ts[i+2:j-1] if x!=','],ts[j+1:k-1]
            i=k
    def attrs(ts):
        out={};i=0;depth=0
        while i+2<len(ts):
            if ts[i]=='{':depth+=1
            elif ts[i]=='}':depth-=1
            if depth==0 and ts[i+1]==':':
                j=i+2;values=[]
                while j<len(ts) and ts[j]!=';':values.append(ts[j]);j+=1
                out[ts[i]]=''.join(values).strip('"');i=j
            i+=1
        return out
    lib=next(body for kind,args,body in groups(tokens) if kind=='library')
    result={}
    for kind,args,body in groups(lib):
        if kind!='cell':continue
        meta={'pins':{}}
        for kind2,args2,body2 in groups(body):
            if kind2=='pin':meta['pins'][args2[0]]=attrs(body2)
            elif kind2 in ('ff','latch'):meta[kind2]={'variables':args2,**attrs(body2)}
        result[args[0]]=meta
    return result

def bool_function(expr, lookup):
    tokens=re.findall(r'[A-Za-z_][A-Za-z0-9_]*|[01]|[!~&*|+^()]',expr)
    if ''.join(tokens)!=re.sub(r'\s+','',expr):raise UnsupportedDesign('unsupported trusted Liberty Boolean expression: '+expr)
    index=0
    def unary():
        nonlocal index
        if index>=len(tokens):raise UnsupportedDesign('incomplete Liberty expression')
        op=tokens[index];index+=1
        if op in ('!','~'):return not unary()
        if op=='(':
            value=expression(0)
            if index>=len(tokens) or tokens[index]!=')':raise UnsupportedDesign('invalid Liberty Boolean parentheses')
            index+=1;return value
        if op in ('0','1'):return op=='1'
        return bool(lookup(op))
    priority={'|':1,'+':1,'^':2,'&':3,'*':3}
    def expression(minimum):
        nonlocal index
        left=unary()
        while index<len(tokens) and priority.get(tokens[index],-1)>=minimum:
            op=tokens[index];level=priority[op];index+=1;right=expression(level+1)
            left=(left and right) if op in ('&','*') else (left != right) if op=='^' else (left or right)
        return left
    value=expression(0)
    if index!=len(tokens):raise UnsupportedDesign('trailing Liberty expression')
    return value

def public_port_bit(module,name):
    if name in module['ports']:
        bits=module['ports'][name]['bits']
        if len(bits)!=1:raise UnsupportedDesign('clock port must be a scalar or explicit bit: '+name)
        return bits[0]
    match=re.fullmatch(r'(.+)\[([0-9]+)\]',name)
    if not match or match[1] not in module['ports']:raise UnsupportedDesign('configured public clock port missing: '+name)
    port=module['ports'][match[1]];index=int(match[2])-port.get('offset',0)
    if port.get('upto',0):index=len(port['bits'])-1-index
    if index<0 or index>=len(port['bits']):raise UnsupportedDesign('clock bit outside port')
    return port['bits'][index]

def resolve_toggle_dividers(config,module,metadata):
    policy=config['constraints'].get('internal_dividers')
    if not policy:return []
    if policy.get('strategy')!='verified_toggle_dividers':raise UnsupportedDesign('unknown internal divider policy')
    depth_limit=policy.get('max_depth',4)
    if not isinstance(depth_limit,int) or not 1<=depth_limit<=16:raise MeasurementError('internal divider max_depth must be 1..16')
    c=config['constraints'];cells=module.get('cells',{});drivers={};known={};generated=[];initial={}
    for clk in c['clocks']:
        if clk.get('port') is not None:known[public_port_bit(module,clk['port'])]=(clk['name'],0)
    for clk in c.get('generated_clocks',[]):known[public_port_bit(module,clk['target']['name'])]=(clk['name'],0)
    for wire in module.get('netnames',{}).values():
        init=wire.get('attributes',{}).get('init')
        if init is None:continue
        init=init.zfill(len(wire['bits']))[::-1]
        for bit,value in zip(wire['bits'],init):
            if value not in '01':continue
            if bit in initial and initial[bit]!=int(value):raise UnsupportedDesign('conflicting divider initialization')
            initial[bit]=int(value)
    for name,cell in cells.items():
        for pin,direction in cell.get('port_directions',{}).items():
            if direction=='output':
                for bit in cell['connections'][pin]:
                    if bit in drivers:raise UnsupportedDesign('multiple mapped drivers')
                    drivers[bit]=(name,pin)
    def evaluate(bit, own, state, visiting):
        if bit in ('0','1'):return bit=='1'
        if bit in visiting or len(visiting)>128:raise UnsupportedDesign('divider proof cone is cyclic/too deep')
        if bit not in drivers:raise UnsupportedDesign('divider depends on a primary input or unknown state')
        name,pin=drivers[bit];cell=cells[name];meta=metadata[cell['type']]
        if name==own:
            variables=meta['ff']['variables'];env={variables[0]:state,variables[1]:not state}
            return bool_function(meta['pins'][pin]['function'],lambda var:env[var])
        if 'ff' in meta or 'latch' in meta:raise UnsupportedDesign('divider feedback depends on other sequential state')
        def lookup(var):
            bits=cell['connections'].get(var,[])
            if len(bits)!=1:raise UnsupportedDesign('divider proof requires scalar characterized pins')
            return evaluate(bits[0],own,state,visiting|{bit})
        return bool_function(meta['pins'][pin]['function'],lookup)
    def boundaries(bit,seen):
        if bit in known:return {bit},set()
        if bit in ('0','1') or bit in seen:return set(),set()
        if bit not in drivers:return set(),set()
        name,pin=drivers[bit];cell=cells[name];meta=metadata[cell['type']]
        if 'ff' in meta or 'latch' in meta:return set(),{bit}
        roots=set();seq=set()
        for port,direction in cell['port_directions'].items():
            if direction!='input':continue
            for incoming in cell['connections'][port]:
                r,s=boundaries(incoming,seen|{bit});roots|=r;seq|=s
        return roots,seq
    resolving=set()
    def resolve(bit):
        if bit in known:return known[bit]
        if bit in resolving:raise UnsupportedDesign('generated clock relation is cyclic')
        resolving.add(bit)
        try:
            name,pin=drivers[bit];cell=cells[name];meta=metadata[cell['type']];ff=meta.get('ff')
            if not ff or any(key in ff for key in ('clear','preset')):
                raise UnsupportedDesign('internal divider requires plain toggle FF with known initialization')
            clock_pin=ff['clocked_on']
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',clock_pin):raise UnsupportedDesign('divider clock polarity requires explicit timing profile')
            clock_bits=cell['connections'].get(clock_pin,[])
            if len(clock_bits)!=1:raise UnsupportedDesign('non-scalar divider clock')
            parent_bit=clock_bits[0]
            if parent_bit not in known:resolve(parent_bit)
            parent_name,parent_depth=known[parent_bit]
            if parent_depth>=depth_limit:raise UnsupportedDesign('divider depth exceeds trusted bound')
            # Both truth values are proven against the actual mapped Liberty functions.
            for state in (False,True):
                def lookup(var):
                    bits=cell['connections'].get(var,[])
                    if len(bits)!=1:raise UnsupportedDesign('invalid divider data pin')
                    return evaluate(bits[0],name,state,set())
                if bool_function(ff['next_state'],lookup)==state:raise UnsupportedDesign('registered clock is not a proved every-edge toggle divider')
            iq_initial=None
            for out,direction in cell['port_directions'].items():
                if direction!='output':continue
                bits=cell['connections'][out]
                if len(bits)!=1 or bits[0] not in initial:continue
                low=evaluate(bits[0],name,False,set());high=evaluate(bits[0],name,True,set())
                if low==high:continue
                value=0 if bool(initial[bits[0]])==low else 1
                if iq_initial is not None and iq_initial!=value:raise UnsupportedDesign('inconsistent divider initial state')
                iq_initial=value
            if iq_initial is None:raise UnsupportedDesign('toggle divider phase lacks a proved initial state')
            output_initial=evaluate(bit,name,bool(iq_initial),set())
            generated_name='__ppa_toggle_'+str(len(generated))
            if any(x['name']==generated_name for x in c['clocks']+c.get('generated_clocks',[])):raise MeasurementError('reserved generated clock name')
            spec={'name':generated_name,'source_clock':parent_name,'target':{'kind':'resolved_mapped_pin','name':name+'/'+pin},'divide_by':2,'invert':bool(output_initial),'proof':{'method':'exhaustive two-state mapped toggle-feedback proof','cell_type':cell['type'],'initial_output':int(output_initial),'depth':parent_depth+1}}
            generated.append(spec);c.setdefault('generated_clocks',[]).append(spec);known[bit]=(generated_name,parent_depth+1)
            return known[bit]
        except (KeyError,IndexError) as exc:raise UnsupportedDesign('internal clock is not a supported direct toggle chain') from exc
        finally:resolving.discard(bit)
    for cell in cells.values():
        meta=metadata[cell['type']];seq=meta.get('ff') or meta.get('latch')
        if not seq:continue
        clock=seq.get('clocked_on') or seq.get('enable');pins=re.findall(r'[A-Za-z_][A-Za-z0-9_]*',clock)
        if len(pins)!=1:continue
        bits=cell['connections'].get(pins[0],[])
        if len(bits)!=1:continue
        roots,seq_sources=boundaries(bits[0],set())
        if roots:continue
        success=False;errors=[]
        for bit in sorted(seq_sources,key=str):
            try:resolve(bit);success=True
            except UnsupportedDesign as exc:errors.append(str(exc))
        if seq_sources and not success:raise UnsupportedDesign('unresolved internal clock: '+'; '.join(errors))
    return generated

def make_latch_map(config,work):
    specs=config['constraints'].get('latch_map',{})
    if not specs:return
    metadata=liberty_metadata(Path(config['liberty']['path']).read_text());modules=[]
    for polarity,spec in specs.items():
        if polarity not in ('positive','negative'):raise MeasurementError('unknown latch mapping polarity')
        for key in ('cell','enable','data','output'):
            if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',spec[key]):raise MeasurementError('unsafe latch mapping identifier')
        meta=metadata[spec['cell']];latch=meta.get('latch')
        if not latch or any(key in latch for key in ('clear','preset')):raise MeasurementError('latch mapping cell is not a plain latch')
        for state in (False,True):
            env={spec['enable']:state}
            if bool_function(latch['enable'],lambda key:env[key]) != (state if polarity=='positive' else not state):raise MeasurementError('latch enable function does not match declared polarity')
            env={spec['data']:state}
            if bool_function(latch['data_in'],lambda key:env[key]) != state:raise MeasurementError('latch data function mismatch')
            env={latch['variables'][0]:state,latch['variables'][1]:not state}
            if bool_function(meta['pins'][spec['output']]['function'],lambda key:env[key]) != state:raise MeasurementError('latch output polarity mismatch')
        kind='P' if polarity=='positive' else 'N'
        modules.append(f'module \\$_DLATCH_{kind}_ (input E, input D, output Q);\n{spec["cell"]} _TECHMAP_REPLACE_ (.{spec["enable"]}(E), .{spec["data"]}(D), .{spec["output"]}(Q));\nendmodule\n')
    (work/'latch_map.v').write_text('\n'.join(modules))

def make_tristate_map(config,work):
    text=Path(config['liberty']['path']).read_text();metadata=liberty_metadata(text);areas=liberty_cells(text);choices=[]
    for name,meta in metadata.items():
        if 'ff' in meta or 'latch' in meta:continue
        inputs=[pin for pin,attrs in meta['pins'].items() if attrs.get('direction')=='input']
        outputs=[pin for pin,attrs in meta['pins'].items() if attrs.get('direction')=='output']
        if len(inputs)!=2 or len(outputs)!=1:continue
        output=outputs[0];attrs=meta['pins'][output]
        if 'three_state' not in attrs or 'function' not in attrs:continue
        for data in inputs:
            enable=next(pin for pin in inputs if pin!=data)
            valid=True;disable=[]
            try:
                for a in (False,True):
                    for en in (False,True):
                        env={data:a,enable:en}
                        if bool_function(attrs['function'],lambda var:env[var])!=a:valid=False
                        disable.append(bool_function(attrs['three_state'],lambda var:env[var]))
                if disable not in ([False,True,False,True],[True,False,True,False]):valid=False
            except (UnsupportedDesign,KeyError):valid=False
            if valid:
                choices.append((areas[name],name,data,enable,output,disable[1],attrs['function'],attrs['three_state']))
    if not choices:
        raise UnsupportedDesign('fixed Liberty contains no proved scalar tri-state buffer mapping')
    area,name,data,enable,output,invert,function,three_state=min(choices)
    for identifier in (name,data,enable,output):
        if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*',identifier):raise MeasurementError('unsupported Liberty tri-state identifier')
    # Yosys $_TBUF_ drives A for E=1 and high-Z for E=0. Liberty three_state=1 means high-Z.
    bridge='wire cell_enable; assign cell_enable = ~E;\n' if invert else 'wire cell_enable; assign cell_enable = E;\n'
    source=f'module \\$_TBUF_ (input A, input E, output Y);\n'+bridge+f'{name} _TECHMAP_REPLACE_ (.{data}(A), .{enable}(cell_enable), .{output}(Y));\nendmodule\n'
    (work/'tristate_map.v').write_text(source)
    proof={'format':'chip-ppa-tristate-map-proof-v1','library_sha256':config['liberty']['sha256'],'cell':name,'cell_area_um2':area,'pins':{'data':data,'enable':enable,'output':output},'function':function,'three_state':three_state,'invert_generic_enable':bool(invert),'proof':'all four binary data/enable combinations checked; generic E=0 maps to high-Z, E=1 maps to data','generic_truth':'Yosys $_TBUF_: Y=E?A:Z','source_policy':'plain tribuf before the first opt; never tribuf -logic/-formal'}
    (work/'tristate_mapping.json').write_text(json.dumps(proof,indent=2)+'\n')
    return proof

def validate(config):
    if config.get('mapping_hierarchy_policy','preserve') not in ('preserve', HIERARCHY_POLICY):
        raise MeasurementError('unknown mapping_hierarchy_policy')
    if config.get('format') != 'chip-ppa-config-v2':
        raise MeasurementError('unsupported trusted config format')
    if not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_$]*', config['top']):
        raise MeasurementError('unsupported top identifier')
    if config.get('memory_policy') != 'map_to_ff' or config.get('area_unit') != 'um^2':
        raise MeasurementError('v2 requires explicit FF memory policy and um^2 area')
    for key in ('cpus', 'memory_mb', 'timeout_sec'):
        number(config['limits'][key], key, True)
    if not all(isinstance(config['limits'][key], int) for key in ('cpus', 'memory_mb')):
        raise MeasurementError('CPU/memory limits must be integer')
    c = config['constraints']
    number(c['reference_period_ns'], 'reference_period_ns', True)
    for key in ('input_transition_ns', 'clock_transition_ns', 'output_load_pf'):
        number(c[key], key)
    if c.get('gating_policy') != 'propagate_characterized_cells':
        raise MeasurementError('gating_policy must explicitly permit characterized clock propagation')
    names = set()
    for clk in c['clocks']:
        if clk['name'] in names: raise MeasurementError('duplicate clock name')
        names.add(clk['name'])
        number(clk['period_ns'], 'clock period', True)
        wave = clk['waveform_ns']
        if len(wave)!=2:raise MeasurementError('clock waveform needs rise and fall')
        for value in wave:number(value,'waveform edge')
        if not all(value<clk['period_ns'] for value in wave) or wave[0]==wave[1]:
            raise MeasurementError('explicit clock rise/fall must be distinct and within period')
    for clk in c.get('generated_clocks', []):
        if clk['name'] in names or clk['source_clock'] not in names:
            raise MeasurementError('generated clocks must have unique names and precede descendants')
        if clk['target']['kind'] != 'public_port':
            raise UnsupportedDesign('v2 generated targets currently require public_port; internal structural resolver not enabled')
        for key in ('divide_by', 'multiply_by'):
            value=clk.get(key, 1)
            if not isinstance(value,int) or isinstance(value,bool) or value < 1:
                raise MeasurementError('generated clock ratio must be a positive integer')
        names.add(clk['name'])
        if sum(key in clk for key in ('divide_by','multiply_by','edges')) > 1:
            raise MeasurementError('generated divide/multiply/edges are mutually exclusive')
        if 'edges' in clk:
            edges=clk['edges']
            if len(edges)!=3 or any(not isinstance(edge,int) or isinstance(edge,bool) or edge<1 for edge in edges) or not edges[0]<edges[1]<edges[2]:
                raise MeasurementError('generated edges must be three increasing positive edge indices')
    if not names: raise MeasurementError('at least one explicit root/virtual IO clock is required')
    if c.get('default_io_clock') not in names:
        raise MeasurementError('default_io_clock must explicitly reference a configured clock')
    for direction in ('input_delays', 'output_delays'):
        for spec in c.get(direction, []):
            list_key='launch_clocks' if direction=='input_delays' else 'capture_clocks'
            choices=spec.get(list_key,[spec.get('clock')])
            if not choices or len(set(choices))!=len(choices) or set(choices)-names:raise MeasurementError('unknown/duplicate IO launch/capture clock')
            if 'clock' in spec and list_key in spec:raise MeasurementError('choose IO clock or clock list, not both')
            number(spec.get('delay_ns',0), direction)
            if not spec['ports']: raise MeasurementError('empty IO override')
    root_names={clk['name'] for clk in c['clocks']}
    for groups in c.get('asynchronous_clock_groups', []):
        if len(groups)<2: raise MeasurementError('async declaration needs at least 2 groups')
        used=set()
        for group in groups:
            if not group or set(group)-root_names or used.intersection(group):
                raise MeasurementError('unknown, empty or duplicate async group clock')
            used.update(group)
    roots=[clk['name'] for clk in c['clocks']]
    async_pairs=set()
    for grouping in c.get('asynchronous_clock_groups',[]):
        for i,group in enumerate(grouping):
            for other in grouping[i+1:]:
                async_pairs.update(frozenset((a,b)) for a in group for b in other)
    for pair in c.get('related_clock_pairs',[]):
        if len(pair)!=2 or pair[0]==pair[1] or set(pair)-root_names:raise MeasurementError('related_clock_pairs must name two distinct root clocks')
    related={frozenset(pair) for pair in c.get('related_clock_pairs',[])}
    for i,a in enumerate(roots):
        for b in roots[i+1:]:
            pair=frozenset((a,b))
            if pair not in async_pairs and pair not in related:
                raise UnsupportedDesign('root clock relationship must be explicitly related or asynchronous: '+a+'/'+b)
    tool_hashes = {}
    for key in ('yosys', 'abc', 'sta', 'liberty'):
        item = config[key]
        path = Path(item['path'])
        if not path.is_absolute() or not path.is_file():
            raise MeasurementError('missing absolute trusted tool/library: ' + key)
        actual = digest(path)
        if actual != item['sha256']:
            raise MeasurementError('trusted tool/library SHA256 mismatch: ' + key)
        tool_hashes[key] = actual
    for index, item in enumerate(config.get('pinned_files', [])):
        path = Path(item['path'])
        if not path.is_absolute() or not path.is_file() or digest(path) != item['sha256']:
            raise MeasurementError('pinned dependency SHA256 mismatch: ' + str(path))
        tool_hashes['dependency_' + str(index)] = item['sha256']
    return tool_hashes

def tquote(value):
    value=str(value)
    if '\x00' in value: raise MeasurementError('NUL in trusted value')
    return '"'+value.replace('\\','\\\\').replace('"','\\"').replace('$','\\$').replace('[','\\[').replace(']','\\]').replace('\n','\\n').replace('\r','\\r')+'"'

def exact_ports(name):
    return '[get_ports -quiet -regexp '+tquote('^'+re.escape(name)+'$')+']'

def scripts(config, work, source):
    c=config['constraints'];library=Path(config['liberty']['path'])
    read={'verilog':'read_verilog -sv','rtlil':'read_rtlil','json':'read_json'}.get(config.get('input_format','verilog'))
    if not read: raise MeasurementError('unsupported input_format')
    make_latch_map(config,work)
    make_tristate_map(config,work)
    ys=[f'read_liberty -lib {yquote(library)}',f'{read} {yquote(source)}','rename -enumerate -pattern __ppa_v2_import_%','delete t:$scopeinfo',f'hierarchy -check -top {config["top"]}','proc','flatten','tribuf','delete t:$scopeinfo','rename -enumerate -pattern __ppa_v2_flat_%','check -assert','opt','memory_map','opt','techmap','techmap -map tristate_map.v','techmap',*(['techmap -map latch_map.v'] if c.get('latch_map') else []),'opt',f'dfflibmap -liberty {yquote(library)}',f'abc -exe {yquote(config["abc"]["path"])} -liberty {yquote(library)}','clean','delete t:$scopeinfo','check -assert','rename -enumerate -pattern __ppa_v2_mapped_%','write_json mapped.json','write_verilog -noattr -noexpr -simple-lhs mapped.v',f'stat -liberty {yquote(library)}']
    (work/'map.ys').write_text('\n'.join(ys)+'\n')
    tcl=[f'read_liberty {tquote(library)}','read_verilog mapped.v',f'link_design {tquote(config["top"])}','set_cmd_units -time ns -capacitance pF']
    for clk in c['clocks']:
        target=''
        if clk.get('port') is not None:
            tcl += [f'set p {exact_ports(clk["port"])}','if {[llength $p] != 1} {error "clock port missing or ambiguous"}']
            target=' $p'
        rise,fall=clk['waveform_ns']
        if fall<rise:fall+=clk['period_ns']
        tcl += [f'create_clock -name {tquote(clk["name"])} -period {clk["period_ns"]} -waveform {{{rise} {fall}}}'+target]
    for clk in c.get('generated_clocks',[]):
        if clk['target']['kind']=='public_port':
            tcl += ['set generated_nets {}','foreach n [get_nets *] {',f' if {{[get_full_name $n] eq {tquote(clk["target"]["name"])}}} {{lappend generated_nets $n}}','}']
            target='[get_pins -of_objects $generated_nets -filter {direction==output && is_port==false}]'
        elif clk['target']['kind']=='resolved_mapped_pin':
            tcl += ['set generated_pins {}','foreach p [get_pins *] {',f' if {{[get_full_name $p] eq {tquote(clk["target"]["name"])}}} {{lappend generated_pins $p}}','}']
            target='$generated_pins'
        else:raise UnsupportedDesign('unrecognized generated target selector')
        source_clock='[get_property [get_clocks '+tquote(clk['source_clock'])+'] sources]' 
        tcl += [f'set target {target}','if {[llength $target] != 1} {error "generated clock target missing or ambiguous"}',f'create_generated_clock -name {tquote(clk["name"])} -master_clock {tquote(clk["source_clock"])} -source {source_clock} '+(f'-multiply_by {clk["multiply_by"]}' if 'multiply_by' in clk else f'-edges {{{" ".join(map(str,clk["edges"]))}}}' if 'edges' in clk else f'-divide_by {clk.get("divide_by",1)}')+(' -invert' if clk.get('invert',False) else '')+' $target']
    tcl += ['set_propagated_clock [all_clocks]',f'set_clock_transition {c["clock_transition_ns"]} [all_clocks]']
    root_ports=[x['port'] for x in c['clocks'] if x.get('port') is not None]
    tcl += ['set input_ports [all_inputs]','foreach p $input_ports {',' set name [get_full_name $p]',' set clock_port 0']
    for name in root_ports:tcl += [f' if {{$name eq {tquote(name)}}} {{set clock_port 1}}']
    tcl += [' if {!$clock_port} {',f'  set io_clks [list {tquote(c["default_io_clock"])}]','  set io_delay 0','  set matches 0']
    for spec in c.get('input_delays',[]):
        for name in spec['ports']:
            pattern='^'+re.escape(name)+('(?:\\[[0-9]+\\])?' if '[' not in name else '')+'$'
            tcl += [f'  if {{[regexp {tquote(pattern)} $name]}} {{set io_clks [list {" ".join(tquote(clock) for clock in spec.get("launch_clocks",[spec.get("clock")]))}]; set io_delay {spec.get("delay_ns",0)}; incr matches}}']
    tcl += ['  if {$matches > 1} {error "overlapping input delay overrides"}','  foreach io_clk $io_clks {set_input_delay $io_delay -clock $io_clk -add_delay $p}',f'  set_input_transition {c["input_transition_ns"]} $p',' }','}','foreach p [all_outputs] {',' set name [get_full_name $p]',f' set io_clks [list {tquote(c["default_io_clock"])}]',' set io_delay 0',' set matches 0']
    for spec in c.get('output_delays',[]):
        for name in spec['ports']:
            pattern='^'+re.escape(name)+('(?:\\[[0-9]+\\])?' if '[' not in name else '')+'$'
            tcl += [f' if {{[regexp {tquote(pattern)} $name]}} {{set io_clks [list {" ".join(tquote(clock) for clock in spec.get("capture_clocks",[spec.get("clock")]))}]; set io_delay {spec.get("delay_ns",0)}; incr matches}}']
    tcl += [' if {$matches > 1} {error "overlapping output delay overrides"}',' foreach io_clk $io_clks {set_output_delay $io_delay -clock $io_clk -add_delay $p}',f' set_load {c["output_load_pf"]} $p','}']
    tcl += ['set f [open sta.tsv w]','puts $f "coverage_begin\t1"','set coverage_ok [check_setup -verbose -no_clock -multiple_clock -unconstrained_endpoints -loops -generated_clocks]','puts $f "coverage_ok\t$coverage_ok"','puts $f "register_clock_pin_count\t[llength [all_registers -clock_pins]]"','if {!$coverage_ok} {close $f; error "PPA_UNSUPPORTED: unconstrained endpoints/clocks or timing loop/ambiguous clocks"}']
    # Audit each explicitly cut source/capture clock pair before applying exceptions.
    roots={clk['name']:clk['name'] for clk in c['clocks']}
    for clk in c.get('generated_clocks',[]):roots[clk['name']]=roots[clk['source_clock']]
    expanded=[]
    for grouping in c.get('asynchronous_clock_groups',[]):
        grouping=[sorted({n for n,r in roots.items() if n in group or r in group}) for group in grouping]
        expanded.append(grouping)
        for i,first in enumerate(grouping):
            for second in grouping[i+1:]:
                for src,dst in [(a,b) for a in first for b in second]+[(b,a) for a in first for b in second]:
                    tcl += [f'set paths [find_timing_paths -from [get_clocks {tquote(src)}] -to [get_clocks {tquote(dst)}] -path_delay max -group_path_count 1 -endpoint_path_count 1]',f'puts $f "async_pair\t{src}\t{dst}\t[llength $paths]"','foreach p $paths {',f' puts $f "async_witness\t{src}\t{dst}\t[get_full_name [get_property $p startpoint]]\t[get_full_name [get_property $p endpoint]]\t[get_property $p slack]"','}']
    for grouping in expanded:
        args=' '.join('-group {'+' '.join(group)+'}' for group in grouping)
        tcl += ['set_clock_groups -asynchronous '+args]
    for grouping in expanded:
        for i,first in enumerate(grouping):
            for second in grouping[i+1:]:
                for src,dst in [(a,b) for a in first for b in second]+[(b,a) for a in first for b in second]:
                    tcl += [f'set retained [find_timing_paths -from [get_clocks {tquote(src)}] -to [get_clocks {tquote(dst)}] -path_delay max -group_path_count 1 -endpoint_path_count 1]',f'puts $f "async_post_cut\t{src}\t{dst}\t[llength $retained]"','if {[llength $retained]} {close $f; error "async clock group failed to suppress declared timing pair"}']
    tcl += ['foreach clk [all_clocks] {',' set name [get_full_name $clk]',' set period [get_property $clk period]',' puts $f "domain_register_clock_pins\t$name\t[llength [all_registers -clock $clk -clock_pins]]"',' puts $f "clock\t$name\t$period\t[get_property $clk is_generated]\t[get_property $clk is_propagated]"',' set paths [find_timing_paths -to $clk -path_delay max -group_path_count 1 -endpoint_path_count 1]',' foreach p $paths {','  set sc [get_property $p startpoint_clock]','  set source_clock "__none"','  if {$sc ne "NULL" && $sc ne ""} {set source_clock [get_full_name $sc]}','  set pts [get_property $p points]','  set first [lindex $pts 0]','  set last [lindex $pts end]','  set delay [expr {[get_property $last arrival]-[get_property $first arrival]}]','  puts $f "timed_path\t$name\t$period\t[get_property $p slack]\t$source_clock\t[get_full_name [get_property $p startpoint]]\t[get_full_name [get_property $p endpoint]]\t$delay"',' }','}','close $f','write_sdc -no_timestamp -digits 9 constraints.sdc','report_clock_properties [all_clocks]','report_checks -path_delay max -group_path_count 1 -endpoint_path_count 1 -format full_clock_expanded -digits 9']
    (work/'measure.tcl').write_text('if {[catch {\n'+'\n'.join(tcl)+'\n} err]} {puts stderr "PPA_ERROR: $err"; exit 2}\nexit\n')

def _context_digest(config,method=METHOD):
    normalized=json.loads(json.dumps(config))
    tool_hashes={key:config[key]['sha256'] for key in ('yosys','abc','sta','liberty')}
    tool_hashes.update({'dependency_'+str(i):item['sha256'] for i,item in enumerate(config.get('pinned_files',[]))})
    for key in ('yosys','abc','sta','liberty'):normalized[key]={'sha256':config[key]['sha256']}
    normalized['pinned_files']=[{'sha256':item['sha256']} for item in config.get('pinned_files',[])]
    return hashlib.sha256(canonical({'method':method,'runner_sha256':digest(Path(__file__)),'config':normalized,'tool_hashes':tool_hashes})).hexdigest()

def _time_mapped(config,work,source,module,cells,constant_outputs,result):
    config=json.loads(json.dumps(config))
    metadata=liberty_metadata(Path(config['liberty']['path']).read_text())
    result['resolved_generated_clocks']=resolve_toggle_dividers(config,module,metadata)
    scripts(config,work,source.resolve())
    slog = launch([config['sta']['path'], '-no_init', '-exit', 'measure.tcl'], work, work/'sta.log', config['limits'])
    sta_errors = re.findall(r'(?mi)^\s*(?:PPA_ERROR:|Error:|Error\s+\d)(.*)$', slog)
    if sta_errors:
        diagnostic = sta_errors[-1].strip()
        if 'PPA_UNSUPPORTED:' in diagnostic: raise UnsupportedDesign(diagnostic)
        raise MeasurementError('STA error: ' + diagnostic)
    lines=[line.split('\t') for line in (work/'sta.tsv').read_text().splitlines()]
    if [row[1] for row in lines if row[0]=='coverage_ok'] != ['1']:
        raise UnsupportedDesign('STA coverage check failed')
    domains={}
    async_pairs=[];async_witnesses=[]
    for row in lines:
        if row[0]=='timed_path':
            _,name,period,slack,src,start,end,data_delay=row
            period=float(period);slack=float(slack)
            number(period,'actual STA clock period',True)
            if not math.isfinite(slack):raise MeasurementError('non-finite STA slack')
            q=max(0.,1.-slack/period)
            data={'clock':name,'period_ns':period,'worst_slack_ns':slack,'required_period_proxy_ns':max(0.,period-slack),'normalized_required_period':q,'source_clock':src,'startpoint':start,'endpoint':end,'data_path_delay_ns':float(data_delay)}
            if name not in domains or q > domains[name]['normalized_required_period']: domains[name]=data
        elif row[0]=='async_pair':async_pairs.append({'source_clock':row[1],'capture_clock':row[2],'witness_path_groups':int(row[3])})
        elif row[0]=='async_witness':async_witnesses.append({'source_clock':row[1],'capture_clock':row[2],'startpoint':row[3],'endpoint':row[4],'pre_exception_slack_ns':float(row[5])})
    uncovered_domains=[row[1] for row in lines if row[0]=='domain_register_clock_pins' and int(row[2])>0 and row[1] not in domains]
    if uncovered_domains:raise UnsupportedDesign('clock domains have registers but no retained timing path: '+','.join(uncovered_domains))
    if not domains:raise UnsupportedDesign('STA found no constrained timed paths; no delay is awarded')
    result['delay']=config['constraints']['reference_period_ns']*max(x['normalized_required_period'] for x in domains.values())
    result['delay_metric']='normalized_required_period_proxy'
    result['delay_definition']='reference_period_ns * max_over_capture_domains(max(0, 1-worst_setup_slack/capture_period_ns)); explicit waveforms/generated clocks/async groups, characterized clock-cell propagation, fixed zero wire parasitics'
    result['timing_domains']=list(domains.values())
    result['coverage']={'status':'complete_with_explicit_async_exceptions' if async_pairs else 'complete','check_setup_passed':True,'register_clock_pin_count':int(next(row[1] for row in lines if row[0]=='register_clock_pin_count')),'mapped_cell_count':sum(cells.values()),'unmapped_cell_types':[],'proven_constant_output_bits':constant_outputs,'metadata_policy':'delete only built-in $scopeinfo; preserve all hardware cells','timed_capture_domain_count':len(domains),'asynchronous_pairs':async_pairs,'async_post_cut_verified':all(int(row[3])==0 for row in lines if row[0]=='async_post_cut'),'asynchronous_path_witnesses':async_witnesses,'unreported_async_behavior':'Metastability and async synchronizer correctness are outside STA; explicit cuts are audited, not claimed timed.' if async_pairs else None}
    return slog

HIERARCHY_POLICY = 'structural-flatten-mapped-v1'
SOURCE_R3_SHA256 = '5b9c4a92200c0f33d4a399188ec280683b1e60b01cfbf5b61bcf10631b4b7a5e'
_NONHARDWARE_ATTRIBUTES = {'src', 'hdlname', 'scopename', 'keep_hierarchy', 'module_not_derived'}

def _hardware_attributes(obj):
    return {k:v for k,v in obj.get('attributes',{}).items() if k not in _NONHARDWARE_ATTRIBUTES}

def _assert(condition, message):
    if not condition: raise UnsupportedDesign(message)

def _artifact(path):
    p=Path(path).resolve()
    return {'path':str(p),'sha256':digest(p),'bytes':p.stat().st_size}

def _checked(ref):
    p=Path(ref['path'])
    _assert(p.is_absolute() and p.is_file() and digest(p)==ref['sha256'], 'mapping component artifact hash mismatch: '+str(p))
    return p

def _bit_token(path,bit):
    return bit if isinstance(bit,str) else (path,bit)

def _characterized_leaf(cell,modules,metadata):
    typ=cell['type'];meta=metadata[typ]
    _assert(not cell.get('parameters'), 'parameters on fixed Liberty leaf: '+typ)
    for pin,bits in cell['connections'].items():
        _assert(pin in meta['pins'] and len(bits)==1,'unknown/non-scalar Liberty pin '+typ+'/'+pin)
        _assert(cell.get('port_directions',{}).get(pin)==meta['pins'][pin].get('direction'),'fixed Liberty pin direction mismatch '+typ+'/'+pin)
    required={pin for pin,p in meta['pins'].items() if p.get('direction')=='input'}
    _assert(required<=set(cell['connections']),'missing fixed Liberty input pin: '+typ)
    if typ in modules:
        mod=modules[typ]
        _assert(int(str(mod.get('attributes',{}).get('blackbox','0')),2)==1 and not mod.get('cells') and not mod.get('memories') and not mod.get('processes') and not mod.get('parameter_default_values'), 'Liberty name shadowed by non-library implementation: '+typ)
        _assert(set(mod.get('ports',{}))==set(meta['pins']),'Liberty stub port set mismatch: '+typ)
        for pin,p in mod['ports'].items():
            _assert(len(p['bits'])==1 and p['direction']==meta['pins'][pin]['direction'],'Liberty stub port shape/direction mismatch: '+typ+'/'+pin)

def prove_hierarchy_expansion(original, derived, top, areas, metadata):
    """Exact typed instance expansion, with independent hierarchical port unions.

    Neither graph is optimized/evaluated. All connected wire aliases, leaf pins,
    parameters, functional attributes and explicit INIT bits (including X) are
    checked. Instance paths remain part of state identity. Only boundary tokens
    enter union-find; large internal wire maps are checked one module at a time.
    """
    mods=original['modules'];out=derived['modules'][top]
    _assert(top in mods,'missing original top')
    _assert(not out.get('memories') and not out.get('processes'),'derived memory/process remains')
    parent={};boundary_flat={};flat_owners={};seen_cells=set();counts=collections.Counter();expected_init={};inst_count=0;wire_bits=0;pin_bits=0
    signature=hashlib.sha256()
    def find(x):
        while x in parent and parent[x]!=x:
            parent[x]=parent[parent[x]];x=parent[x]
        return x
    def union(a,b):
        a=find(a);b=find(b)
        if a==b:return
        if isinstance(a,str) and isinstance(b,str):raise UnsupportedDesign('hierarchy aliases conflicting literal constants')
        if isinstance(b,str):a,b=b,a
        if a not in parent:parent[a]=a
        parent[b]=a
    def walk(path,typ,stack):
        _assert(typ not in stack,'recursive hierarchy: '+typ)
        mod=mods[typ];_assert(not mod.get('memories') and not mod.get('processes'),'unmapped memory/process in '+typ)
        _assert(not any(int(str(mod.get('attributes',{}).get(k,'0')),2) for k in ('blackbox','whitebox')),'uncharacterized blackbox/whitebox hierarchy: '+typ)
        for name,cell in mod.get('cells',{}).items():
            ct=cell['type']
            if ct in areas:
                _assert(ct in metadata,'missing characterized leaf metadata')
                _characterized_leaf(cell,mods,metadata)
                continue
            _assert(ct in mods,'unknown/uncharacterized leaf: '+ct)
            child=mods[ct];ports=child.get('ports',{});_assert(set(cell['connections'])==set(ports),'hierarchy port set mismatch '+name)
            cp=path+(name,)
            for pn,port in ports.items():
                pb=cell['connections'][pn];_assert(len(pb)==len(port['bits']),'hierarchy port width mismatch '+pn)
                _assert(cell.get('port_directions',{}).get(pn)==port['direction'],'hierarchy port direction mismatch '+pn)
                for cb,b in zip(port['bits'],pb):union(_bit_token(cp,cb),_bit_token(path,b))
            walk(cp,ct,stack+(typ,))
    walk((),top,())
    # Path names are Yosys flatten's explicit '.' concatenation. Any collision or
    # unprovable rename fails closed rather than guessing connectivity.
    def full(path,name):return '.'.join(path+(name,))
    def check_bit(path,bit,flat,local):
        token=find(_bit_token(path,bit))
        if isinstance(token,str):_assert(flat==token,'literal/alias changed during flatten');return
        _assert(isinstance(flat,int),'internal signal became a literal')
        if bit in local:_assert(local[bit]==flat,'wire alias split during flatten')
        local[bit]=flat
        if token in parent:
            if token in boundary_flat:_assert(boundary_flat[token]==flat,'hierarchical port alias split')
            boundary_flat[token]=flat
        if flat in flat_owners:_assert(flat_owners[flat]==token,'different instance signals/state merged')
        flat_owners[flat]=token
    def visit(path,typ):
        nonlocal inst_count,wire_bits,pin_bits
        inst_count+=1;mod=mods[typ];local={}
        for name,wire in mod.get('netnames',{}).items():
            fn=full(path,name);_assert(fn in out.get('netnames',{}),'flatten removed/renamed wire alias: '+fn)
            fw=out['netnames'][fn]
            for key in ('offset','upto','signed'):_assert(wire.get(key,0)==fw.get(key,0),'wire shape changed: '+fn)
            _assert(len(wire['bits'])==len(fw['bits']),'wire width changed: '+fn)
            # INIT can move to a different alias; compare its exact per-bit facts below.
            wa=_hardware_attributes(wire);fa=_hardware_attributes(fw);wa.pop('init',None);fa.pop('init',None)
            _assert(all(fa.get(k)==v for k,v in wa.items()),'functional wire attribute changed: '+fn)
            for bit,fb in zip(wire['bits'],fw['bits']):check_bit(path,bit,fb,local);wire_bits+=1
            if 'init' in wire.get('attributes',{}):
                init=wire['attributes']['init'];_assert(isinstance(init,str) and len(init)==len(wire['bits']) and set(init)<=set('01xz'),'invalid explicit INIT')
                for fb,v in zip(fw['bits'],init[::-1]):
                    if fb in expected_init:_assert(expected_init[fb]==v,'conflicting original INIT alias')
                    expected_init[fb]=v
        if not path:
            _assert(set(mod['ports'])==set(out['ports']),'top port set changed')
            for name,port in mod['ports'].items():
                fp=out['ports'][name];_assert({k:v for k,v in port.items() if k!='bits'}=={k:v for k,v in fp.items() if k!='bits'},'top port metadata changed')
                _assert(len(port['bits'])==len(fp['bits']),'top port width changed')
                for bit,fb in zip(port['bits'],fp['bits']):check_bit(path,bit,fb,local)
        for name,cell in mod.get('cells',{}).items():
            ct=cell['type']
            if ct not in areas:visit(path+(name,),ct);continue
            fn=full(path,name);_assert(fn not in seen_cells,'ambiguous flattened instance path collision');seen_cells.add(fn)
            _assert(fn in out['cells'],'flatten removed/renamed mapped leaf: '+fn);fc=out['cells'][fn]
            _assert(fc['type']==ct and fc.get('parameters',{})==cell.get('parameters',{}),'mapped leaf type/parameters changed')
            _assert(_hardware_attributes(fc)==_hardware_attributes(cell),'mapped leaf functional attributes changed')
            _assert(fc.get('port_directions',{})==cell.get('port_directions',{}) and set(fc['connections'])==set(cell['connections']),'mapped leaf port set/directions changed')
            for pin,bits in cell['connections'].items():
                fb=fc['connections'][pin];_assert(len(bits)==len(fb),'mapped pin width changed')
                for bit,value in zip(bits,fb):check_bit(path,bit,value,local);pin_bits+=1
            counts[ct]+=1;signature.update(canonical({'instance':fn,'type':ct,'parameters':fc.get('parameters',{}),'attributes':_hardware_attributes(fc),'connections':fc['connections']}))
    visit((),top)
    _assert(set(out.get('cells',{}))==seen_cells,'derived graph has extra/unexpanded/unknown leaf instances')
    actual_init={}
    for wire in out.get('netnames',{}).values():
        for bit in wire['bits']:_assert(isinstance(bit,str) or bit in flat_owners,'derived graph introduced an unaccounted signal')
        if 'init' in wire.get('attributes',{}):
            init=wire['attributes']['init'];_assert(isinstance(init,str) and len(init)==len(wire['bits']) and set(init)<=set('01xz'),'invalid derived INIT')
            for bit,v in zip(wire['bits'],init[::-1]):
                if bit in actual_init:_assert(actual_init[bit]==v,'conflicting derived INIT')
                actual_init[bit]=v
    _assert(actual_init==expected_init,'explicit INIT0/1/X/Z facts changed/lost/added')
    init_hist=collections.Counter(expected_init.values())
    return {'format':'chip-ppa-mapped-hierarchy-proof-v1','passed':True,'top':top,'expanded_module_instances':inst_count,'leaf_counts':dict(sorted(counts.items())),'leaf_instance_count':sum(counts.values()),'expanded_area_um2':sum(areas[k]*v for k,v in counts.items()),'leaf_connection_signature_sha256':signature.hexdigest(),'checked_wire_alias_bits':wire_bits,'checked_leaf_pin_bits':pin_bits,'explicit_init_bits':len(expected_init),'explicit_init_histogram':dict(sorted(init_hist.items())),'top_ports_shapes_directions_aliases_preserved':True,'all_instance_pins_including_clocks_preserved':True,'per_instance_state_bijection_preserved':True,'all_leaf_types_characterized_by_fixed_liberty':True,'parameters_and_functional_attributes_preserved':True,'metadata_exclusions':sorted(_NONHARDWARE_ATTRIBUTES),'no_semantic_optimization_or_remapping':True}

def _flatten_mapped(config,source_json,work):
    work.mkdir(parents=True,mode=0o700)
    original=json.loads(Path(source_json).read_text());areas=liberty_cells(Path(config['liberty']['path']).read_text());metadata=liberty_metadata(Path(config['liberty']['path']).read_text())
    # Validate original reachability before any EDA transformation (including black boxes/cycles).
    # The independent proof below repeats this audit against actual output.
    def audit(typ,stack):
        _assert(typ not in stack,'recursive hierarchy: '+typ);mod=original['modules'][typ]
        _assert(not mod.get('memories') and not mod.get('processes'),'unmapped memory/process')
        _assert(not any(int(str(mod.get('attributes',{}).get(k,'0')),2) for k in ('blackbox','whitebox')),'uncharacterized blackbox/whitebox hierarchy: '+typ)
        for cell in mod.get('cells',{}).values():
            ct=cell['type']
            if ct in areas:
                _characterized_leaf(cell,original['modules'],metadata);continue
            _assert(ct in original['modules'],'unknown/uncharacterized leaf: '+ct);audit(ct,stack+(typ,))
    audit(config['top'],())
    script=[f'read_json {yquote(Path(source_json).resolve())}','setattr -mod -unset keep_hierarchy','setattr -unset keep_hierarchy c:*','flatten -noscopeinfo','check -assert','write_json mapped.json','write_verilog -norename -noexpr -simple-lhs mapped.v',f'stat -liberty {yquote(config["liberty"]["path"])}']
    (work/'flatten.ys').write_text('\n'.join(script)+'\n');log=launch([config['yosys']['path'],'-Q','-T','-s','flatten.ys'],work,work/'flatten.log',config['limits'])
    derived=json.loads((work/'mapped.json').read_text());proof=prove_hierarchy_expansion(original,derived,config['top'],areas,metadata)
    del original
    # Re-import only the generated mapped Verilog; no source RTL or synthesis pass.
    rt=[f'read_liberty -lib {yquote(config["liberty"]["path"])}','read_verilog mapped.v','write_json roundtrip.json'];(work/'roundtrip.ys').write_text('\n'.join(rt)+'\n');launch([config['yosys']['path'],'-Q','-T','-s','roundtrip.ys'],work,work/'roundtrip.log',config['limits'])
    roundtrip=json.loads((work/'roundtrip.json').read_text());vproof=prove_hierarchy_expansion(derived,roundtrip,config['top'],areas,metadata)
    proof['mapped_verilog_roundtrip_proof']=vproof;proof['source_mapped_json']=_artifact(source_json);proof['derived_mapped_json']=_artifact(work/'mapped.json');proof['derived_mapped_verilog']=_artifact(work/'mapped.v');proof['policy']=HIERARCHY_POLICY;proof['runner_sha256']=digest(Path(__file__));proof['liberty_sha256']=config['liberty']['sha256'];proof['invoked_passes']=script;proof['execution_artifacts']={name:_artifact(work/name) for name in ('flatten.ys','flatten.log','roundtrip.ys','roundtrip.log','roundtrip.json')}
    (work/'hierarchy-proof.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n')
    return proof,log

def _apply_mapped_hierarchy(config,work,source_component=None,source_config_path=None):
    import shutil
    policy=config.get('mapping_hierarchy_policy','preserve')
    if policy=='preserve':return None,''
    _assert(policy==HIERARCHY_POLICY,'unknown mapping_hierarchy_policy')
    source=work/'hierarchy-source';source.mkdir()
    for name in ('mapped.json','mapped.v','map.ys','yosys.log','tristate_map.v','tristate_mapping.json','latch_map.v'):
        if (work/name).is_file():shutil.copyfile(work/name,source/name)
    if source_component is None:
        _assert(source_config_path is not None,'fresh mapping must preserve actual input config bytes')
        shutil.copyfile(source_config_path,source/'source-config.json');shutil.copyfile(Path(__file__),source/'source-engine.py')
    else:
        shutil.copyfile(_checked(source_component['source_config']),source/'source-config.json');shutil.copyfile(_checked(source_component['source_engine']),source/'source-engine.py')
    proof,log=_flatten_mapped(config,source/'mapped.json',work/'hierarchy-continuation')
    for name in ('mapped.json','mapped.v'):shutil.copyfile(work/'hierarchy-continuation'/name,work/name)
    return dict(proof,proof_artifact=_artifact(work/'hierarchy-continuation/hierarchy-proof.json'),original_artifacts={p.name:_artifact(p) for p in source.iterdir() if p.is_file()}),log

def _measure_single(config_path, netlist, work, result_path, mapping_component=None):
    result = {'format': FORMAT, 'status': 'failed', 'stage': 'post_synthesis', 'area': None, 'delay': None, 'area_unit': 'um^2', 'delay_unit': 'ns', 'power': {'status': 'not_measured'}, 'warnings': [], 'limitations': ['Synthesis estimate only; no placement, routing, extracted parasitics, clock-tree or physical congestion.', 'Memory is mapped to flip-flops for both candidate and reference; no free black-box memories.', 'Characterized cell clock propagation and zero interconnect parasitics; fixed Liberty PVT and IO loading.']}
    try:
        config = json.loads(config_path.read_text())
        tool_hashes = validate(config)
        if work.exists():
            raise MeasurementError('work directory must not already exist')
        work.mkdir(parents=True, mode=0o700)
        source = work / {'verilog': 'input.v', 'json': 'input.json', 'rtlil': 'input.il'}[config.get('input_format', 'verilog')]
        source.write_bytes(netlist.read_bytes())
        design_hash = digest(source)
        result.update(design_sha256=design_hash, constraints=config['constraints'], memory_policy=config['memory_policy'])
        result['context_id'] = _context_digest(config)
        scripts(config, work, source.resolve())
        if mapping_component is None:
            ylog = launch([config['yosys']['path'], '-Q', '-T', '-s', 'map.ys'], work, work/'yosys.log', config['limits'])
        else:
            import shutil
            for src_name,dst_name in [('mapped_json','mapped.json'),('mapped_verilog','mapped.v'),('mapping_recipe','map.ys'),('yosys_log','yosys.log')]:
                shutil.copyfile(_checked(mapping_component[src_name]),work/dst_name)
            ylog=(work/'yosys.log').read_text(errors='replace')
            result['completed_mapping_source']=mapping_component
            result['mapping_execution']='reused_complete_mapping; structural flatten and real STA only'
        result['measurement_config_artifact']=_artifact(config_path)
        hierarchy, flatten_log = _apply_mapped_hierarchy(config,work,mapping_component,config_path)
        if hierarchy is not None:
            result['mapping_hierarchy_continuation']=hierarchy
            ylog += '\n' + flatten_log

        mapped = json.loads((work/'mapped.json').read_text())
        module = mapped['modules'][config['top']]
        if module.get('memories'): raise MeasurementError('unmapped memory remains')
        areas = liberty_cells(Path(config['liberty']['path']).read_text())
        cells = collections.Counter(cell['type'] for cell in module.get('cells', {}).values())
        unknown = sorted(set(cells)-set(areas))
        if unknown: raise MeasurementError('unmapped/blackbox cell types: ' + ', '.join(unknown))
        result['area'] = sum(areas[name]*count for name, count in cells.items())
        reported_area = re.findall(r"Chip area for module .*?:\s*([0-9.eE+-]+)", ylog)
        if not reported_area or not math.isclose(float(reported_area[-1]), result['area'], rel_tol=1e-6, abs_tol=1e-6):
            raise MeasurementError('Liberty cell area sum disagrees with Yosys stat')
        constant_outputs=[]
        for name,port in module.get('ports',{}).items():
            if port['direction'] not in ('output','inout'):continue
            for offset,bit in enumerate(port['bits']):
                if bit in ('0','1'):
                    index=port.get('offset',0)+(len(port['bits'])-1-offset if port.get('upto',0) else offset)
                    constant_outputs.append({'port':name if len(port['bits'])==1 else name+'['+str(index)+']','value':bit,'proof':'mapped_Yosys_JSON_literal_01; modern_OpenSTA_sim_constant_endpoint_exemption'})
        result['cell_counts'] = dict(sorted(cells.items()))
        result['tristate_mapping']=json.loads((work/'tristate_mapping.json').read_text())
        result['mapped_tristate_cell_counts']={name:count for name,count in cells.items() if name==result['tristate_mapping']['cell']}
        result['tool_thread_limits']={'YOSYS_MAX_THREADS':config['limits']['cpus'],'OMP_NUM_THREADS':1,'OPENBLAS_NUM_THREADS':1}
        result['mapped_netlist_sha256'] = digest(work/'mapped.v')
        slog = _time_mapped(config,work,source,module,cells,constant_outputs,result)
        result['warnings'] = sorted(set(line for line in (ylog+slog).splitlines() if re.match(r'\s*Warning', line)))
        result['artifacts'] = {name: digest(work/name) for name in ('map.ys', 'measure.tcl', 'mapped.v', 'mapped.json', 'yosys.log', 'sta.log', 'sta.tsv', 'constraints.sdc')}
        for artifact in ('tristate_map.v','tristate_mapping.json'):result['artifacts'][artifact]=digest(work/artifact)
        if (work/'latch_map.v').is_file():result['artifacts']['latch_map.v']=digest(work/'latch_map.v')
        result['status'] = 'measured'
        result['measurement_id'] = hashlib.sha256(canonical(result)).hexdigest()
        code = 0
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
        if (work/'sta.log').is_file():
            diagnostics=re.findall(r'(?m)^PPA_ERROR:\s*(.+)$',(work/'sta.log').read_text(errors='replace'))
            if diagnostics:result['error']='OpenSTA: '+diagnostics[-1]
        if isinstance(exc, UnsupportedDesign) or ((work/'sta.log').is_file() and 'PPA_UNSUPPORTED:' in (work/'sta.log').read_text(errors='replace')):
            result['status'] = 'unsupported'
        result['area'] = result['delay'] = None
        result['coverage'] = {'status': 'failed'}
        code = 2
    result_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = result_path.with_suffix(result_path.suffix+'.tmp')
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+'\n')
    temporary.replace(result_path)
    return code

def measure_profiles(config_path,netlist,work,result_path):
    """Trusted fixed profile set: map once, time exactly those same mapped bytes in every profile."""
    import shutil
    config_path=Path(config_path);netlist=Path(netlist);work=Path(work);result_path=Path(result_path)
    result={'format':FORMAT,'status':'failed','stage':'post_synthesis','area':None,'delay':None,'area_unit':'um^2','delay_unit':'ns','power':{'status':'not_measured'}}
    try:
        original=json.loads(config_path.read_text());profiles=original.get('operating_profiles')
        if not isinstance(profiles,list) or not 1<=len(profiles)<=256:raise MeasurementError('trusted operating_profiles needs 1..256 fixed entries')
        ids=[p['profile_id'] for p in profiles]
        if any(not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.-]+',value) for value in ids) or len(set(ids))!=len(ids):raise MeasurementError('profile IDs must be unique safe names')
        configs=[]
        for profile in profiles:
            c=json.loads(json.dumps(original));c.pop('operating_profiles');c['constraints']=profile['constraints']
            validate(c);configs.append(c)
        for field in ('latch_map','internal_dividers','gating_policy','reference_period_ns'):
            if any(c['constraints'].get(field)!=configs[0]['constraints'].get(field) for c in configs):raise MeasurementError('profile field must be shared for one mapping/metric: '+field)
        if work.exists():raise MeasurementError('work directory must not already exist')
        work.mkdir(parents=True,mode=0o700)
        first_config=work/'map-config.json';first_config.write_text(json.dumps(configs[0],indent=2)+'\n')
        mapping=work/'mapping';first_result=work/'profile-0.json'
        code=_measure_single(first_config,netlist,mapping,first_result)
        measured=json.loads(first_result.read_text())
        if code:result=measured;raise UnsupportedDesign('operating profile '+ids[0]+': '+measured.get('error','measurement failed')) if measured['status']=='unsupported' else MeasurementError('operating profile '+ids[0]+': '+measured.get('error','measurement failed'))
        mapped_sha=measured['mapped_netlist_sha256'];json_sha=digest(mapping/'mapped.json')
        source=mapping/{'verilog':'input.v','json':'input.json','rtlil':'input.il'}[configs[0].get('input_format','verilog')]
        graph=json.loads((mapping/'mapped.json').read_text());module=graph['modules'][original['top']]
        cells=collections.Counter(cell['type'] for cell in module.get('cells',{}).values())
        constants=measured['coverage']['proven_constant_output_bits'];rows=[]
        for i,(profile,c) in enumerate(zip(profiles,configs)):
            if i==0:row=measured
            else:
                profile_work=work/('timing-'+str(i));profile_work.mkdir(mode=0o700)
                for name in ('mapped.v','mapped.json','yosys.log','tristate_map.v','tristate_mapping.json','latch_map.v'):
                    if (mapping/name).is_file():shutil.copyfile(mapping/name,profile_work/name)
                row=json.loads(json.dumps(measured));row.pop('measurement_id',None)
                row['constraints']=c['constraints'];row['context_id']=_context_digest(c)
                slog=_time_mapped(c,profile_work,source,module,cells,constants,row)
                if digest(profile_work/'mapped.v')!=mapped_sha or digest(profile_work/'mapped.json')!=json_sha:raise MeasurementError('timing profile changed mapped bytes')
                row['warnings']=sorted(set(measured.get('warnings',[])+[line for line in slog.splitlines() if re.match(r'\s*Warning',line)]))
                row['artifacts']={name:digest(profile_work/name) for name in ('mapped.v','mapped.json','yosys.log','map.ys','measure.tcl','sta.log','sta.tsv','constraints.sdc','tristate_map.v','tristate_mapping.json')}
                if (profile_work/'latch_map.v').is_file():row['artifacts']['latch_map.v']=digest(profile_work/'latch_map.v')
                row['mapping_reused_from']='mapping';row['measurement_id']=hashlib.sha256(canonical(row)).hexdigest()
                (work/('profile-'+str(i)+'.json')).write_text(json.dumps(row,indent=2,sort_keys=True)+'\n')
            rows.append({'profile_id':profile['profile_id'],'metrics':row})
        if digest(mapping/'mapped.v')!=mapped_sha or digest(mapping/'mapped.json')!=json_sha:raise MeasurementError('original mapped bytes changed')
        worst=max(rows,key=lambda row:row['metrics']['delay'])
        result=json.loads(json.dumps(worst['metrics']));result.pop('measurement_id',None)
        result['context_id']=_context_digest(original,METHOD+'-operating-profiles-v1')
        result['constraints']={'operating_profiles':[{'profile_id':row['profile_id'],'constraints':c['constraints']} for row,c in zip(profiles,configs)]}
        result['operating_profile_metrics']=rows;result['operating_profile_aggregation']='max_normalized_delay_area_once'
        result['worst_operating_profile']=worst['profile_id'];result['mapping_count']=1
        result['coverage']={'status':'complete_all_operating_profiles','profile_count':len(rows),'mapped_bytes_identical':True,'mapped_netlist_sha256':mapped_sha,'mapped_json_sha256':json_sha,'all_profiles_measured':True}
        result['measurement_id']=hashlib.sha256(canonical(result)).hexdigest();code=0
    except Exception as exc:
        result['status']='unsupported' if isinstance(exc,UnsupportedDesign) else 'failed';result['area']=result['delay']=None;result['error']=str(exc);code=2
        if work.exists():result['diagnostic_work_directory']=str(work)
    result_path.parent.mkdir(parents=True,exist_ok=True);tmp=result_path.with_suffix(result_path.suffix+'.tmp');tmp.write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+'\n');tmp.replace(result_path)
    return code

def resume_hierarchy(config_path, source_component_path, source_config_path, source_engine_path, work, result_path):
    """Resume a trusted completed r3 mapping; no native synthesis/ABC is executed.

    source_component is a root-owned receipt with native_input, mapped_json,
    mapped_verilog, mapping_recipe, yosys_log artifact refs, and the exact
    mapping_input_path appearing in the already-executed original recipe.
    Config and source-engine argument bytes are checked by explicit artifact refs.
    """
    import importlib.util
    config_path=Path(config_path);work=Path(work);result_path=Path(result_path)
    try:
        config=json.loads(config_path.read_text());validate(config)
        _assert(config.get('mapping_hierarchy_policy')==HIERARCHY_POLICY,'resume requires explicit structural flatten policy')
        _assert('operating_profiles' not in config,'cached hierarchy continuation currently requires a single operating profile')
        _assert(config.get('input_format') in ('json','rtlil'),'cached mapping must bind original native typed input, never source RTL')
        component=json.loads(Path(source_component_path).read_text());_assert(component.get('format')=='chip-ppa-completed-mapping-v1','unsupported completed mapping receipt')
        source_config_path=Path(source_config_path).resolve();source_engine_path=Path(source_engine_path).resolve()
        _assert(_checked(component['source_config'])==source_config_path and _checked(component['source_engine'])==source_engine_path,'source config/engine path binding mismatch')
        _assert(digest(source_engine_path)==SOURCE_R3_SHA256,'resume source engine must be frozen approved r3')
        old=json.loads(source_config_path.read_text());same=json.loads(json.dumps(config));same.pop('mapping_hierarchy_policy')
        _assert(same==old,'resume config differs beyond explicit hierarchy policy')
        refs={name:_checked(component[name]) for name in ('native_input','mapped_json','mapped_verilog','mapping_recipe','yosys_log')}
        _assert(component['mapping_input_path']==str(refs['native_input']),'original mapping input path must identify preserved native input')
        _assert(not work.exists(),'work directory must not exist')
        review=work.parent/(work.name+'-source-recipe-audit');_assert(not review.exists(),'source recipe audit directory must not exist');review.mkdir(parents=True)
        spec=importlib.util.spec_from_file_location('approved_source_r3',source_engine_path);base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
        base.validate(old);base.scripts(old,review,refs['native_input'])
        _assert((review/'map.ys').read_bytes()==refs['mapping_recipe'].read_bytes(),'completed mapping recipe differs from approved r3/native/config')
        # Original log and both outputs are hash-bound preserved artifacts, not a
        # caller-supplied success boolean. Mapping completion is visible in its
        # actual final JSON/Verilog export and stat command log.
        log=refs['yosys_log'].read_text(errors='replace')
        _assert('JSON backend' in log and 'Verilog backend' in log and 'Printing statistics' in log,'original mapping completion/export/stat log missing')
        internal=dict(component,source_component_artifact=_artifact(source_component_path),source_config_artifact=_artifact(source_config_path),source_engine_artifact=_artifact(source_engine_path),recipe_audit=_artifact(review/'map.ys'))
        return _measure_single(config_path,refs['native_input'],work,result_path,mapping_component=internal)
    except Exception as exc:
        result={'format':FORMAT,'status':'unsupported' if isinstance(exc,UnsupportedDesign) else 'failed','stage':'post_synthesis','area':None,'delay':None,'error':str(exc),'power':{'status':'not_measured'},'coverage':{'status':'failed'}}
        result_path.parent.mkdir(parents=True,exist_ok=True);result_path.write_text(json.dumps(result,indent=2,sort_keys=True)+'\n');return 2

def measure(config_path,netlist,work,result_path):
    """Stable public API; trusted operating_profiles selects map-once multi-profile timing."""
    try:profiles=json.loads(Path(config_path).read_text()).get('operating_profiles')
    except Exception:profiles=None
    if profiles is not None:return measure_profiles(Path(config_path),Path(netlist),Path(work),Path(result_path))
    return _measure_single(Path(config_path),Path(netlist),Path(work),Path(result_path))

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path, help='root-owned pinned configuration; never read from candidate package')
    parser.add_argument('--netlist', required=True, type=Path, help='trusted frontend generic netlist, identical bytes to functional simulation input')
    parser.add_argument('--work', required=True, type=Path, help='new private directory')
    parser.add_argument('--result', required=True, type=Path)
    args = parser.parse_args()
    return measure(args.config.resolve(), args.netlist.resolve(), args.work.resolve(), args.result.resolve())

if __name__ == '__main__':
    sys.exit(main())
