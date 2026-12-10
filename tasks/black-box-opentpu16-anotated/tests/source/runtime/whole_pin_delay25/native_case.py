"""Source-specific complete #1/#25 whole-pin receipt reader; no P algorithm.

The original driver, comparer, native model and actual R7 receipts are read.
Reference source qualification remains distinct from ordinary complete F.
Physical-pin knownness and consumed native power require the shared core.
The power waveform comes from a separate compilation of the public power-only
INIT x->0 view of the same accepted netlist; F has unknown state until real pin transactions.
"""
import hashlib
import gzip
import importlib.util
import json
import math
from pathlib import Path
import re
from decimal import Decimal

PINS = {
    'startup_policy': 'd46821f8bbcafa5850254a7def7a4375514ec9b5371dd000991ad088067e34e8',
    'startup_transform': '30c230bae42a4887f2dfce79291ed08779301f918c3a2b297302f11b7ff27a04',
    'official_helper': 'f5f65c99740bef6400f9bce7e9e5de16cb8d918b6ee58ad1daff6cf1d988378f',
    'private_catalog': '760c3ddf96fdeabb6437554535259a5ff7b85c9ffe5b3c8a5b51981ad64671fd',
    'functional_profile': 'e92debf6b756b21e14f93445a86672124202349f2a377538982abd10ae656b15',
    'driver': '8d8089f9b5ad56d4cd09188a51917954177ed4a773848bff377fbe764b1b14a0',
    'interface': 'ce5c0e141ba2ada033bee5f3a8f1d6a1d05cb5620c7d793b26254886a48c6443',
    'original_comparer': 'e998ec671bb285dc17d4c0e1d0eecd171ed142a51e9141dbe3629aae8762eebf',
    'fixed_cells': '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363',
    'functional_registry': '894847f3fb24cb2c29dee4e018e1f2e02a1732421697e53249a25450389cffb1',
    'runtime': 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd',
    'library': '8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1',
    'reference_source_qualification': 'b88db8787b88b7eb83eb0ab43cd6f03b64bed5feb51f85545f9f6176470f18e6',
    'fixed_plan': '0616fe407c2cfc5cc6ff8f1b4d387867144b67c2344addd02fcef8071f5bc868',
    'power_warmup': '64b66b97b81c44cf1d48eb2508f0856a537543e46c2f9c832c3d2243441725d5',
    'power_warmup_policy': '6b1b97833e564e1f9cbfc43f5167863f5b9741a1c529e0614ac8ef83f95b3572',
    'storage_responses': '798bd35498445f8b851dbc8e1052c568fd7057472f43220a17f182c2aaa15f9c',
    'power_init': '1035f054b6a3e4c743881a4cfc34c2abcf2154d62695bdd2c798ef36de3ce2e3',
}
# clx-tpl2-B-v1: case and window per record from the pinned fixed source plan


def need(value, reason):
    if not value:
        raise ValueError(reason)


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


class Reader:
    def __init__(self):
        self.inputs = {}
        self.aliases = {}

    def path(self, ref, expected=None, *, tool_alias=False):
        need(type(ref) is dict and type(ref.get('path')) is str,
             'explicit trusted artifact ref required')
        p = Path(ref['path'])
        digest = ref.get('sha256')
        need(p.is_absolute() and p.is_file() and (tool_alias or not p.is_symlink())
             and type(digest) is str and re.fullmatch('[0-9a-f]{64}', digest)
             and (expected is None or digest == expected), 'artifact identity differs')
        literal, p = p, p.resolve()
        need(literal not in self.aliases or self.aliases[literal] == p, 'tool alias target changed')
        self.aliases[literal] = p
        need(p not in self.inputs or self.inputs[p] == digest, 'conflicting artifact refs')
        if p not in self.inputs:
            need(sha(p) == digest, 'artifact changed: ' + str(p))
            self.inputs[p] = digest
        return p

    def doc(self, ref, expected=None):
        result = json.loads(self.path(ref, expected).read_text())
        need(type(result) is dict, 'trusted JSON object required')
        return result

    def module(self, ref, expected):
        spec = importlib.util.spec_from_file_location('_whole_pin_original_compare', self.path(ref, expected))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def finish(self):
        need(all(p.resolve(strict=True) == target for p, target in self.aliases.items())
             and all(sha(p) == digest for p, digest in self.inputs.items()),
             'source changed while inspecting complete native case')


def _int(value, label, *, positive=False):
    need(type(value) is int and value >= (1 if positive else 0), 'strict integer required: ' + label)
    return value


def _runtime(reader, actual, supervisor_ref, request_ref, child_ref, stdout_ref, stderr_ref):
    """Check the actual no-stdin R7 process, including child UID/PID/start."""
    need(actual.get('runtime_source_sha256') == PINS['runtime']
         and actual.get('runtime_receipt') == supervisor_ref
         and type(actual.get('exit_code')) is int and actual['exit_code'] == 0
         and actual.get('timed_out') is False and actual.get('cleanup_errors') == []
         and actual.get('owned_process_tree_reaped') is True
         and actual.get('stdin_policy') == 'DEVNULL' and 'stdin_binding' not in actual,
         'complete successful original R7 execution required')
    supervisor, request = reader.doc(supervisor_ref), reader.doc(request_ref)
    child = reader.doc(child_ref)
    uid = _int(actual.get('compiler_uid'), 'actual UID')
    need(uid == 1002, 'whole-pin family requires actual UID1002')
    for row, kind in [(supervisor, 'chip-bounded-subtree-runtime-v1'),
                      (request, 'chip-bounded-subtree-request-v1')]:
        need(row.get('format') == kind and row.get('runtime_sha256') == PINS['runtime']
             and row.get('argv') == actual['argv'] and row.get('cwd') == actual['cwd']
             and type(row.get('tool_uid')) is int and row['tool_uid'] == uid
             and row.get('execution_policy') == 'inherited_file_stdio_v1',
             'actual R7 request/supervisor identity differs')
    need(supervisor.get('status') == 'passed' and supervisor.get('exit_code') == 0
         and type(supervisor.get('exit_code')) is int and supervisor.get('timed_out') is False
         and supervisor.get('cleanup_errors') == [] and supervisor.get('signals') == []
         and supervisor.get('owned_remaining') == []
         and supervisor.get('owned_process_group_reaped') is True
         and supervisor.get('owned_process_tree_reaped') is True
         and supervisor.get('subreaper_isolated_per_call') is True,
         'actual R7 native tree did not finish and drain')
    pid = _int(supervisor.get('pid'), 'native PID', positive=True)
    start = _int(supervisor.get('pid_start_ticks'), 'native PID start', positive=True)
    _int(supervisor.get('supervisor_pid'), 'supervisor PID', positive=True)
    _int(supervisor.get('supervisor_start'), 'supervisor PID start', positive=True)
    need(type(supervisor.get('owned_pid_start_ticks')) is dict
         and type(supervisor['owned_pid_start_ticks'].get(str(pid))) is int
         and supervisor['owned_pid_start_ticks'][str(pid)] == start,
         'native PID/start ownership differs')
    need(_int(child.get('pid'), 'child PID', positive=True) == pid
         and _int(child.get('uid'), 'child UID') == uid
         and _int(child.get('euid'), 'child EUID') == uid
         and child.get('signal_mask') == [], 'actual child identity differs')
    timeout = request.get('limits', {}).get('timeout_sec')
    seconds, elapsed = supervisor.get('seconds'), actual.get('elapsed_seconds')
    need(all(type(v) in (int, float) and math.isfinite(v) and v > 0
             for v in (timeout, seconds, elapsed)) and elapsed >= seconds
         and supervisor.get('limits') == request.get('limits'),
         'actual bounded process timing/limits differ')
    log = reader.path(stdout_ref)
    need(Path(supervisor['log']).resolve() == log
         and request['log'] == supervisor['log']
         and Path(request['receipt']).resolve() == reader.path(supervisor_ref)
         and Path(request['stderr_log']).resolve() == reader.path(stderr_ref)
         and Path(str(log) + '.runtime-request.json').resolve() == reader.path(request_ref)
         and Path(str(log) + '.child-limits.json').resolve() == reader.path(child_ref)
         and actual['stdout_sha256'] == stdout_ref['sha256']
         and actual['stderr_sha256'] == stderr_ref['sha256'],
         'actual stdio/request/child artifacts are detached')
    return {'runtime_receipt': supervisor_ref, 'runtime_request': request_ref,
            'child_limits': child_ref, 'pid': pid, 'pid_start_ticks': start, 'uid': uid}


def _rows(path, width, count):
    with (gzip.open(path,'rt',encoding='ascii',newline='') if path.suffix=='.gz' else path.open('rt',encoding='ascii',newline='')) as stream:
        for _ in range(count):
            line = stream.readline()
            need(line.endswith('\n') and len(line) == width + 1
                 and not set(line[:-1]) - set('01xz'), 'complete whole-pin row required')
        need(not stream.read(1), 'extra whole-pin rows after exact EOF')


def _qualification(reader, provenance, registry, binding, binding_ref):
    mode = provenance.get('qualification_mode')
    ids = registry['expected_case_ids']
    if mode == 'controlled_reference_source_qualification_not_ordinaryFullF':
        q = reader.doc(provenance['reference_source_qualification'], PINS['reference_source_qualification'])
        need(q.get('format') == 'chip-source-mapped-whole-case-evidence-portfolio-v1'
             and q.get('F') is None and q.get('P') is None
             and q.get('source_defined_match_cases') == 183 and q.get('case_count') == 183
             and q.get('same_model_binding') == binding_ref
             and q.get('manager_cleanup', {}).get('supervisors_remaining') == [],
             'exact controlled source qualification required; it is not ordinary F1')
        role = 'controlled_reference_baseline'
    elif mode == 'ordinary_complete_full_F':
        q = reader.doc(provenance['full_functional'])
        need(q.get('format') == 'chip-direct-netlist-full-functional-v1'
             and q.get('status') == 'graded' and q.get('total') == q.get('passed') == 183
             and type(q.get('score')) in (int, float) and q['score'] == 1
             and q.get('binding_sha256') == binding_ref['sha256']
             and q.get('current_gold_origin') == 'verified_oracle_netlist'
             and q.get('current_gold_guard_sha256') == provenance['current_gold_guard']['sha256'],
             'actual complete ordinary F1 on current netlist gold required')
        role = 'fresh_submitted_candidate'
    else:
        raise ValueError('explicit controlled-reference or ordinary-full-F role required')
    rows = q.get('cases')
    need(type(rows) is list and [r.get('name') for r in rows] == ids
         and all(r.get('passed') is True and r.get('evaluated') is True for r in rows),
         'complete independent183 case order and Boolean verdicts required')
    facts = {r['functional_case_id']: r for r in registry['cases']}
    for row in rows:
        fact = facts[row['name']]
        need(row.get('samples') == fact['samples']
             and row.get('canonical_stimulus_sha256') == fact['canonical_stimulus_sha256']
             and row['stimulus']['sha256'] == fact['raw_stimulus_sha256']
             and row.get('setup') == fact.get('setup')
             and row.get('setup_rows') == fact.get('setup_rows')
             and row.get('driven_rows') == fact.get('driven_rows')
             and row['compiled_model']['sha256'] == binding['compiled_model']['sha256']
             and row['compile_receipt']['sha256'] == binding['compiler_receipt']['sha256'],
             'whole F portfolio changed input, sampling or actual compiled model')
    return role


def _power_model(r, provenance, b):
    pm=provenance.get('power_model');need(type(pm) is dict,'official P model provenance required')
    spec=importlib.util.spec_from_file_location('_whole_pin_official_P_rule',r.path(pm['rule_module'],PINS['power_init']))
    rule=importlib.util.module_from_spec(spec);spec.loader.exec_module(rule)
    need(r.path(pm['official_helper'],PINS['official_helper'])==Path(rule._official.__file__).resolve(),
         'official P helper import detached from exact source')
    need(r.path(pm['private_catalog'],PINS['private_catalog'])==Path(rule.__file__).with_name('private-catalog.json').resolve(),
         'official P catalog detached from exact source')
    view_bytes,clone_bytes,expected=rule.derive(r.path(b['functional_simulation']),
        r.path(provenance['fixed_cells'],PINS['fixed_cells']),fill='0')
    view,clones,state=r.path(pm['power_view']),r.path(pm['power_cells']),r.doc(pm['power_initial_state'])
    rule.verify(r.path(b['functional_simulation']),r.path(provenance['fixed_cells']),view,clones,
        r.path(pm['power_initial_state']),fill='0')
    need(view.read_bytes()==view_bytes and clones.read_bytes()==clone_bytes and state==expected
         and expected['rule']==rule.RULE and expected['fill']=='0' and expected['scoring_rule_view'] is True
         and expected['functional_view_sha256']==b['functional_simulation']['sha256']
         and expected['power_view_sha256']==pm['power_view']['sha256']
         and expected['power_cells_sha256']==pm['power_cells']['sha256']
         and expected['official_model_sha256']==PINS['fixed_cells']
         and expected['private_catalog_sha256']==PINS['private_catalog']
         and expected['helper_sha256']==PINS['official_helper']
         and expected['determinized_via_INIT_Q']==0 and expected['notifier_assignments']==0
         and expected['udp_initial_values']==expected['determinized_state_instances']
         and expected['external_storage_determinized_bits']==0,
         'official P source or UDP initial estimate differs from independently regenerated rule')
    summary={k:expected[k] for k in ['format','rule','functional_view_sha256','power_view_sha256',
        'official_model_sha256','power_cells_sha256','private_catalog_sha256','helper_sha256',
        'determinized_state_instances','udp_initial_values','determinized_via_INIT_Q',
        'notifier_assignments','external_storage_determinized_bits','functional_profile']}
    reused=pm.get('reused_functional_compilation');need(type(reused) is bool and reused is False,
         'P reuse must match an actual no-op estimate')
    summary['reused_functional_compilation']=reused
    fcomp=r.doc(provenance['compile_receipt']);fprofile=r.doc(provenance['profile'])
    profile_path=r.path(fprofile['functional_profile'],PINS['functional_profile']);profile=r.doc(fprofile['functional_profile'])
    need(profile.get('format')=='standard-cell-functional-profile-v1'
         and profile['model_sha256']==PINS['fixed_cells'] and profile['defines']==['TETRAMAX']
         and profile['undefined_macros']==['NTC','RECREM'] and profile['specify_enabled'] is False
         and profile['sdf_annotation'] is False and profile['icarus_flags']==['-g2012','-gno-specify','-DTETRAMAX'],
         'actual original official functional profile required')
    need(fcomp['argv']==['/opt/ppa-cad/bin/iverilog','-B','/opt/ppa-cad/lib/ivl',
         *profile['icarus_flags'],'-s','pin_replay','-o',fcomp['model']['argv_path'],
         *[x['argv_path'] for x in fcomp['inputs']]],'F compiler options/source order differ from fixed profile')
    if reused:
        need(view_bytes==r.path(b['functional_simulation']).read_bytes() and clone_bytes==b''
             and pm['compile_receipt']==provenance['compile_receipt']
             and pm['compiled_model']==provenance['compiled_model'] and pm['profile']==provenance['profile'],
             'no-op P must reuse exact F compilation')
        return r.path(pm['compiled_model']),pm['compile_receipt'],summary
    compile_ref=pm['compile_receipt'];compilation=r.doc(compile_ref);pp=r.doc(pm['profile']);model=r.path(pm['compiled_model'])
    need(compilation.get('format')=='chip-direct-netlist-power-compile-v1'
         and compilation.get('inputs_unchanged') is True and r.path(compilation['model'])==model
         and compilation['power_initial_state']==pm['power_initial_state']
         and compilation['power_cells']==pm['power_cells']
         and compilation['functional_model']==provenance['compiled_model']
         and compilation['functional_compile_receipt']==provenance['compile_receipt'],
         'actual independent P compilation and separate F identity required')
    need(pp.get('format')=='chip-whole-pin-icarus-model-profile-v1'
         and pp['compiler_receipt']==compile_ref and r.path(pp['model'])==model
         and pp['driver']['sha256'] != PINS['driver'] and pp['interface']['sha256']==PINS['interface']
         and pp['fixed_cell_model']['sha256']==PINS['fixed_cells']
         and r.path(pp['functional_profile'],PINS['functional_profile'])==profile_path
         and pp['actual_native_compilation'] is True and pp['actual_compiler_uid']==1002
         and pp['initial_input_value']=='0' and pp['initial_settle_ns']==1 and pp['row_step_ns']==25
         and pp['sample']=='after_each_row_step'
         and pp['physical_state_initialization']=='power_only_official_udp_initial_state_estimate_0'
         and pp['power_initial_state_rule']==rule.RULE and pp['power_initial_state']==pm['power_initial_state']
         and pp['power_view']==pm['power_view'] and pp['power_cells']==pm['power_cells']
         and r.path(pp['functional_view'])==r.path(b['functional_simulation'])
         and pp['functional_compiled_model']==provenance['compiled_model']
         and pp['functional_compile_receipt']==provenance['compile_receipt'],
         'actual P-only official UDP profile/source linkage differs')
    # Independently reconstruct the P-only driver; F source/argv remain original.
    pprofile = pp
    startup_spec = importlib.util.spec_from_file_location('_independent_P_startup',
        r.path(pprofile['startup_transform'], PINS['startup_transform']))
    startup = importlib.util.module_from_spec(startup_spec); startup_spec.loader.exec_module(startup)
    startup_proof = startup.verify(r.path(provenance['driver'], PINS['driver']),
        r.path(provenance['interface'], PINS['interface']),
        r.path(pprofile['startup_policy'], PINS['startup_policy']),
        r.path(pprofile['driver']), r.path(pprofile['power_startup']))
    need(compilation['power_startup'] == pprofile['power_startup']
         and compilation['startup_policy'] == pprofile['startup_policy']
         and compilation['startup_transform'] == pprofile['startup_transform'],
         'actual P compilation detached from independently verified startup')
    summary['external_driver_startup'] = startup_proof
    inputs=compilation['inputs'];need(type(inputs) is list and len(inputs)==4
         and [x['sha256_before'] for x in inputs]==[pm['power_view']['sha256'],PINS['fixed_cells'],pp['driver']['sha256'],pm['power_cells']['sha256']]
         and all(x['sha256_before']==x['sha256_after'] for x in inputs),
         'P must replace exactly F view and add one exact clone source')
    for x in inputs:
        actual=r.path({'path':x['path'],'sha256':x['sha256_before']})
        need(x['argv_path'] in compilation['argv'] and Path(x['argv_path']).resolve()==actual,
             'actual P compiler input detached from source')
    expected_argv=list(fcomp['argv']);expected_argv[expected_argv.index('-o')+1]=compilation['model']['argv_path']
    expected_argv[expected_argv.index(fcomp['inputs'][0]['argv_path'])]=inputs[0]['argv_path']
    expected_argv.append(inputs[3]['argv_path'])
    expected_argv[expected_argv.index(fcomp['inputs'][2]['argv_path'])] = inputs[2]['argv_path']
    need(compilation['argv']==expected_argv,'P compiler argv contains an unauthorized source/flag/root change')
    for x in compilation['tools']+compilation['runtime_dependencies']:r.path(x,tool_alias=True)
    need(compilation.get('compiler_uid')==1002 and type(compilation['exit_code']) is int
         and compilation['exit_code']==0 and compilation['timed_out'] is False
         and compilation['cleanup_errors']==[] and compilation['owned_process_tree_reaped'] is True,
         'actual successful owned P compiler execution required')
    supervisor_ref=compilation['runtime_receipt'];log=Path(r.doc(supervisor_ref)['log'])
    def actual_ref(path):return {'path':str(path),'sha256':sha(path)}
    _runtime(r,compilation,supervisor_ref,actual_ref(Path(str(log)+'.runtime-request.json')),
        actual_ref(Path(str(log)+'.child-limits.json')),actual_ref(log),
        actual_ref(Path(str(log).removesuffix('.stdout')+'.stderr')))
    return model,compile_ref,summary


def _power_stimulus(r, provenance):
    """Power capture only (clx-tpl2-B-v1): the public storage-response x->0 view of the fixed case stimulus."""
    ps = provenance.get('power_stimulus')
    need(type(ps) is dict, 'power-only stimulus provenance required')
    spec = importlib.util.spec_from_file_location('_whole_pin_power_stimulus_rule',
                                                  r.path(ps['rule_module'], PINS['power_init']))
    rule = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rule)
    data, expected = rule.determinize_stimulus(r.path(provenance['original_stimulus']),
        r.path(provenance['interface'], PINS['interface']),
        r.path(ps['storage_responses'], PINS['storage_responses']), fill='0')
    stimulus = r.path(ps['stimulus'])
    need(stimulus.read_bytes() == data and r.doc(ps['receipt']) == expected
         and expected['rule'] == rule.STIMULUS_RULE and expected['scoring_rule_view'] is True
         and expected['fill'] == '0'
         and expected['source_stimulus_sha256'] == provenance['original_stimulus']['sha256']
         and expected['power_stimulus_sha256'] == ps['stimulus']['sha256'],
         'power stimulus is not the public storage-response x->0 view of the fixed case')
    summary = {k: expected[k] for k in ('format', 'rule', 'source_stimulus_sha256', 'power_stimulus_sha256',
               'storage_response_inputs', 'storage_response_bits_per_row', 'rows', 'determinized_bits',
               'determinized_rows', 'storage_z_bits_kept', 'other_input_x_or_z_bits_kept')}
    summary['external_storage_model'] = ('replayed_boundary_responses_x_to_0_in_power_stimulus'
                                         if expected['storage_response_inputs'] else
                                         'none_in_simulation_boundary_replayed_responses')
    return stimulus, summary


def verify_native_case(execution_ref, provenance):
    """Read one complete actual same-model own-wave case; run no HDL/STA."""
    r = Reader()
    need(provenance.get('format') == 'chip-native-full-pin-delay25-source-provenance-v1',
         'independent delay25 family provenance required')
    for key in ('driver', 'interface', 'original_comparer', 'fixed_cells', 'functional_registry'):
        r.path(provenance[key], PINS[key])
    registry = r.doc(provenance['functional_registry'])
    ids = registry['expected_case_ids']
    need(registry.get('oracle_origin') == 'verified_oracle_netlist'
         and len(ids) == len(set(ids)) == registry.get('case_count') == 183
         and [x['functional_case_id'] for x in registry['cases']] == ids,
         'exact current183 verified-oracle-netlist denominator required')
    plan = r.doc(provenance['fixed_plan'], PINS['fixed_plan'])
    case_id = provenance.get('selected_case_id')
    planned_ids = plan.get('expected_case_ids')
    # clx-tpl2-B-v1: the case and its window come from the pinned fixed source plan (one record per window)
    need(plan.get('format') == 'chip-ppa-power-plan-v1' and type(planned_ids) is list and planned_ids
         and len(planned_ids) == len(set(planned_ids))
         and [c.get('id') for c in plan.get('cases', [])] == planned_ids and case_id in planned_ids,
         'independent fixed complete compute plan required')
    fact = next(x for x in registry['cases'] if x['functional_case_id'] == case_id)
    planned = next(c for c in plan['cases'] if c.get('id') == case_id)
    window = planned['window']
    need(type(window.get('start_tick')) is int and type(window.get('end_tick')) is int
         and window['start_tick'] % 1000000 == 0 and window['end_tick'] % 1000000 == 0,
         'integer-nanosecond fixed window required')
    window_ns = (window['start_tick'] // 1000000, window['end_tick'] // 1000000)
    need(planned.get('id') == planned.get('functional_case_id') == case_id
         and planned.get('stimulus_sha256') == fact['raw_stimulus_sha256']
         and planned.get('oracle_gold_sha256') == fact['oracle_gold_sha256']
         and 0 < window_ns[0] < window_ns[1]
         and Decimal(str(window['time_unit_s'])) == Decimal('1e-15'),
         'source fixed window/input/current gold differs')
    for key, expected in [('original_stimulus', fact['raw_stimulus_sha256']),
                          ('current_stimulus', fact['raw_stimulus_sha256']),
                          ('current_gold', fact['oracle_gold_sha256'])]:
        r.path(provenance[key], expected)
    schema = r.doc(provenance['interface'])
    ports = schema['ports']
    need(len(ports) == 137 and all(type(p['width']) is int and p['width'] > 0 for p in ports)
         and sum(p['width'] for p in ports if p['direction'] == 'input') == 2035
         and sum(p['width'] for p in ports if p['direction'] == 'output') == 1914,
         'complete original whole-pin interface required')
    b = r.doc(provenance['functional_binding'])
    profile = r.doc(provenance['profile'])
    compile_ref = provenance['compile_receipt']
    compilation = r.doc(compile_ref)
    model = r.path(provenance['compiled_model'])
    need(b.get('format') == 'chip-submitted-netlist-functional-binding-v1'
         and b.get('mapping_executed') is False
         and b.get('compiler_receipt') == compile_ref
         and r.path(b['compiled_model']) == model
         and b.get('fixed_cell_model_sha256') == PINS['fixed_cells']
         and b.get('library_sha256') == PINS['library']
         and r.path(compilation['model']) == model
         and compilation.get('format') == 'chip-direct-netlist-functional-compile-v1'
         and compilation.get('inputs_unchanged') is True,
         'same actual no-remap F/P compilation binding required')
    accepted = r.doc(b['intake_receipt'])
    need(accepted.get('status') == 'accepted' and accepted.get('mapping_executed') is False
         and accepted.get('library_sha256') == PINS['library']
         and accepted.get('fixed_cell_model_sha256') == PINS['fixed_cells'],
         'actual accepted original fixed-library graph required')
    for name, field in [('hardware.json', 'hardware_graph'), ('physical.v', 'physical_netlist'),
                        ('functional.v', 'functional_simulation'), ('initial-state.json', 'initial_state')]:
        need(r.path(b[field]) == r.path(accepted['artifacts'][name]),
             'compiled source differs from its accepted graph/physical/INIT identity')
    need(profile.get('format') == 'chip-whole-pin-icarus-model-profile-v1'
         and profile.get('compiler_receipt') == compile_ref
         and r.path(profile['model']) == model
         and profile['driver']['sha256'] == PINS['driver']
         and profile['interface']['sha256'] == PINS['interface']
         and profile['fixed_cell_model']['sha256'] == PINS['fixed_cells']
         and profile.get('actual_native_compilation') is True
         and type(profile.get('actual_compiler_uid')) is int and profile['actual_compiler_uid'] == 1002
         and profile.get('initial_input_value') == '0' and profile.get('initial_settle_ns') == 1
         and profile.get('row_step_ns') == 25 and profile.get('sample') == 'after_each_row_step'
         and profile.get('physical_state_initialization') == 'official_unknown_until_real_pin_transactions',
         'qualified original #1/#25 timing/INIT profile required')
    inputs = compilation.get('inputs')
    need(type(inputs) is list and len(inputs) == 3, 'exact functional/model/original-TB compiler inputs required')
    expected_inputs = {b['functional_simulation']['sha256'], PINS['fixed_cells'], PINS['driver']}
    need({x['sha256_before'] for x in inputs} == expected_inputs
         and all(x['sha256_before'] == x['sha256_after'] for x in inputs),
         'original compilation source projection changed')
    for x in inputs:
        actual = r.path({'path': x['path'], 'sha256': x['sha256_before']})
        need(x['argv_path'] in compilation['argv'] and Path(x['argv_path']).resolve() == actual,
             'actual compiler argument detached from source')
    for x in compilation['tools'] + compilation['runtime_dependencies']:
        r.path(x, tool_alias=True)
    simulator = r.path(profile['simulator'], tool_alias=True)
    need(simulator == Path('/opt/ppa-cad/bin/vvp').resolve(strict=True)
         and any(r.path(x, tool_alias=True) == simulator
                 and x['sha256'] == profile['simulator']['sha256'] for x in compilation['tools'])
         and any(r.path(x, tool_alias=True) == Path(compilation['argv'][0]).resolve(strict=True)
                 for x in compilation['tools']), 'actual compiler and replay tool identities differ')
    need(compilation['argv'][:1] == ['/opt/ppa-cad/bin/iverilog']
         and compilation['argv'][compilation['argv'].index('-o') + 1] == compilation['model']['argv_path']
         and compilation['argv'][compilation['argv'].index('-s') + 1] == 'pin_replay'
         and compilation.get('compiler_uid') == 1002 and type(compilation.get('compiler_uid')) is int
         and type(compilation.get('exit_code')) is int and compilation['exit_code'] == 0
         and compilation.get('timed_out') is False and compilation.get('cleanup_errors') == []
         and compilation.get('owned_process_tree_reaped') is True,
         'actual successful original compiler invocation required')
    compile_supervisor_ref = compilation['runtime_receipt']
    compile_supervisor = r.doc(compile_supervisor_ref)
    compile_log = Path(compile_supervisor['log'])
    def actual_ref(path):
        return {'path': str(path), 'sha256': sha(path)}
    _runtime(r, compilation, compile_supervisor_ref,
             actual_ref(Path(str(compile_log) + '.runtime-request.json')),
             actual_ref(Path(str(compile_log) + '.child-limits.json')),
             actual_ref(compile_log), actual_ref(Path(str(compile_log).removesuffix('.stdout') + '.stderr')))
    role = _qualification(r, provenance, registry, b, provenance['functional_binding'])
    guard = r.doc(provenance['current_gold_guard'])
    need(guard.get('passed') is True and guard.get('case_ids') == ids
         and guard.get('all_complete_gate_payloads_checked') is True,
         'guarded current oracle gold required')
    selected = next(x for x in guard['cases'] if x['case_id'] == case_id)
    need(selected['gold']['sha256'] == fact['oracle_gold_sha256']
         and selected['samples'] == fact['samples']
         and selected['defined_bits'] == fact['oracle_defined_bits'],
         'current complete target knownness differs')
    power_model, power_compile_ref, power_state = _power_model(r, provenance, b)
    power_input, stimulus_state = _power_stimulus(r, provenance)
    power_state = dict(power_state, external_storage_model=stimulus_state['external_storage_model'],
                       external_storage_determinized_bits=stimulus_state['determinized_bits'],
                       power_stimulus=stimulus_state)
    execution = r.doc(execution_ref)
    need(r.path(execution['runtime_receipt']) == r.path(provenance['runtime_receipt']),
         'actual native runtime ref differs')
    runtime = _runtime(r, execution, provenance['runtime_receipt'], provenance['runtime_request'],
                       provenance['child_limits'], provenance['runtime_stdout'], provenance['runtime_stderr'])
    observed, wave = r.path(provenance['actual_observed']), r.path(provenance['waveform'])
    setup = r.path(provenance['setup'])
    setup_rows = _int(fact['setup_rows'], 'explicit setup rows', positive=True)
    count = _int(fact['samples'], 'complete body rows', positive=True)
    driven_rows = _int(fact['driven_rows'], 'complete driven rows', positive=True)
    need(provenance['setup'] == fact['setup'] and provenance['setup_rows'] == setup_rows
         and provenance['driven_rows'] == driven_rows and driven_rows == count + setup_rows
         and provenance['complete_driven_input_sha256'] == fact['canonical_stimulus_sha256']
         == fact['complete_driven_input_sha256'], 'explicit setup/input phase binding differs')
    _rows(setup, 2035, setup_rows)
    digest = hashlib.sha256()
    for source in (setup, r.path(provenance['original_stimulus'])):
        with source.open('rb') as stream:
            for block in iter(lambda: stream.read(1048576), b''):
                digest.update(block)
    need(digest.hexdigest() == fact['complete_driven_input_sha256'],
         'complete original setup/body driven stream differs')
    warmup = provenance['power_warmup']
    warmup_module = r.module(warmup['rule_module'], PINS['power_warmup'])
    actual_setup, actual_setup_rows, actual_driven_rows = warmup_module.verify(
        r, warmup, case_id, provenance['setup'], setup_rows, driven_rows, window,
        policy_sha=PINS['power_warmup_policy'])
    argv = execution['argv']
    need(argv == ['/opt/ppa-cad/bin/vvp', str(power_model),
                  '+INPUT=' + str(power_input),
                  '+OUTPUT=' + str(observed), '+SETUP=' + str(actual_setup), '+WAVE=' + str(wave),
                  '+CAPTURE_START=' + str(window_ns[0]), '+CAPTURE_END=' + str(window_ns[1])]
         and tuple(provenance.get(k) for k in ('capture_start_ns', 'capture_end_ns')) == window_ns
         and provenance.get('scope') == 'pin_replay/model',
         'actual complete own-wave argv/window/scope differs')
    need(not observed.samefile(r.path(provenance['current_gold'])), 'actual output aliases its gold')
    _rows(r.path(provenance['original_stimulus']), 2035, count)
    _rows(power_input, 2035, count)
    _rows(observed, 1914, count)
    _rows(r.path(provenance['current_gold']), 1914, count)
    comparer = r.module(provenance['original_comparer'], PINS['original_comparer'])
    verdict = comparer.compare_files(r.path(provenance['current_gold']), observed, count, ports)
    need(verdict['passed'] is True and verdict['samples'] == count
         and verdict['defined_bits'] == fact['oracle_defined_bits'],
         'complete native output differs from current oracle-defined bits')
    old_verdict = r.doc(provenance['original_complete_case_verdict'])
    need(all(old_verdict.get(k) == v for k, v in verdict.items())
         and old_verdict['actual_execution'] == execution
         and r.path(old_verdict['compiled_model']) == power_model
         and old_verdict['compile_receipt'] == power_compile_ref,
         'retained raw complete comparison differs')
    finish = re.findall(r'\$finish called at (\d+) \(1ps\)', r.path(provenance['runtime_stdout']).read_text())
    need(finish == [str((1 + 25 * actual_driven_rows) * 1000)], 'actual prefixed full EOF/finish time differs')
    scopes, found, timescale, scales_seen = [], False, [], 0
    with wave.open('rt', encoding='ascii') as stream:
        for line in stream:
            fields = line.split()
            if fields[:1] == ['$scope']:
                scopes.append(fields[2]); found |= '/'.join(scopes) == 'pin_replay/model'
            elif fields[:1] == ['$upscope']:
                scopes.pop()
            elif fields[:1] == ['$timescale'] or timescale:
                timescale += fields
                if '$end' in fields and timescale[0] == '$timescale':
                    need(''.join(timescale[1:-1]) == '1ps', 'actual VCD timebase differs')
                    scales_seen += 1
                    timescale = []
            if '$enddefinitions' in line:
                break
    need(found and scales_seen == 1 and wave.stat().st_size > 0,
         'one actual own-wave timebase and DUT scope required')
    r.finish()
    return {'format': 'chip-whole-pin-delay25-native-case-proof-v1', 'qualified': True,
            'functional_case_id': case_id, 'configuration_id': 'default', 'compilation_role': role,
            'original_complete_input_rows': driven_rows, 'original_complete_sample_count': count,
            'setup': provenance['setup'], 'setup_rows': setup_rows,
            'complete_driven_input_sha256': fact['complete_driven_input_sha256'],
            'full_case_completed': True, 'cycle_exact': True, 'case_result': verdict,
            'actual_netlist_gold_comparison': True, 'original_comparer_executed_unmodified': True,
            'oracle_defined_bits': verdict['defined_bits'], 'defined_bits_compared': verdict['defined_bits'],
            'reference_gold': provenance['current_gold'], 'original_stimulus': provenance['original_stimulus'],
            'observed': provenance['actual_observed'], 'execution': execution_ref,
            'compiled_model': provenance['power_model']['compiled_model'],
            'functional_compiled_model': provenance['compiled_model'], 'functional_binding': provenance['functional_binding'],
            'actual_runtime': runtime, 'bounded_runtime_sha256': PINS['runtime'],
            'actual_end_time_fs': (1 + 25 * actual_driven_rows) * 1000000,
            'actual_complete_input_rows': actual_driven_rows,
            'actual_setup_rows': actual_setup_rows, 'power_warmup': warmup,
            'window_exact': {'time_unit_s': '0.000000000000001',
                             'start_tick': window_ns[0] * 1000000, 'end_tick': window_ns[1] * 1000000},
            'scope': 'pin_replay/model', 'vcd': provenance['waveform'],
            'power_model': provenance['power_model'], 'power_initial_state': power_state,
            'power_stimulus': provenance['power_stimulus'],
            'comparator': provenance['original_comparer'], 'interface': provenance['interface'],
            'functional_registry': provenance['functional_registry'],
            'physical_pin_knownness_qualified': False, 'native_activity_consumption_qualified': False,
            'numeric_power_executed': False, 'scope_of_proof': 'Complete actual #1/#25 source-specific case and model/R7/current-gold binding only; original physical pin inventory, continuous knownness and consumed native power remain mandatory.'}
