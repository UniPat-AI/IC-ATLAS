"""R-only candidate SRAM-port native case reader; no numerical power code.

This validates one completed P execution against original complete inputs/gold and
unchanged mixed-phase testbench. F and P compiler identities stay separate. The
central observer projection, physical coverage and native P core remain required.
"""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

PROFILE_SHA='0a3cffbe11c66c725dbf490d32df2975f70fe9a61c105562bfb7baa8e64b4bd8'
MANIFEST_SHA='0bd950ca418c50c1834353bbe4c4c8176a1d61e6c806cc39707f9e5eea409d22'
TB_SHA='13d1e602aad71b56231542e05a5d8f2ff165b15daddcd6a2b5983f6af3d76c88'
PARSER_SHA='fc74f4a0e147a7407ba973d4eb01b88110d8595b5efdcc9a59a4eb32f7ea5d1a'
COMPARATOR_SHA='79487999ab2b729768ebf44cdcb8051fe65aa775baddd52302b1519ed1f4111a'
RUNTIME_SHA='9f6d770762b5e77d81216e5f21a634028a9ee062a724eeb116980bdb6cb110cc'
API_SHA='96edde36a38da0815e3c6d343550faf977b9f66f15ca04483f2c65f505ae3908'
POLICY_FILE_SHA='c7de6544d19594803c6132ddb9e1bf176185d9efb9b51dbfc592d56ad6a19cce'
DESCRIPTOR_SHA='e22a960a3e960575196e0a095dc829cebae9182282a85e4b5dd8c1c01e25fef7'
REGISTRY_SHA='e3cedc628d7cb6e1f44e297ffff96bffdba639747249ba08fc16b118b6088aff'


def require(value,reason):
    if not value:raise ValueError(reason)


def sha(path):
    digest=hashlib.sha256()
    with Path(path).open('rb')as stream:
        for block in iter(lambda:stream.read(1048576),b''):digest.update(block)
    return digest.hexdigest()


def checked(ref,expected=None):
    require(type(ref)is dict and type(ref.get('path'))is str,'explicit trusted artifact ref required')
    require(Path(ref['path']).is_absolute(),'actual trusted artifact path must be absolute')
    path=Path(ref['path']).resolve(strict=True)
    require(sha(path)==ref.get('sha256'),'trusted artifact changed: '+str(path))
    if expected is not None:require(ref['sha256']==expected,'unreviewed original native role: '+str(path))
    return path


def document(ref,expected=None):return json.loads(checked(ref,expected).read_text())


def load(ref,name,expected):
    path=checked(ref,expected);spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module


def resolve_argument(value,cwd):
    require(type(value)is str and value and '\0'not in value,'invalid actual argv path')
    path=Path(value);return(path if path.is_absolute()else cwd/path).resolve(strict=True)


def check_sv_path_literal(value,policy):
    require(type(value)is str and value and '\0'not in value,'invalid native packed path literal')
    try:encoded=value.encode('ascii')
    except UnicodeEncodeError:raise ValueError('native packed path literal must be ASCII')
    require(policy['encoding']=='ASCII' and len(encoded)<=policy['max_bytes'],
            'native packed path literal exceeds reviewed byte capacity')


def verify_native_case(execution_ref,original_case_refs):
    refs=original_case_refs
    keys={'format','functional_case_id','case_manifest','original_stimulus','oracle_gold',
          'original_testbench','stimulus_parser','comparator','functional_compilation',
          'runtime','native_tb_profile','canonical_input_api','canonical_configuration','functional_registry'}
    require(type(refs)is dict and set(refs)==keys,'exact FFT original-case provenance schema required; no aliases')
    require(refs['format']=='fft-native-original-case-provenance-v1','wrong FFT original-case provenance format')
    profile=document(refs['native_tb_profile'],PROFILE_SHA)
    manifest=document(refs['case_manifest'],MANIFEST_SHA);cid=refs['functional_case_id']
    require(type(cid)is str and cid,'original functional case ID required')
    cases=manifest['cases'];ids=[c['id']for c in cases]
    require(manifest['count']==len(ids)==len(set(ids))==101 and cid in ids,'unknown/duplicate original case')
    case=next(c for c in cases if c['id']==cid)
    registry=document(refs['functional_registry'],REGISTRY_SHA)
    require(registry['format']=='chip-ppa-functional-workload-evidence-v1'
            and registry['expected_case_ids']==ids and registry['case_count']==len(ids)
            and registry['expected_configuration_ids']==['n1024_b0_d16_c18_h64']
            and registry['oracle_comparator_sha256']==COMPARATOR_SHA,
            'independent original registry/comparator/configuration changed')
    registered=[c for c in registry['cases']if c['functional_case_id']==cid]
    require(len(registered)==1 and registered[0]['case_kind']=='original','original registry case identity missing')
    registered=registered[0]
    stimulus=checked(refs['original_stimulus']);gold=checked(refs['oracle_gold'])
    require(refs['original_stimulus']['sha256']==case['stimulus_sha256'],'P source is not the complete original case')
    require(refs['oracle_gold']['sha256']==case['expected_sha256'],'gold differs from independent original manifest')
    tb=checked(refs['original_testbench'],TB_SHA)
    parser=load(refs['stimulus_parser'],'_fft_original_native_input_parser',PARSER_SHA)
    configuration,rows=parser.parse_stimulus(stimulus.read_text(encoding='ascii'))
    require(configuration==case['config']==parser.FIXED_CONFIGURATION and len(rows)==case['rows'],'complete original source/configuration changed')
    expected=gold.read_bytes();require(expected.count(b'\n')==len(rows),'original gold has incomplete sample count')
    require(set(expected)<=set(b'01x \n'),'original oracle gold is not the fixed36-field alphabet')
    require(all([len(f)for f in row.split()]==profile['output_widths']for row in expected.splitlines()),'complete352-bit original output shape changed')
    execution=document(execution_ref)
    require(execution.get('format')=='chip-native-testbench-execution-v1','actual original-native-testbench execution required')
    require(type(execution.get('exit_code'))is int and execution['exit_code']==0
            and execution.get('timed_out')is False and execution.get('cleanup_errors')==[]
            and execution.get('inputs_unchanged')is True,'native P execution was not completed/reaped cleanly')
    require(execution.get('compiler_uid')==profile['native_runtime_uid'],'native runtime UID differs from reviewed private profile')
    material=checked(execution['stimulus']);observed=checked(execution['output']);wave=checked(execution['vcd'])
    require(material.read_bytes()==('\n'.join(rows)+'\n').encode('ascii'),'native STIM transport dropped, reordered or changed original input rows')
    require(execution['vcd'].get('scope')==profile['scope'],'actual native waveform scope differs from original TB')
    f_compile=document(refs['functional_compilation']);p_compile=document(execution['compile_receipt'])
    for compile_record in [f_compile,p_compile]:
        require(compile_record.get('format')=='chip-direct-netlist-functional-compile-v1'
                and type(compile_record.get('exit_code'))is int and compile_record['exit_code']==0
                and compile_record.get('timed_out')is False and compile_record.get('cleanup_errors')==[]
                and compile_record.get('inputs_unchanged')is True,'actual native compilation did not complete')
        matches=[r for r in compile_record['inputs']if Path(r['path']).resolve(strict=True)==tb]
        require(len(matches)==1 and matches[0]['sha256_before']==matches[0]['sha256_after']==TB_SHA,'reviewed original TB was not actually compiled unchanged')
        runtime=checked(refs['runtime'],RUNTIME_SHA)
        require(any(Path(r['path']).resolve(strict=True)==runtime and r['sha256']==RUNTIME_SHA for r in compile_record['runtime_dependencies']),'actual native vvp runtime is absent from compilation closure')
    require(checked(p_compile['model'])==checked(execution['compiled_model']),'actual P execution refers to another compiled observer model')
    require(checked(f_compile['model'])!=checked(p_compile['model']),'P compiled model may not impersonate the F compiled model')
    require(f_compile['cwd']==p_compile['cwd'],'native P compiler cwd changed from actual F')
    # Producer outputs must be distinct filesystem objects from every trusted
    # input/receipt/model, even when an alternative path is a hardlink. Equal
    # bytes in a genuinely different file are allowed; SHA equality is not aliasing.
    protected=[stimulus,gold,material,tb,checked(f_compile['model']),checked(p_compile['model'])]
    for reference in [execution_ref,execution['compile_receipt'],*[v for v in refs.values()if type(v)is dict and 'path'in v]]:
        protected.append(Path(reference['path']).resolve(strict=True))
    for compilation in (f_compile,p_compile):
        for role in ('inputs','runtime_dependencies','tools'):
            for item in compilation.get(role,[]):protected.append(Path(item['path']).resolve(strict=True))
    require(not observed.samefile(wave),'native output and VCD alias the same filesystem object')
    for produced,label in ((observed,'output'),(wave,'VCD')):
        for original in protected:
            require(not produced.samefile(original),'native '+label+' aliases a protected input/receipt/model filesystem object')
    argv=execution.get('argv');require(type(argv)is list and all(type(v)is str and v and '\0'not in v for v in argv),'actual native runtime argv missing')
    cwd=Path(execution['cwd']);require(cwd.is_absolute()and cwd.is_dir(),'actual runtime cwd missing')
    end=execution.get('capture_end_fs');start=execution.get('capture_start_fs')
    require(type(start)is int and start>=0,'exact integer native capture start required')
    require(end is None or type(end)is int and end>start,'invalid native capture end')
    names=['STIM','OUT','CHIP_OWN_VCD','CHIP_OWN_START_FS']+(['CHIP_OWN_END_FS']if end is not None else[])
    require(len(argv)==2+len(names),'native argv has extra/missing runtime or capture arguments')
    require(resolve_argument(argv[0],cwd)==runtime and resolve_argument(argv[1],cwd)==checked(p_compile['model']),'actual native argv ran another runtime/model')
    for arg,name in zip(argv[2:],names):require(arg.startswith('+'+name+'='),'native input/output/observer argument role changed')
    for arg,name,path in zip(argv[2:5],names[:3],[material,observed,wave]):
        literal=arg.split('=',1)[1]
        # Check the exact actual argv bytes BEFORE any path resolution. Resolving
        # a long/non-ASCII ref cannot prove what the original packed SV buffer read.
        check_sv_path_literal(literal,profile['SV_plusarg_literal_paths'][name])
        require(resolve_argument(literal,cwd)==path,'actual native argument differs from its artifact ref')
    require(argv[5]=='+CHIP_OWN_START_FS='+str(start),'actual native capture start differs from execution')
    if end is not None:require(argv[6]=='+CHIP_OWN_END_FS='+str(end),'actual native capture end differs from execution')
    actual_end_fs=len(rows)*profile['period_fs']
    require(start<actual_end_fs,'capture starts after the complete original case ended')
    if 'actual_end_time_fs'in execution:require(execution['actual_end_time_fs']==actual_end_fs,'self-declared extension differs from original complete TB duration')
    api_path=checked(refs['canonical_input_api'],API_SHA)
    policy=api_path.with_name('canonical-policy.json');require(sha(policy)==POLICY_FILE_SHA,'qualified canonical API literal policy dependency changed')
    descriptor=document(refs['canonical_configuration'],DESCRIPTOR_SHA)
    api=load(refs['canonical_input_api'],'_fft_native_case_canonical_api',API_SHA)
    configuration_id='n1024_b0_d16_c18_h64'
    canonical=api.canonical_full_input(stimulus,configuration=descriptor,configuration_id=configuration_id,input_format='pinput',case_id=cid)
    actual_canonical=api.canonical_full_input(material,configuration=descriptor,configuration_id=configuration_id,input_format='raw_rows',case_id=cid)
    require(canonical==actual_canonical==registered['canonical_stimulus_sha256'],'native transport complete canonical input differs from original source/registry')
    canonical_policy=registry['canonical_stimulus_policy_sha256']
    require(canonical_policy==api.policy_sha256(),
            'canonical stimulus policy digest differs from independent registry; raw file SHA is not its identity')
    require(registered['oracle_gold_sha256']==refs['oracle_gold']['sha256']
            and registered['samples']==len(rows) and registered['sample_events']==2*len(rows),'complete original registry source/gold/sample identity changed')
    comparator_path=checked(refs['comparator'],COMPARATOR_SHA);text=comparator_path.read_text()
    node=next(n for n in ast.parse(text).body if isinstance(n,ast.FunctionDef)and n.name=='compare_rows')
    namespace={};exec(compile(ast.Module(body=[node],type_ignores=[]),str(comparator_path),'exec'),namespace)
    actual=observed.read_bytes();require(actual.count(b'\n')==len(rows),'native P replay did not emit complete original samples')
    difference=namespace['compare_rows'](actual,expected)
    require(difference is None,'native P output differs from original defined-bit gold: '+str(difference))
    defined=expected.count(b'0')+expected.count(b'1')
    require(defined==registered['oracle_defined_bits'],'original registry defined-bit count changed')
    case_result={'name':cid,'evaluated':True,'passed':True,'detail':'match on every original comparator known bit','samples':len(rows),'oracle_defined_bits':defined,'defined_bits_compared':defined,'cycle_exact':True,'expected_trace_sha256':refs['oracle_gold']['sha256'],'observed_trace_sha256':execution['output']['sha256'],'original_comparator_return':difference}
    return {'qualified':True,'original_function_executed_unmodified':True,
            'functional_case_id':cid,'configuration_id':configuration_id,
            'original_stimulus':refs['original_stimulus'],'original_testbench':refs['original_testbench'],
            'original_complete_input_rows':len(rows),'original_complete_sample_count':len(rows),
            'actual_end_time_fs':actual_end_fs,'observed':execution['output'],'case_result':case_result,
            'canonical_stimulus_sha256':canonical,'actual_transport_canonical_sha256':actual_canonical,
            'reference_gold':refs['oracle_gold'],'full_case_completed':True,'cycle_exact':True,
            'oracle_defined_bits':defined,'defined_bits_compared':defined,
            'canonical_stimulus_policy_sha256':canonical_policy,
            'functional_registry':refs['functional_registry'],
            'comparator':refs['comparator'],'comparator_locator':'compare_rows',
            'comparator_function_source_sha256':hashlib.sha256(ast.get_source_segment(text,node).encode()).hexdigest(),
            'original_manifest':refs['case_manifest'],'oracle_gold':refs['oracle_gold'],
            'native_tb_profile':refs['native_tb_profile'],'execution':execution_ref,
            'scope_of_proof':'Complete original input/row transport and native mixed-phase output comparison only. Central observer compilation projection, physical coverage, native consumed activity and numerical P remain separate mandatory gates.'}
