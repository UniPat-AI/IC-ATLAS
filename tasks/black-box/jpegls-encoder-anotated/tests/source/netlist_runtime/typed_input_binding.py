"""Read-only exact original-file binding for typed static cycle transport.

No expected-output comparison, state fill, simulator or P mathematics.
The trusted private transport profile describes the original public protocol.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import re

CYCLE_SHA = 'de81556e07c31d2ec5d2f5e27c5b3437fa287a7956d63217b86d0c337cffd840'
RUNTIME_SHA='bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
STARTUP_SHA='914682a55962016b6eddb77eb98b528b4e68467fd0c6c95ed90752448bd14699'


def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb')as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()


def checked(ref):
    path=Path(ref['path']).resolve(strict=True)
    if sha(path)!=ref['sha256']:raise ValueError('trusted original/actual input artifact changed: '+str(path))
    return path


def load(ref,name):
    path=checked(ref);spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module


def document(ref):return json.loads(checked(ref).read_text())


def native_path(value,cwd):
    if not isinstance(value,str):raise ValueError('native path must be literal string')
    try:raw=value.encode('ascii')
    except UnicodeEncodeError:raise ValueError('actual native path must be ASCII')
    if not raw or len(raw)>1023 or b'\0'in raw:raise ValueError('actual native path exceeds parser capacity')
    path=Path(value)
    return (path if path.is_absolute()else cwd/path).resolve(strict=True)


def verify_typed_input(execution_ref,binding_ref,interface_ref,original_stimulus_ref,
                       transport_profile_ref,cycle_runtime_ref):
    """Trusted refs come from independent original registry/config, not execution.

    Original and consumed rowfile bytes must be exactly equal. Decimal, binary
    four-state and hexadecimal fields are validated in original declared order;
    they are never converted to two-state packed words.
    """
    if cycle_runtime_ref['sha256']!=CYCLE_SHA:raise ValueError('unsupported typed cycle source')
    cycle=load(cycle_runtime_ref,'_typed_cycle_input_producer')
    interface=document(interface_ref);profile=document(transport_profile_ref)
    if profile.get('format')!='chip-typed-static-cycle-transport-profile-v2':raise ValueError('independent original typed protocol profile required')
    clock=profile['clock_port'];cycle.interface_schema(interface,clock)
    pins=[name for name in interface['inputs']if name!=clock]
    if (profile.get('interface')!=interface_ref or profile.get('input_port_order')!=list(interface['inputs'])
            or profile.get('output_port_order')!=list(interface['outputs'])
            or profile.get('input_format_order')!=pins
            or profile.get('public_input_initialization')!='static_zero_declarations_before_initial_processes'
            or profile.get('fall_boundary_policy')!='same_active_group_as_following_row_input_assignment'
            or profile.get('period_fs')!=10000000 or profile.get('sample_fs')!=4000000
            or profile.get('late_inputs')!=cycle.late_inputs(interface,clock) or profile.get('late_drive_fs')!=cycle.LATE_DRIVE_FS
            or profile.get('late_input_initialization')!='unknown_until_late_drive'
            or profile.get('post_outputs')!=cycle.post_outputs(interface) or profile.get('post_sample_fs')!=cycle.POST_SAMPLE_FS):
        raise ValueError('trusted typed original clock/input/order protocol differs')
    formats={pin:profile['input_formats'][pin]for pin in pins}
    cycle.format_schema(interface,clock,formats)
    release_ref={'path':str(checked(transport_profile_ref).parent/'runtime-release.json'),'sha256':'fbe97f16876553240ca2bfd6e7b3012c9db89b2d71a823cd4907402d5ab36c10'}
    release=document(release_ref)
    if release.get('format')!='chip-official-nangate-scoring-release-v1' or release['transport_profile']['sha256']!=transport_profile_ref['sha256']:
        raise ValueError('released transport identity differs')
    execution=document(execution_ref);binding=document(binding_ref)
    if binding.get('format')!='chip-submitted-netlist-functional-binding-v1' or binding.get('mapping_executed')is not False:raise ValueError('actual direct-netlist functional binding required')
    if (execution.get('format')!='chip-direct-netlist-cycle-execution-v1'
            or type(execution.get('exit_code'))is not int or execution['exit_code']!=0
            or execution.get('timed_out')is not False or execution.get('cleanup_errors')!=[]
            or execution.get('inputs_unchanged',True)is not True
            or execution.get('stimulus_unchanged')is not True
            or execution.get('producer_source_sha256')!=CYCLE_SHA
            or execution.get('runtime_source_sha256')!=RUNTIME_SHA
            or execution.get('public_input_initialization')!=profile['public_input_initialization']
            or execution.get('fall_boundary_policy')!=profile['fall_boundary_policy']):
        raise ValueError('successful complete exact typed producer/runtime execution required')
    for name,other in [('compiled_model','compiled_model'),('compile_receipt','compiler_receipt')]:
        if checked(execution[name])!=checked(binding[other]) or execution[name]['sha256']!=binding[other]['sha256']:
            raise ValueError('typed execution uses another actual model/compilation')
    compiler=document(binding['compiler_receipt'])
    official={'model_sha256':'7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363','functional_profile_sha256':'b3ea5cf3fab16c1dda0fe973d71a964fa1e02bbaf7404a77e96b51feff351a81','flags':['-g2012','-gno-specify','-DTETRAMAX'],'NTC':False,'RECREM':False,'SDF':False}
    if compiler.get('official_cell_profile')!=official or release.get('official_cell_profile')!=official:
        raise ValueError('actual compile and released official functional profile differ')
    for step in compiler.get('steps',[compiler]):
        if step['argv'][1:4]!=official['flags'] or step['argv'][4:6]!=['-s','cp_netlist_tb']:
            raise ValueError('actual compiler flags differ from the fixed official profile')
    functional_tb=cycle.testbench(interface,clock,formats)
    expected_tb=hashlib.sha256(functional_tb.encode()).hexdigest()
    if expected_tb!=release['compiled_protocol_sha256']:raise ValueError('compiled protocol differs from author-sealed transport')
    startup_proof=None
    if binding.get('role')=='power_only_official_udp_initial_state_estimate':
        startup_proof=compiler.get('power_startup')
        if startup_proof!=binding.get('power_startup') or not isinstance(startup_proof,dict) or startup_proof['transform']['sha256']!=STARTUP_SHA:
            raise ValueError('exact P-only external startup binding required')
        startup=load(startup_proof['transform'],'_typed_input_power_startup')
        startup.verify(functional_tb,checked(compiler['power_startup_testbench']),startup_proof)
        expected_tb=startup_proof['power_testbench_sha256']
    elif 'power_startup' in compiler or 'power_startup' in binding:
        raise ValueError('P startup must never be attached to the functional compilation')
    if not any(item.get('sha256_before')==expected_tb and item.get('sha256_after')==expected_tb and sha(item['path'])==expected_tb
               for step in compiler.get('steps',[compiler])for item in step['inputs']):
        raise ValueError('compiled TB is not the actual trusted typed protocol')
    if (compiler.get('input_format_order')!=pins or compiler.get('input_formats')!=formats
            or compiler.get('stimulus_transport')!='original_typed_rowfile_copy2_v1'):
        raise ValueError('typed compile receipt encoding/order differs')
    original=cycle.validate_stimulus(original_stimulus_ref,interface,clock,formats)
    stimulus=checked(execution['stimulus']);observed=checked(execution['output']);model=checked(execution['compiled_model']);plugin=checked(execution['plugin'])
    if (sha(stimulus)!=original['sha256'] or execution['stimulus'].get('original_sha256')!=original['sha256']
            or Path(execution['stimulus'].get('original_path','')).resolve()!=checked(original_stimulus_ref)
            or execution.get('actual_stimulus_sha256_after')!=original['sha256']
            or execution.get('original_stimulus_sha256_after')!=original['sha256']
            or execution['stimulus'].get('input_format_order')!=pins or execution['stimulus'].get('input_formats')!=formats
            or execution.get('original_complete_input_rows')!=original['rows']):
        raise ValueError('actual consumed full rowfile is not byteexact original input')
    if not any(dep.get('sha256')==execution['plugin']['sha256'] and checked(dep)==plugin for dep in compiler['runtime_dependencies']):
        raise ValueError('actual named plugin is absent from compile runtime closure')
    role_paths=[stimulus,observed,model,plugin]+([checked(execution['vcd'])]if execution.get('vcd')is not None else[])
    if len(set(role_paths))!=len(role_paths) or len({(p.stat().st_dev,p.stat().st_ino)for p in role_paths})!=len(role_paths):raise ValueError('native model/input/output/plugin/waveform roles may not alias')
    argv=execution['argv'];cwd=Path(execution['cwd']).resolve(strict=True)
    expected=[compiler['tools'][1]['path'],'-n','-M',str(plugin.parent),'-m',plugin.stem,str(model)]
    if argv[:7]!=expected:raise ValueError('actual vvp/plugin/model argv roles differ')
    if checked(compiler['tools'][1])!=Path(argv[0]).resolve(strict=True):raise ValueError('actual vvp changed')
    remaining=argv[7:];capturing=execution.get('vcd')is not None
    options=['+INPUT=','+OUTPUT=']+(['+OWN_VCD=','+OWN_START_FS=']if capturing else[])
    if execution.get('capture_end_fs')is not None:options+=['+OWN_END_FS=']
    if len(remaining)!=len(options)or any(not isinstance(word,str)or not word.startswith(prefix)for word,prefix in zip(remaining,options)):
        raise ValueError('actual typed runtime arguments extra/missing/reordered')
    values=[word[len(prefix):]for word,prefix in zip(remaining,options)]
    if native_path(values[0],cwd)!=stimulus or native_path(values[1],cwd)!=observed:raise ValueError('actual INPUT/OUTPUT argument is another file')
    if capturing:
        if native_path(values[2],cwd)!=checked(execution['vcd'])or execution['vcd'].get('scope')!='cp_netlist_tb/dut_inst':raise ValueError('actual ownVCD path/scope differs')
        for text,key in [(values[3],'capture_start_fs')]+([(values[4],'capture_end_fs')]if len(values)>4 else[]):
            if not re.fullmatch('[0-9]+',text)or type(execution.get(key))is not int or int(text)!=execution[key]or not 0<=int(text)<2**64:raise ValueError('actual capture argument differs')
    elif execution.get('capture_start_fs')is not None or execution.get('capture_end_fs')is not None:raise ValueError('capture boundary without waveform')
    if execution.get('capture_end_fs')is not None and not execution['capture_start_fs']<execution['capture_end_fs']:
        raise ValueError('capture end must be after start')
    if execution.get('capture_end_stops_dump_only')is not True:raise ValueError('capture end cannot truncate original functional case')
    outputs=observed.read_text(encoding='ascii').splitlines()
    if len(outputs)!=original['rows']:raise ValueError('actual typed sample output partial or extra')
    schema=cycle.row_outputs(interface)
    for line in outputs:
        fields=line.split()
        if len(fields)!=len(schema)or any(len(word)!=bits or set(word)-set('01xz')for word,bits in zip(fields,schema.values())):
            raise ValueError('typed native output full-width four-state schema changed')
    for ref in (execution_ref,binding_ref,interface_ref,original_stimulus_ref,transport_profile_ref,cycle_runtime_ref,
                release_ref,execution['stimulus'],execution['output'],execution['compiled_model'],execution['compile_receipt'],execution['plugin']):checked(ref)
    return {'format':'chip-direct-netlist-typed-cycle-input-binding-v1','qualified':True,
            'actual_stimulus':execution['stimulus'],'original_stimulus':dict(original_stimulus_ref),
            'rows':original['rows'],'original_complete_input_rows':original['rows'],
            'actual_end_time_fs':original['rows']*10000000,
            'interface':dict(interface_ref),'transport_profile':dict(transport_profile_ref),'cycle_runtime':dict(cycle_runtime_ref),
            'trusted_protocol_release':release_ref,'author_protocol_identity_sha256':profile['author_protocol_identity_sha256'],
            'compiled_testbench_sha256':expected_tb,'checker_sha256':sha(__file__),
            'power_startup':startup_proof,
            'public_input_initialization':profile['public_input_initialization'],'fall_boundary_policy':profile['fall_boundary_policy'],
            'input_formats':formats,'input_format_order':pins,'four_state_input_preserved':True,
            'scope':'Exact whole original typed rowfile bytes, actual full compiled protocol and runtime argv; output semantics remain original comparator. No two-state coercion or numerical algorithm.'}
