"""Source-specific complete #1/#25 whole-pin receipt reader; no P algorithm.

The original driver, comparer, native model and actual R7 receipts are read.
Reference source qualification remains distinct from ordinary complete F.
Physical-pin knownness and consumed native power require the shared core.
The power waveform comes from a separate compilation of the public power-only
INIT x->0 view of the same accepted netlist; F keeps the submitted INIT_Q.
"""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import re
from decimal import Decimal

PINS = {
    'startup_policy': '828b0e5d695c7fc39d9bb408be97f5a1c3bfcd021d1300f3e571e2a7c28f77da',
    'startup_transform': '30c230bae42a4887f2dfce79291ed08779301f918c3a2b297302f11b7ff27a04',
    'driver': '38c638db1bb4ace0b6cfb2b168658cfa7b36f54f3201ac07dd96f086ded373f0',
    'interface': '3aaf2857b3b2cc509ded36ee82f915fdcdb5a4961489697e9b8f5f6368a908d7',
    'original_comparer': '1e63b70d2d507015a33d018aa536b27b140732767797229f4456793b294678c7',
    'fixed_cells': '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363',
    'functional_registry': 'db1c25b9d7310ff78b81dd957933713873df9cd34b45db43d07148f26b94fc2c',
    'runtime': 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd',
    'library': '8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1',
    'reference_source_qualification': '33321469c21c274f8c8660263d02dd6dd8149c62cd24d9eaaa5ae88cc5bb2fc4',
    'power_init': '0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8',
}
PLAN_WINDOWS = {'return_stack_overflow': (7601, 17876), 'midrun_reset_iccm_persist': (10101, 30101), 'pic_eight_sources_priority': (15101, 35101), 'icache_way_eviction': (5101, 25101), 'iccm_exec_branch_mix': (10101, 30101)}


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
    with path.open('rt', encoding='ascii', newline='') as stream:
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
             and q.get('source_defined_match_cases') == 142 and q.get('case_count') == 142
             and q.get('same_model_binding') == binding_ref
             and q.get('manager_cleanup', {}).get('supervisors_remaining') == [],
             'exact controlled source qualification required; it is not ordinary F1')
        role = 'controlled_reference_baseline'
    elif mode == 'ordinary_complete_full_F':
        q = reader.doc(provenance['full_functional'])
        need(q.get('format') == 'chip-direct-netlist-full-functional-v1'
             and q.get('status') == 'graded' and q.get('total') == q.get('passed') == 142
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
         'complete independent248 case order and Boolean verdicts required')
    facts = {r['functional_case_id']: r for r in registry['cases']}
    for row in rows:
        fact = facts[row['name']]
        need(row.get('samples') == fact['samples']
             and row.get('canonical_stimulus_sha256') == fact['canonical_stimulus_sha256']
             and row['stimulus']['sha256'] == fact['raw_stimulus_sha256']
             and row['compiled_model']['sha256'] == binding['compiled_model']['sha256']
             and row['compile_receipt']['sha256'] == binding['compiler_receipt']['sha256'],
             'whole F portfolio changed input, sampling or actual compiled model')
    return role


def _power_model(r, provenance, b):
    """Independently derive official UDP clones and bind their distinct actual P compile."""
    pm = provenance.get('power_model')
    need(type(pm) is dict and pm.get('reused_functional_compilation') is False,
         'explicit separate official P compilation required')
    spec = importlib.util.spec_from_file_location('_official_power_initial_rule',
             r.path(pm['rule_module'], PINS['power_init']))
    rule = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rule)
    catalog = r.path(pm['private_catalog'], '280397568aff554bda74050d920d7621347bfb5b5b3056d0910d67bce00cfdfe')
    view, cells, state_path = r.path(pm['power_view']), r.path(pm['power_cells']), r.path(pm['power_initial_state'])
    expected = rule.verify(r.path(b['functional_simulation']),
        r.path(provenance['fixed_cells'], PINS['fixed_cells']), view, cells, state_path,
        fill='0', seed=20261107, catalog_path=catalog)
    need(expected['rule'] == rule.RULE and expected['fill'] == '0'
         and expected['functional_view_sha256'] == b['functional_simulation']['sha256']
         and expected['power_view_sha256'] == pm['power_view']['sha256']
         and expected['power_cells_sha256'] == pm['power_cells']['sha256']
         and expected['determinized_via_INIT_Q'] == 0
         and expected['notifier_assignments'] == 0
         and expected['external_storage_determinized_bits'] == 0,
         'P view/clones/state differ from frozen official rule')
    summary = {k:expected[k] for k in ('format','rule','fill','functional_view_sha256',
        'power_view_sha256','power_cells_sha256','official_model_sha256','private_catalog_sha256',
        'determinized_state_instances','determinized_via_INIT_Q','udp_initial_values',
        'external_storage_determinized_bits','notifier_assignments')}
    summary['reused_functional_compilation'] = False
    compile_ref=pm['compile_receipt'];compilation=r.doc(compile_ref);profile=r.doc(pm['profile'])
    model=r.path(pm['compiled_model']);fcurrent=r.doc(provenance['compile_receipt']);fprofile=r.doc(provenance['profile'])
    parent_ref=compilation['functional_compile_receipt'];fcompile=r.doc(parent_ref)
    need(profile.get('functional_compile_receipt')==parent_ref
         and r.path(compilation['functional_model'])==r.path(profile['functional_model']),
         'P compilation lost its actual original F parent')
    # P compilation consumes the accepted F source, never the F executable. A
    # retained P capture can be reused only with byte-identical F inputs and
    # normalized ordered argv, while its original parent receipt/model stay intact.
    def source_projection(c):
        a=list(c['argv'])
        for x in c['inputs']:
            need(x['sha256_before']==x['sha256_after'], 'parent F input changed')
            r.path({'path':x['path'],'sha256':x['sha256_before']})
            a[a.index(x['argv_path'])]='@INPUT:'+x['sha256_before']
        a[a.index('-o')+1]='@OUTPUT'
        return a
    need(source_projection(fcompile)==source_projection(fcurrent)
         and fcompile['format']=='chip-direct-netlist-functional-compile-v1'
         and fcompile.get('exit_code')==0 and fcompile.get('timed_out') is False
         and fcompile.get('cleanup_errors')==[] and fcompile.get('owned_process_tree_reaped') is True
         and b['functional_simulation']['sha256'] in {x['sha256_before'] for x in fcompile['inputs']}
         and r.path(fcompile['model'])==r.path(compilation['functional_model']),
         'retained P parent F differs from the current accepted F source/compile semantics')
    need(compilation.get('format')=='chip-direct-netlist-power-compile-v1'
         and compilation.get('inputs_unchanged') is True and r.path(compilation['model'])==model
         and compilation.get('power_initial_state')==pm['power_initial_state']
         and compilation.get('power_cells')==pm['power_cells']
         and not model.samefile(r.path(b['compiled_model'])),
         'P compiler output or actual F lineage differs')
    need(profile.get('format')=='chip-whole-pin-icarus-model-profile-v1'
         and profile.get('compiler_receipt')==compile_ref and r.path(profile['model'])==model
         and profile['driver']['sha256'] != PINS['driver']
         and profile['interface']['sha256']==PINS['interface']
         and profile['fixed_cell_model']['sha256']==PINS['fixed_cells']
         and profile.get('actual_native_compilation') is True
         and type(profile.get('actual_compiler_uid')) is int and profile['actual_compiler_uid']==1002
         and profile.get('initial_input_value')=='0' and profile.get('initial_settle_ns')==1
         and profile.get('row_step_ns')==25 and profile.get('sample')=='after_each_row_step'
         and profile.get('physical_state_initialization')=='power_only_official_udp_initial_estimate'
         and profile.get('power_initial_state_rule')==rule.RULE
         and profile.get('power_initial_state')==pm['power_initial_state']
         and profile.get('power_view')==pm['power_view'] and profile.get('power_cells')==pm['power_cells']
         and sha(r.path(profile['functional_view']))==b['functional_simulation']['sha256']
         and profile['target_profile']==fprofile['target_profile']==compilation['target_profile']==fcompile['target_profile']==fcurrent['target_profile'],
         'actual #1/#25 official P profile differs')
    r.path(profile['functional_profile'],'e92debf6b756b21e14f93445a86672124202349f2a377538982abd10ae656b15')
    # Independently reconstruct the P-only driver; F source/argv remain original.
    pprofile = profile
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
    inputs=compilation['inputs'];expected_shas=[pm['power_view']['sha256'],PINS['fixed_cells'],pm['power_cells']['sha256'],profile['driver']['sha256']]
    need(type(inputs) is list and [x['sha256_before'] for x in inputs]==expected_shas
         and all(x['sha256_before']==x['sha256_after'] for x in inputs),
         'ordered actual P compiler sources differ')
    for x in inputs:
        actual=r.path({'path':x['path'],'sha256':x['sha256_before']})
        need(x['argv_path'] in compilation['argv'] and Path(x['argv_path']).resolve()==actual,
             'actual P compiler source argument detached')
    projected=list(fcompile['argv']);fi=next(x for x in fcompile['inputs'] if x['sha256_before']==b['functional_simulation']['sha256'])
    projected[projected.index(fi['argv_path'])]=inputs[0]['argv_path']
    projected[projected.index('-o')+1]=compilation['model']['argv_path']
    driver_arg=next(x['argv_path'] for x in fcompile['inputs'] if x['sha256_before']==PINS['driver'])
    projected.insert(projected.index(driver_arg),inputs[2]['argv_path'])
    projected[projected.index(driver_arg)] = inputs[3]['argv_path']
    need(projected==compilation['argv'] and all(x in compilation['argv'] for x in ('-g2012','-gno-specify','-DTETRAMAX')),
         'P argv differs beyond accepted view/output and one clone input')
    need(compilation.get('compiler_profile_dependencies')==fcompile.get('compiler_profile_dependencies'),
         'P target/runtime profile source differs')
    for x in compilation['tools']+compilation['runtime_dependencies']+compilation['compiler_profile_dependencies']:
        r.path(x,tool_alias=True)
    need(compilation['argv'][0]=='/opt/ppa-cad/bin/iverilog'
         and compilation.get('compiler_uid')==1002 and type(compilation.get('compiler_uid')) is int
         and compilation.get('exit_code')==0 and type(compilation.get('exit_code')) is int
         and compilation.get('timed_out') is False and compilation.get('cleanup_errors')==[]
         and compilation.get('owned_process_tree_reaped') is True,
         'actual successful separate P compiler invocation required')
    supervisor_ref=compilation['runtime_receipt'];log=Path(r.doc(supervisor_ref)['log'])
    def actual_ref(path):return {'path':str(path),'sha256':sha(path)}
    _runtime(r,compilation,supervisor_ref,actual_ref(Path(str(log)+'.runtime-request.json')),
        actual_ref(Path(str(log)+'.child-limits.json')),actual_ref(log),
        actual_ref(Path(str(log).removesuffix('.stdout')+'.stderr')))
    parent_supervisor=fcompile['runtime_receipt'];parent_log=Path(r.doc(parent_supervisor)['log'])
    _runtime(r,fcompile,parent_supervisor,actual_ref(Path(str(parent_log)+'.runtime-request.json')),
        actual_ref(Path(str(parent_log)+'.child-limits.json')),actual_ref(parent_log),
        actual_ref(Path(str(parent_log).removesuffix('.stdout')+'.stderr')))
    summary['actual_P_parent_F_compile_receipt'] = parent_ref
    summary['actual_P_parent_F_model'] = compilation['functional_model']
    summary['current_qualified_F_compile_receipt'] = provenance['compile_receipt']
    summary['F_source_and_ordered_compile_semantics_identical'] = True
    return model,compile_ref,summary


def verify_native_case(execution_ref, provenance):
    """Read one complete actual same-model own-wave case; run no HDL/STA."""
    case_id = provenance.get('selected_case_id')
    need(case_id in PLAN_WINDOWS, 'fixed multi-window case required')
    window_ns = PLAN_WINDOWS[case_id]
    r = Reader()
    need(provenance.get('format') == 'chip-tiny-native-full-pin-delay25-source-provenance-v1',
         'independent delay25 family provenance required')
    for key in ('driver', 'interface', 'original_comparer', 'fixed_cells', 'functional_registry'):
        r.path(provenance[key], PINS[key])
    registry = r.doc(provenance['functional_registry'])
    ids = registry['expected_case_ids']
    need(registry.get('oracle_origin') == 'verified_oracle_netlist'
         and len(ids) == len(set(ids)) == registry.get('case_count') == 142
         and [x['functional_case_id'] for x in registry['cases']] == ids,
         'exact current248 verified-oracle-netlist denominator required')
    fact = next(x for x in registry['cases'] if x['functional_case_id'] == case_id)
    need(provenance.get('selected_case_id') == case_id, 'fixed primary compute case required')
    plan = r.doc(provenance['fixed_plan'])
    need(plan.get('format') == 'chip-ppa-power-plan-v1'
         and plan.get('expected_case_ids') == list(PLAN_WINDOWS) and len(plan.get('cases', [])) == len(PLAN_WINDOWS),
         'independent fixed complete compute plan required')
    planned = next(c for c in plan['cases'] if c['id'] == case_id)
    window = planned['window']
    need(planned.get('id') == planned.get('functional_case_id') == case_id
         and planned.get('stimulus_sha256') == fact['raw_stimulus_sha256']
         and planned.get('oracle_gold_sha256') == fact['oracle_gold_sha256']
         and type(window.get('start_tick')) is int and type(window.get('end_tick')) is int
         and window['start_tick'] == window_ns[0] * 1000000
         and window['end_tick'] == window_ns[1] * 1000000
         and Decimal(str(window['time_unit_s'])) == Decimal('1e-15'),
         'source fixed window/input/current gold differs')
    for key, expected in [('original_stimulus', fact['raw_stimulus_sha256']),
                          ('current_stimulus', fact['raw_stimulus_sha256']),
                          ('current_gold', fact['oracle_gold_sha256'])]:
        r.path(provenance[key], expected)
    schema = r.doc(provenance['interface'])
    ports = schema['ports']
    need(len(ports) == 232 and all(type(p['width']) is int and p['width'] > 0 for p in ports)
         and sum(p['width'] for p in ports if p['direction'] == 'input') == 1683
         and sum(p['width'] for p in ports if p['direction'] == 'output') == 2182,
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
         and profile.get('physical_state_initialization') == 'unknown_until_real_pin_events',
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
    execution = r.doc(execution_ref)
    need(r.path(execution['runtime_receipt']) == r.path(provenance['runtime_receipt']),
         'actual native runtime ref differs')
    runtime = _runtime(r, execution, provenance['runtime_receipt'], provenance['runtime_request'],
                       provenance['child_limits'], provenance['runtime_stdout'], provenance['runtime_stderr'])
    observed, wave = r.path(provenance['actual_observed']), r.path(provenance['waveform'])
    argv = execution['argv']
    need(argv == ['/opt/ppa-cad/bin/vvp', str(power_model),
                  '+INPUT=' + str(r.path(provenance['original_stimulus'])),
                  '+OUTPUT=' + str(observed), '+WAVE=' + str(wave),
                  '+CAPTURE_START=' + str(window_ns[0]), '+CAPTURE_END=' + str(window_ns[1])]
         and tuple(provenance.get(k) for k in ('capture_start_ns', 'capture_end_ns')) == window_ns
         and provenance.get('scope') == 'pin_replay/model',
         'actual complete own-wave argv/window/scope differs')
    need(not observed.samefile(r.path(provenance['current_gold'])), 'actual output aliases its gold')
    count = _int(fact['samples'], 'complete input rows', positive=True)
    _rows(r.path(provenance['original_stimulus']), 1683, count)
    _rows(observed, 2182, count)
    _rows(r.path(provenance['current_gold']), 2182, count)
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
    need(finish == [str((1 + 25 * count) * 1000)], 'actual original full EOF/finish time differs')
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
            'original_complete_input_rows': count, 'original_complete_sample_count': count,
            'full_case_completed': True, 'cycle_exact': True, 'case_result': verdict,
            'actual_netlist_gold_comparison': True, 'original_comparer_executed_unmodified': True,
            'oracle_defined_bits': verdict['defined_bits'], 'defined_bits_compared': verdict['defined_bits'],
            'reference_gold': provenance['current_gold'], 'original_stimulus': provenance['original_stimulus'],
            'observed': provenance['actual_observed'], 'execution': execution_ref,
            'compiled_model': provenance['power_model']['compiled_model'],
            'functional_compiled_model': provenance['compiled_model'], 'functional_binding': provenance['functional_binding'],
            'actual_runtime': runtime, 'bounded_runtime_sha256': PINS['runtime'],
            'actual_end_time_fs': (1 + 25 * count) * 1000000,
            'window_exact': {'time_unit_s': '0.000000000000001',
                             'start_tick': window_ns[0] * 1000000, 'end_tick': window_ns[1] * 1000000},
            'scope': 'pin_replay/model', 'vcd': provenance['waveform'],
            'power_model': provenance['power_model'], 'power_initial_state': power_state,
            'comparator': provenance['original_comparer'], 'interface': provenance['interface'],
            'functional_registry': provenance['functional_registry'],
            'physical_pin_knownness_qualified': False, 'native_activity_consumption_qualified': False,
            'numeric_power_executed': False, 'scope_of_proof': 'Complete actual #1/#25 source-specific case and model/R7/current-gold binding only; original physical pin inventory, continuous knownness and consumed native power remain mandatory.'}
