"""Native row power-only view with a retained, unchanged functional capture.

This task uses three actual compilations: F, F plus the passive observer, and
the same observed design with only undefined initial state determined for P.
The original native-case proof always refers to the second compilation.
"""
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path

RELATION = 'observer_then_official_udp_initialization_third_compilation'


def require(value, message):
    if not value:
        raise ValueError('native power initialization: ' + message)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ref(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': sha(path)}


def checked(item):
    path = Path(item['path']).resolve(strict=True)
    require(sha(path) == item['sha256'], 'artifact changed: ' + str(path))
    return path


def document(item):
    return json.loads(checked(item).read_text())


def save(path, value):
    with Path(path).open('x') as stream:
        stream.write(json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + '\n')


def load(item, name):
    spec = importlib.util.spec_from_file_location(name, checked(item))
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def official_profile(support, compilation):
    item = support['official_functional_profile']
    profile = document(item)
    require(item['sha256'] == 'b3ea5cf3fab16c1dda0fe973d71a964fa1e02bbaf7404a77e96b51feff351a81'
            and profile['defines'] == ['TETRAMAX']
            and profile['must_be_undefined'] == ['NTC', 'RECREM']
            and profile['specify_enabled'] is False and profile['sdf_annotation'] is False,
            'another official functional profile')
    argv = compilation['argv']
    require(argv.count('-DTETRAMAX') == 1 and argv.count('-gno-specify') == 1
            and '-gspecify' not in argv
            and not any(value.startswith(('-DNTC', '-DRECREM')) for value in argv),
            'actual official compiler flags differ')
    return item


def stimulus_view(raw, observed, policy, fill='0', seed=0):
    """Estimate only source-proven unknown SRAM state carried by replayed rdata.

    The actual F pin trace identifies every request an SRAM samples at the
    rising edge. rdata is replayed 1 ns after the edge and holds unless re is 1.
    X bits from never-written words at known in-range addresses, or from the
    SRAM output register before its first read, are original unknown storage
    state. Unknown addresses and unknown written data stay unknown. A fixed
    random bit belongs to one initial storage bit, never to a read event.
    """
    require(fill in ('0', '1', 'random'), 'unknown sensitivity fill')
    require(type(seed) is int, 'invalid sensitivity seed')
    require(policy['format'] == 'fft-native-sram-rdata-initial-state-policy-v1'
            and policy['address_widths'] == [9, 8, 7]
            and policy['data_widths'] == [34, 36, 34]
            and policy['words'] == [512, 256, 128]
            and policy['native_response_fields'] == [5, 6, 7]
            and policy['request_sample_offset_ns'] == 4
            and policy['rising_edge_offset_ns'] == 5
            and policy['read_response_offsets_ns'] == [6]
            and policy['read_before_write_same_edge'] is True
            and policy['rdata_holds_unless_re_is_1'] is True
            and policy['write_requires_we_exactly_1'] is True
            and policy['reset_clears_arrays'] is False,
            'unqualified SRAM source/timing')
    require(raw.endswith(b'\n'), 'complete native rows need final LF')
    require(observed.endswith(b'\n'), 'complete F pin trace needs final LF')
    rows = raw[:-1].split(b'\n')
    outputs = observed[:-1].split(b'\n')
    require(len(rows) == len(outputs), 'F response trace has another row count')
    widths, addresses, words = policy['data_widths'], policy['address_widths'], policy['words']
    # None denotes an original, never-written word. Written X is distinct.
    banks = [[None] * count for count in words]
    held = [None, None, None]
    previous = [None, None, None]
    changed = 0
    unfilled = {'unknown_read_address': 0, 'unknown_written_data': 0, 'out_of_range_read': 0}
    initial_keys = set()
    writes = reads = 0
    result = []
    def chosen(key):
        if fill != 'random':
            return fill
        material = json.dumps({'seed': seed, 'bank': key[0], 'address': key[1], 'bit': key[2]},
                              sort_keys=True, separators=(',', ':')).encode()
        return str(hashlib.sha256(material).digest()[0] & 1)
    for row, output in zip(rows, outputs):
        fields = row.split(b' ')
        pins = output.split(b' ')
        require(len(fields) == 8, 'incomplete native row')
        require(len(pins) == 36, 'incomplete F output row')
        require(all(fields[i] in (b'0', b'1') for i in (0, 1, 4)), 'nonbinary scalar field')
        require(all(len(fields[i]) == 4 and not set(fields[i]) - set(b'0123456789abcdef') for i in (2, 3)), 'invalid hexadecimal field')
        for bank, width in enumerate(widths):
            aw = addresses[bank]
            raddr, waddr, wdata, wen, ren = pins[6 + 5 * bank:11 + 5 * bank]
            require(len(raddr) == len(waddr) == aw and len(wdata) == width and len(wen) == len(ren) == 1
                    and not set(raddr + waddr + wdata + wen + ren) - set(b'01xz'), 'invalid F SRAM pin vector')
            index = 5 + bank
            value = fields[index]
            require(len(value) == width and not set(value) - set(b'01x'), 'invalid native vector')
            if ren == b'1':
                reads += 1
                known_address = not set(raddr) - set(b'01')
                address = int(raddr, 2) if known_address else None
                in_range = known_address and address < words[bank]
                backing = banks[bank][address] if in_range else None
                view = bytearray(value)
                for bit, char in enumerate(view):
                    if char != ord('x'):
                        require(in_range and backing is not None and backing[bit] == char,
                                'known response not supported by preceding real writes')
                        continue
                    if not known_address:
                        unfilled['unknown_read_address'] += 1
                        continue
                    if not in_range:
                        unfilled['out_of_range_read'] += 1
                        continue
                    if backing is not None:
                        # Written unknowns are not free initial SRAM state.
                        unfilled['unknown_written_data'] += 1
                        continue
                    key = (bank, address, width - 1 - bit)
                    view[bit] = ord(chosen(key))
                    initial_keys.add(key)
                    changed += 1
                held[bank] = bytes(view)
            elif previous[bank] is None:
                # The SRAM output register before its first read: original unknown state.
                require(value == b'x' * width, 'SRAM output before its first read must be unknown')
                view = bytearray(value)
                for bit in range(width):
                    key = (bank, 'rdata', width - 1 - bit)
                    view[bit] = ord(chosen(key))
                    initial_keys.add(key)
                    changed += 1
                held[bank] = bytes(view)
            else:
                require(value == previous[bank], 'replayed SRAM output changed without a read')
                changed += sum(1 for a, b in zip(value, held[bank]) if a != b)
            previous[bank] = value
            fields[index] = held[bank]
            if wen == b'1':
                require(not set(waddr) - set(b'01'), 'cannot prove SRAM write address')
                address = int(waddr, 2)
                if address < words[bank]:
                    banks[bank][address] = bytes(wdata)
                writes += 1
        result.append(b' '.join(fields))
    view = b'\n'.join(result) + b'\n'
    return view, {'format':'chip-native-power-storage-response-determinization-v1',
                  'rule':'fft-power-only-proven-sram-initial-state-v1',
                  'source_stimulus_sha256':hashlib.sha256(raw).hexdigest(),
                  'source_functional_output_sha256':hashlib.sha256(observed).hexdigest(),
                  'external_storage_policy_sha256':hashlib.sha256(
                      (json.dumps(policy, indent=2, sort_keys=True)+'\n').encode()).hexdigest(),
                  'power_stimulus_sha256':hashlib.sha256(view).hexdigest(),
                  'fill':fill,'seed':seed if fill == 'random' else None,
                  'rows':len(rows),'native_fields':[5,6,7],
                  'determinized_bits':changed,'distinct_initial_storage_bits':len(initial_keys),
                  'actual_write_events':writes,'actual_read_events':reads,'unreplaced_unknown_bits':unfilled,
                  'random_key':'seed + bank + address (or rdata register) + bit, persistent across repeated reads and resets',
                  'other_fields_unchanged':True,
                  'timing_unchanged':True,'functional_inputs_unchanged':True}


def binding_for(source, compilation_ref, initialization, validator):
    compilation = document(compilation_ref)
    step = validator.check_step(compilation, 0)
    result = deepcopy(source)
    result.update(compiler_receipt=compilation_ref,
                  compiled_model=compilation['model'], compilation_steps=[step],
                  power_initialization=initialization,
                  scope='Accepted F graph with a separately regenerated P-only initial-state view; F source is unchanged.')
    return result


def capture(source_case_path, work, config_path, manager):
    """Create real P artifacts after the ordinary native F capture succeeded."""
    cfg = json.loads(Path(config_path).read_text())
    support = cfg['direct_netlist_runtime']
    rule_ref = support['power_initialization_rule']
    rule = load(rule_ref, '_native_power_rule')
    validator = load(support['functional_binding'], '_native_power_binding')
    source_case_ref = ref(source_case_path)
    source_case = document(source_case_ref)
    source_binding = document(source_case['power_binding'])
    source_execution = document(source_case['execution'])
    original_compile = document(source_binding['compiler_receipt'])
    work = Path(work).absolute();work.mkdir(mode=0o755)
    catalog_ref = support['official_state_catalog']
    policy_ref = support['external_storage_policy']
    profile_ref = official_profile(support, original_compile)
    view, clones, state = rule.derive(checked(source_binding['functional_simulation']),
        checked(cfg['simulation_model']), fill='0', catalog_path=checked(catalog_ref))
    view_path = work/'power-view.v';view_path.write_bytes(view)
    clone_path = work/'official-power-clones.v';clone_path.write_bytes(clones)
    save(work/'state.json', state)
    material_bytes, stimulus = stimulus_view(checked(source_execution['stimulus']).read_bytes(),
        checked(source_execution['output']).read_bytes(), document(policy_ref))
    save(work/'stimulus.json', stimulus)
    startup = load(support['power_startup_transform'], '_native_power_startup')
    require(ref(startup.policy_path()) == support['power_startup_policy'], 'startup policy changed')
    original_tb = checked(source_case['original_testbench'])
    power_tb = work/'power-testbench.sv'
    startup.write(original_tb, power_tb, work/'power-testbench.json')
    initialization = {'power_testbench':ref(work/'power-testbench.json'), 'rule':rule_ref, 'official_state_catalog':catalog_ref,
                      'official_functional_profile':profile_ref, 'power_cells':ref(clone_path),
                      'external_storage_policy':policy_ref, 'state':ref(work/'state.json'),
                      'stimulus':ref(work/'stimulus.json'), 'power_view':ref(view_path)}
    modeldir = Path(original_compile['cwd'])
    model = modeldir/('native-power-zero-'+hashlib.sha256(str(work).encode()).hexdigest()[:16]+'.vvp')
    argv = list(original_compile['argv'])
    argv[argv.index('-o')+1] = str(model)
    old_view = checked(source_binding['functional_simulation'])
    require(argv.count(str(old_view)) == 1, 'F view must be a single compiler input')
    argv[argv.index(str(old_view))] = str(view_path)
    require(argv.count(str(original_tb)) == 1, 'original TB must be a single compiler input')
    argv[argv.index(str(original_tb))] = str(power_tb)
    original_model = checked(cfg['simulation_model'])
    require(argv.count(str(original_model)) == 1, 'original official model is not a single input')
    argv.insert(argv.index(str(original_model))+1, str(clone_path))
    inputs = deepcopy(original_compile['inputs'])
    found = 0
    for entry in inputs:
        if Path(entry['path']).resolve() == old_view:
            found += 1
            entry.update(path=str(view_path), argv_path=str(view_path),
                         sha256_before=sha(view_path), sha256_after=sha(view_path))
    require(found == 1, 'ambiguous F source in compilation')
    found_tb = 0
    for entry in inputs:
        if Path(entry['path']).resolve() == original_tb:
            found_tb += 1
            entry.update(path=str(power_tb), argv_path=str(power_tb),
                         sha256_before=sha(power_tb), sha256_after=sha(power_tb))
    require(found_tb == 1, 'ambiguous F TB in compilation')
    positions = [index for index, entry in enumerate(inputs) if Path(entry['path']).resolve() == original_model]
    require(len(positions) == 1, 'original official source missing from input inventory')
    inputs.insert(positions[0]+1, dict(path=str(clone_path),argv_path=str(clone_path),
        sha256_before=sha(clone_path),sha256_after=sha(clone_path)))
    compilation = manager.run_process(argv,modeldir,600,uid=original_compile['compiler_uid'],
                                      stem='power-zero-compile',log_dir=work)
    require(compilation.get('exit_code') == 0 and compilation.get('timed_out') is False
            and compilation.get('cleanup_errors') == [] and compilation.get('owned_process_tree_reaped') is True,
            'P compilation failed or cleanup was incomplete')
    for entry in inputs:entry['sha256_after'] = sha(entry['path'])
    compilation.update(format=original_compile['format'],inputs=inputs,
        inputs_unchanged=all(r['sha256_before']==r['sha256_after'] for r in inputs),
        tools=original_compile['tools'],runtime_dependencies=original_compile['runtime_dependencies'],
        compiler_profile=original_compile['compiler_profile'],model={**ref(model),'argv_path':str(model)})
    save(work/'compilation.json',compilation)
    power_binding = binding_for(source_binding,ref(work/'compilation.json'),initialization,validator)
    save(work/'binding.json',power_binding)
    folder=work/'case';folder.mkdir(mode=0o755);os.chown(folder,1300,1300)
    material=folder/'input.rows';material.write_bytes(material_bytes);material.chmod(0o444)
    observed=folder/'observed.txt';wave=folder/'own.vcd'
    argv=list(source_execution['argv'])
    argv[1]=str(model)
    replacements={'STIM':material,'OUT':observed,'CHIP_OWN_VCD':wave}
    for index,arg in enumerate(argv):
        for name,path in replacements.items():
            if arg.startswith('+'+name+'='):argv[index]='+'+name+'='+str(path)
    for path,cap in ((material,511),(observed,511),(wave,1023)):
        require(len(str(path).encode('ascii'))<=cap,'P path exceeds native packed buffer')
    before={str(path):sha(path) for path in (material,model,checked(source_case['observer_source']),checked(source_case['original_testbench']))}
    execution=manager.run_process(argv,folder,1800,uid=1300,stem='power-zero-case',log_dir=work)
    require(execution.get('exit_code') == 0 and execution.get('timed_out') is False
            and execution.get('cleanup_errors') == [] and execution.get('owned_process_tree_reaped') is True,
            'P capture failed or cleanup was incomplete')
    execution.update(format=source_execution['format'],inputs_unchanged=all(sha(p)==h for p,h in before.items()),
        stimulus=ref(material),output=ref(observed),vcd={**ref(wave),'scope':source_case['scope']},
        compile_receipt=ref(work/'compilation.json'),compiled_model=ref(model),
        capture_start_fs=source_execution['capture_start_fs'],capture_end_fs=source_execution['capture_end_fs'],
        actual_end_time_fs=source_execution['actual_end_time_fs'])
    save(work/'execution.json',execution)
    result=dict(source_case,execution=ref(work/'execution.json'),power_binding=ref(work/'binding.json'),
                functional_capture=source_case_ref,power_initialization=initialization)
    save(work/'case.json',result)
    return result


def verify(case, source_case, binding, cfg, source_proof):
    """Replay the transformation and validate actual P compilation/execution."""
    support=cfg['direct_netlist_runtime']
    initialization=case['power_initialization']
    require(initialization['rule']==support['power_initialization_rule'],'another initialization rule')
    require(initialization['official_state_catalog']==support['official_state_catalog']
            and initialization['external_storage_policy']==support['external_storage_policy'],
            'another native state catalog or external storage policy')
    rule=load(initialization['rule'],'_native_reverify_power_rule')
    validator=load(support['functional_binding'],'_native_reverify_power_binding')
    startup = load(support['power_startup_transform'], '_native_reverify_startup')
    require(ref(startup.policy_path()) == support['power_startup_policy'], 'startup policy changed')
    startup_proof = startup.verify(initialization['power_testbench'], source_case['original_testbench'])
    original_tb = checked(source_case['original_testbench'])
    power_tb = checked(startup_proof['power_testbench'])
    source_binding=document(source_case['power_binding'])
    power_binding=document(case['power_binding'])
    source_compile=document(source_binding['compiler_receipt'])
    power_compile=document(power_binding['compiler_receipt'])
    source_execution=document(source_case['execution'])
    execution=document(case['execution'])
    require(initialization['official_functional_profile'] == official_profile(support,source_compile)
            == official_profile(support,power_compile),'official profile changed between compilations')
    state=rule.verify(checked(binding['functional_simulation']),checked(cfg['simulation_model']),
        checked(initialization['power_view']),checked(initialization['power_cells']),
        checked(initialization['state']),fill='0',catalog_path=checked(initialization['official_state_catalog']))
    source_material=checked(source_execution['stimulus'])
    material,stimulus=stimulus_view(source_material.read_bytes(),
        checked(source_execution['output']).read_bytes(), document(initialization['external_storage_policy']))
    require(checked(execution['stimulus']).read_bytes()==material and document(initialization['stimulus'])==stimulus,
            'P stimulus changed beyond the declared storage-response initialization')
    require(power_binding==binding_for(source_binding,power_binding['compiler_receipt'],initialization,validator),
            'P binding cannot be regenerated from its original F capture')
    validator.check_step(source_compile,0);validator.check_step(power_compile,0)
    for key in ('format','cwd','tools','runtime_dependencies','compiler_uid','compiler_profile'):
        require(source_compile[key]==power_compile[key],'P compiler changed '+key)
    left=list(source_compile['argv']);right=list(power_compile['argv'])
    left[left.index('-o')+1]='<output>';right[right.index('-o')+1]='<output>'
    functional=checked(binding['functional_simulation']);power_view=checked(initialization['power_view'])
    require(left.count(str(functional))==right.count(str(power_view))==1,'P source occurs more than once')
    left[left.index(str(functional))]='<view>';right[right.index(str(power_view))]='<view>'
    power_cells=checked(initialization['power_cells'])
    official_model=checked(cfg['simulation_model'])
    require(right.count(str(power_cells))==1 and right.count(str(official_model))==1,
            'P must compile original official source and exactly one derived clone source')
    require(right.index(str(power_cells))==right.index(str(official_model))+1,
            'private clone source changed the original input order')
    right.remove(str(power_cells))
    require(left.count(str(original_tb)) == right.count(str(power_tb)) == 1, 'P TB must occur exactly once')
    left[left.index(str(original_tb))] = '<exact-startup-testbench>'
    right[right.index(str(power_tb))] = '<exact-startup-testbench>'
    require(left==right,'P compilation changed flags/source order/observer')
    a=source_compile['inputs'];b=list(power_compile['inputs'])
    positions=[index for index,item in enumerate(b)if Path(item['path']).resolve()==power_cells]
    require(len(b)==len(a)+1 and len(positions)==1,'P must add exactly one clone input')
    clone_index=positions[0]
    require(clone_index>0 and Path(b[clone_index-1]['path']).resolve()==official_model,
            'P input inventory reordered original official source')
    clone_input=b.pop(clone_index)
    require(clone_input==dict(path=str(power_cells),argv_path=str(power_cells),
            sha256_before=sha(power_cells),sha256_after=sha(power_cells)),
            'P clone source identity changed')
    for original,derived in zip(a,b):
        expected=deepcopy(original)
        if Path(original['path']).resolve()==functional:
            expected.update(path=str(power_view),argv_path=str(power_view),sha256_before=sha(power_view),sha256_after=sha(power_view))
        elif Path(original['path']).resolve()==original_tb:
            expected.update(path=str(power_tb),argv_path=str(power_tb),sha256_before=sha(power_tb),sha256_after=sha(power_tb))
        require(derived==expected,'P compilation input changed beyond initial state and exact external declaration startup')
    projection=load(support['observer_projection'],'_native_power_precision')
    require(projection.vvp_precision_fs(source_compile['model'])==projection.vvp_precision_fs(power_compile['model'])==1000,
            'P compilation changed simulator precision')
    for key in ('format','compiler_uid','capture_start_fs','capture_end_fs','actual_end_time_fs'):
        require(execution[key]==source_execution[key],'P execution changed '+key)
    require(execution.get('exit_code')==0 and execution.get('timed_out') is False
            and execution.get('cleanup_errors')==[] and execution.get('owned_process_tree_reaped') is True
            and execution.get('inputs_unchanged') is True,'P capture did not complete cleanly')
    require(execution['compile_receipt']==power_binding['compiler_receipt']
            and execution['compiled_model']=={k:v for k,v in power_binding['compiled_model'].items() if k!='argv_path'},
            'P execution ran another compilation/model')
    wanted=list(source_execution['argv']);wanted[1]=str(checked(power_binding['compiled_model']))
    for index,arg in enumerate(wanted):
        for role,key in [('STIM','stimulus'),('OUT','output'),('CHIP_OWN_VCD','vcd')]:
            if arg.startswith('+'+role+'='):wanted[index]='+'+role+'='+str(checked(execution[key]))
    require(wanted==execution['argv'],'P runtime options or time window changed')
    protected=[checked(binding['functional_simulation']),functional,power_view,power_cells,official_model,source_material,
               checked(source_case['execution']),checked(source_case['power_binding']),
               checked(source_execution['output']),checked(source_execution['vcd']),
               checked(source_proof['reference_gold']),checked(execution['stimulus']),checked(power_binding['compiled_model'])]
    observed=checked(execution['output']);wave=checked(execution['vcd'])
    require(not observed.samefile(wave),'P output aliases waveform')
    for made in (observed,wave):
        require(not any(made.samefile(path) for path in protected),'P output aliases original/source/model')
    comparator=load(source_proof['comparator'],'_native_zero_comparator')
    raw=observed.read_bytes();gold=checked(source_proof['reference_gold']).read_bytes()
    require(raw.count(b'\n')==source_proof['original_complete_sample_count'],'P output is not complete')
    mismatch=comparator.compare_rows(raw,gold)
    require(mismatch is None,'P output differs at reference-defined bit: '+str(mismatch))
    return {'format':'chip-official-udp-power-initialization-proof-v1','qualified':True,'passed':True,
            'compilation_relation':RELATION,'state':state,'stimulus':stimulus,'power_testbench':startup_proof,
            'source_native_proof_observed':source_proof['observed'],
            'power_observed':execution['output'],'power_binding':case['power_binding'],
            'power_view':initialization['power_view'],'power_cells':initialization['power_cells'],
            'official_functional_profile':initialization['official_functional_profile'],'rule':initialization['rule'],
            'source_capture':case['functional_capture'],'samples':source_proof['original_complete_sample_count'],
            'oracle_defined_bits':source_proof['oracle_defined_bits'],
            'functional_initial_state_unchanged':True,'physical_netlist_unchanged':True,
            'power_global_precision_fs':1000,'functional_global_precision_fs':1000,'actual_global_precision_fs':1000}
