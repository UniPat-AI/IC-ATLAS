"""Validate the fixed release's complete runtime inputs and scoring targets."""
from pathlib import Path
from copy import deepcopy
import gzip,hashlib,json,re

RELEASE_SHA256='b8455f9b534f6d4b674970c55065ef05232d69c5b2cdbd75c9ed89fc724efef7'

def sha(path):
    with Path(path).open('rb')as stream:return hashlib.file_digest(stream,'sha256').hexdigest()

def require(value,reason):
    if not value:raise RuntimeError(reason)

def pairs(items):
    result={}
    for key,value in items:
        require(key not in result,'duplicate trusted JSON key');result[key]=value
    return result

def document(path):
    path=Path(path)
    require(path.is_file()and not path.is_symlink()and path.stat().st_nlink==1,'ordinary trusted file required')
    require(path.stat().st_size<=2<<20,'trusted JSON exceeds bound')
    return json.loads(path.read_bytes(),object_pairs_hook=pairs)

def relative(root,name):
    require(type(name)is str and name and not Path(name).is_absolute()and '..'not in Path(name).parts,'invalid release-relative file')
    path=Path(root)/name
    require(path.is_file()and not path.is_symlink()and path.resolve().is_relative_to(Path(root).resolve())and path.stat().st_nlink==1,'invalid release data file')
    return path

def validate(private,hidden,runtime,output):
    private,hidden,runtime=map(Path,(private,hidden,runtime));release_path=private/'runtime-release.json'
    require(sha(release_path)==RELEASE_SHA256,'fixed runtime release manifest changed')
    release=document(release_path);require(release['format']=='chip-native-runtime-release-v1','unsupported runtime release')
    bindings={'interface_sha256':runtime/'interface.json','driver_sha256':runtime/'driver.v','qualification_sha256':runtime/'output_qualification.py','fixed_cell_model_sha256':Path('/opt/chip/netlist/cells.v'),'registry_sha256':private/'functional-workload-evidence.json','cases_manifest_sha256':hidden/'cases.json'}
    for field,path in bindings.items():require(sha(path)==release[field],'fixed runtime binding changed: '+field)
    manifest=document(hidden/'cases.json');interface=document(runtime/'interface.json');registry=document(private/'functional-workload-evidence.json');cases=manifest['cases'];ids=[c['name']for c in cases]
    require(ids==release['case_ids']==registry['expected_case_ids'],'fixed case set/order changed')
    require(len(ids)==len(set(ids))==release['case_count']==manifest['expected_cases'],'fixed complete-case denominator changed')
    require(all(type(n)is str and re.fullmatch(r'[A-Za-z0-9_.-]+',n)and n not in('.','..')for n in ids),'invalid fixed case ID')
    require(registry['oracle_origin']=='verified_oracle_netlist'and registry['oracle_comparator_sha256']==release['qualification_sha256'],'final target registry policy changed')
    require([r['functional_case_id']for r in registry['cases']]==ids,'registry case order changed')
    inputs=[(n,w)for n,w in interface['inputs'].items()if n!='clk'];encoding=release['stimulus_encoding']
    require(encoding['inputs']==[[n,w,'bits'if n in interface['four_state_inputs']else'hex']for n,w in inputs],'native input descriptor changed')
    require(encoding['clock']=={'port':'clk','period_ns':10,'rise_ns':5,'fall_ns':10}and encoding['sample_offset_ns']==4,'native drive/sample descriptor changed')
    widths=list(interface['outputs'].values());checked=[];gold_cache={};input_cache={};total_samples=total_defined=0
    for case,fact in zip(cases,registry['cases']):
        name=case['name'];samples=case['cycles'];known=case['defined_bits']
        require(type(samples)is int and samples>0 and type(known)is int and known>=0,'invalid fixed sample/known-bit count')
        require(samples==fact['samples']and known==fact['oracle_defined_bits']and case['oracle_gold_sha256']==fact['oracle_gold_sha256'],'registry target count/identity changed')
        require(case['normalized_stimulus_sha256']==fact['canonical_stimulus_sha256'],'canonical stimulus descriptor identity changed')
        stimulus=relative(hidden,case['stimulus']['file']);gold=relative(hidden,case['expected']['file'])
        require(sha(stimulus)==case['stimulus']['sha256']and sha(gold)==case['expected']['sha256'],'hidden stimulus/gold compressed bytes changed: '+name)
        if case.get('stimulus_format')=='public-raw-events-v1':
            import event_case
            policy=release['event_case_policy']
            require(name in policy['case_ids'],'unregistered event case')
            for filename,key in [('event_case.py','driver_sha256'),('native_sim.py','native_engine_sha256'),('native_pin_protocol.py','native_protocol_sha256'),('reference_event.vpi','VPI_sha256')]:
                require(sha(runtime/filename)==policy[key],'event runtime changed: '+filename)
            with gzip.open(stimulus,'rb')as stream:payload=stream.read(16777217)
            require(len(payload)<=16777216 and hashlib.sha256(payload).hexdigest()==case['raw_stimulus_sha256'],'event payload bytes changed')
            events=event_case.validate(json.loads(payload,object_pairs_hook=pairs))
            require(len(events['sample_times_fs'])==samples and events['sample_times_fs']==case['sample_times_fs'],'event sampling changed')
            require(hashlib.sha256(json.dumps(events,sort_keys=True,separators=(',',':')).encode()).hexdigest()==case['normalized_stimulus_sha256'],'canonical event descriptor changed')
        else:
            digest=hashlib.sha256();count=0
            with gzip.open(stimulus,'rb')as stream:
                for line in stream:
                    digest.update(line);count+=1
                    if line not in input_cache:
                        fields=line.split();require(len(fields)==len(inputs)and b' '.join(fields)+b'\n'==line,'malformed native stimulus row')
                        for field,(_,width,kind)in zip(fields,encoding['inputs']):
                            if kind=='bits':require(len(field)==width and not set(field)-set(b'01xz'),'malformed native four-state input')
                            else:require(len(field)==(width+3)//4 and re.fullmatch(b'[0-9a-fA-F]+',field)and int(field,16)<1<<width,'malformed native scalar/hex input')
                        if len(input_cache)>=4096:input_cache.clear()
                        input_cache[line]=True
            require(count==samples and digest.hexdigest()==case['raw_stimulus_sha256'],'native stimulus payload/sample count changed: '+name)
        digest=hashlib.sha256();count=defined=0
        with gzip.open(gold,'rb')as stream:
            for line in stream:
                digest.update(line);count+=1
                if line not in gold_cache:
                    fields=line.split();require(len(fields)==len(widths)and b' '.join(fields)+b'\n'==line,'malformed fixed gold row')
                    require(all(len(field)==width and not set(field)-set(b'01xz')for field,width in zip(fields,widths)),'malformed fixed gold field')
                    if len(gold_cache)>=4096:gold_cache.clear()
                    gold_cache[line]=line.count(b'0')+line.count(b'1')
                defined+=gold_cache[line]
        require(count==samples and defined==known and digest.hexdigest()==case['oracle_gold_sha256'],'complete gold payload/sample/known-bit count changed: '+name)
        total_samples+=count;total_defined+=defined
        checked.append({'case_id':name,'samples':count,'defined_bits':defined,'gold':{'path':str(gold),'sha256':case['expected']['sha256']},'payload_sha256':digest.hexdigest(),'canonical_stimulus_sha256':case['normalized_stimulus_sha256']})
    require(total_samples==release['total_samples']and total_defined==release['total_defined_bits'],'complete release totals changed')
    require(sha(release_path)==RELEASE_SHA256 and all(sha(path)==release[field]for field,path in bindings.items()),'trusted release changed during validation')
    result={'format':'chip-authoritative-gate-gold-check-v1','passed':True,'producer':'verified_oracle_netlist','case_ids':ids,'case_count':len(ids),'cases':checked,'qualified_registry':{'path':str(private/'functional-workload-evidence.json'),'sha256':release['registry_sha256']},'qualification_sha256':release['qualification_sha256'],'runtime_release':{'path':str(release_path),'sha256':RELEASE_SHA256},'all_complete_gate_payloads_checked':True,'same_native_samples':True,'provenance_scope':'Raw oracle-to-final-gold conversion is authoring evidence outside the runtime Task; this guard verifies every complete published final target and stimulus.'}
    Path(output).write_text(json.dumps(result,indent=2)+'\n');return result

def validate_report_targets(report,check):
    require(check.get('passed')is True and check.get('format')=='chip-authoritative-gate-gold-check-v1','validated current gold check required')
    require(type(report)is dict and type(report.get('cases'))is list,'complete original functional report required')
    require([r.get('name')for r in report['cases']]==check['case_ids'],'functional report denominator differs from current gold')
    for row,fact in zip(report['cases'],check['cases']):
        require(type(row.get('passed'))is bool and row.get('evaluated',True)is True and row.get('samples')==fact['samples'],'incomplete current-gold verdict')
        require(row.get('current_reference',{}).get('sha256')==fact['gold']['sha256'],'functional comparator used another target')
        require(type(row.get('defined_bits'))is int and row['defined_bits']==fact['defined_bits'],'functional comparator used another known-bit mask')
        require(not row.get('error')and not row.get('infrastructure_error'),'functional case infrastructure error')
    result=deepcopy(report);result['current_gold_production']=deepcopy(check);result['current_gold_origin']='verified_oracle_netlist';return result
