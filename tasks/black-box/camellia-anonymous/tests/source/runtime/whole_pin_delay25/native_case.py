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
import tempfile

PINS = {
    'startup_transform': 'd26383d80539258268e80a6084d521a4e8d1b76603e76d10d3c46473ff33223d',
    'startup_inventory': 'e906428a749858a01d2a6ff0e6ba62f1e7eeceaca84af927fe525289ee82a328',
    'startup_policy': '50a7974ca40ffb6b909f1403da6a9b62828776dd3ab0e9761a91091ffe231bd8',
    'power_warmup': 'e21d0b2fe8e2d2517e6dc0fcfe989b655845e26a050786265f837699934b6d90',
    'power_warmup_policy': '894ed929029b5cd3b06d167b247471b3ca2f1ceb02650e93c1b1055bcad9bf8a',
    'driver': '6901425b3c2b202fac4c11d6dd02775d4ade380c4d3f4ecac3903ef7263ec37c',
    'interface': '24f2c2c390464e70edf80a219667f21de3dedd77796cc28f4818e5b86bb17ad8',
    'original_comparer': '1e63b70d2d507015a33d018aa536b27b140732767797229f4456793b294678c7',
    'fixed_cells': '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363',
    'functional_registry': '9ab9d25f45886c93be70566d288a314bd3588880d6b4de9cd019d73368b45c94',
    'runtime': 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd',
    'library': '8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1',
    'reference_source_qualification': '8b927bdbed23decf5ed7622d10f7fe9ce5ba32ae1fdf679d24c3dc0606ae2bc2',
    'official_helper': '0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8',
    'functional_profile': 'e92debf6b756b21e14f93445a86672124202349f2a377538982abd10ae656b15',
    'private_catalog': '280397568aff554bda74050d920d7621347bfb5b5b3056d0910d67bce00cfdfe',
    'fixed_plan': 'f2c6a05c5ceccb9466101461a0053f03219e18e519a1489d5d008ce0680419db',
    'storage_responses': '9e0ab67a519267d97699ffc8a4248457b189ccfb026a23c3c5faa6247fb02662',
    'power_init': '5fe12be2592f8cd10d908b5ba02c247b8f5128a3619de45af273b5edb1a16063',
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
             and q.get('source_defined_match_cases') == 125 and q.get('case_count') == 125
             and q.get('same_model_binding') == binding_ref
             and q.get('manager_cleanup', {}).get('supervisors_remaining') == [],
             'exact controlled source qualification required; it is not ordinary F1')
        role = 'controlled_reference_baseline'
    elif mode == 'ordinary_complete_full_F':
        q = reader.doc(provenance['full_functional'])
        need(q.get('format') == 'chip-direct-netlist-full-functional-v1'
             and q.get('status') == 'graded' and q.get('total') == q.get('passed') == 125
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
    startup_refs=pm.get('external_startup');need(type(startup_refs) is dict,'P external startup proof required')
    startup=r.module(startup_refs['transform'],PINS['startup_transform'])
    original_driver=r.path(provenance['driver'],PINS['driver'])
    need(r.path(startup_refs['source_driver'],PINS['driver'])==original_driver,
         'P startup source differs from original F driver')
    driver_bytes,startup_expected=startup.derive(original_driver,r.path(provenance['interface'],PINS['interface']),
        r.path(startup_refs['inventory'],PINS['startup_inventory']),r.path(startup_refs['policy'],PINS['startup_policy']))
    power_driver=r.path(startup_refs['driver'])
    need(power_driver.read_bytes()==driver_bytes and r.doc(startup_refs['receipt'])==startup_expected,
         'P driver is not the independently regenerated static external startup transform')
    summary['external_startup']=startup_expected
    reused=pm.get('reused_functional_compilation');need(reused is False,
         'P startup requires separate actual compilation even for stateless candidates')
    summary['reused_functional_compilation']=reused
    fcomp=r.doc(provenance['compile_receipt']);fprofile=r.doc(provenance['profile'])
    profile_path=r.path(fprofile['functional_profile'],PINS['functional_profile']);profile=r.doc(fprofile['functional_profile'])
    need(profile.get('format')=='standard-cell-functional-profile-v1'
         and profile['model_sha256']==PINS['fixed_cells'] and profile['defines']==['TETRAMAX']
         and profile['undefined_macros']==['NTC','RECREM'] and profile['specify_enabled'] is False
         and profile['sdf_annotation'] is False and profile['icarus_flags']==['-g2012','-gno-specify','-DTETRAMAX'],
         'actual original official functional profile required')
    need(fcomp['argv']==['/opt/ppa-cad/bin/iverilog','-B','/opt/ppa-cad/lib/ivl-functional',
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
         and compilation['external_startup']==startup_refs
         and compilation['functional_model']==provenance['compiled_model']
         and compilation['functional_compile_receipt']==provenance['compile_receipt'],
         'actual independent P compilation and separate F identity required')
    need(pp.get('format')=='chip-whole-pin-icarus-model-profile-v1'
         and pp['compiler_receipt']==compile_ref and r.path(pp['model'])==model
         and r.path(pp['driver'])==power_driver and pp['external_startup']==startup_refs
         and pp['interface']['sha256']==PINS['interface']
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
    inputs=compilation['inputs'];need(type(inputs) is list and len(inputs)==4
         and [x['sha256_before'] for x in inputs]==[pm['power_view']['sha256'],PINS['fixed_cells'],startup_refs['driver']['sha256'],pm['power_cells']['sha256']]
         and all(x['sha256_before']==x['sha256_after'] for x in inputs),
         'P must replace exactly F view and add one exact clone source')
    for x in inputs:
        actual=r.path({'path':x['path'],'sha256':x['sha256_before']})
        need(x['argv_path'] in compilation['argv'] and Path(x['argv_path']).resolve()==actual,
             'actual P compiler input detached from source')
    expected_argv=list(fcomp['argv']);expected_argv[expected_argv.index('-o')+1]=compilation['model']['argv_path']
    expected_argv[expected_argv.index(fcomp['inputs'][0]['argv_path'])]=inputs[0]['argv_path']
    expected_argv[expected_argv.index(fcomp['inputs'][2]['argv_path'])]=inputs[2]['argv_path']
    expected_argv.append(inputs[3]['argv_path'])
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
    need(provenance.get('format') == 'chip-tiny-native-full-pin-delay25-source-provenance-v1',
         'independent delay25 family provenance required')
    for key in ('driver', 'interface', 'original_comparer', 'fixed_cells', 'functional_registry'):
        r.path(provenance[key], PINS[key])
    registry = r.doc(provenance['functional_registry'])
    ids = registry['expected_case_ids']
    need(registry.get('oracle_origin') == 'verified_oracle_netlist'
         and len(ids) == len(set(ids)) == registry.get('case_count') == 125
         and [x['functional_case_id'] for x in registry['cases']] == ids,
         'exact current248 verified-oracle-netlist denominator required')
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
    need(len(ports) == 9 and all(type(p['width']) is int and p['width'] > 0 for p in ports)
         and sum(p['width'] for p in ports if p['direction'] == 'input') == 390
         and sum(p['width'] for p in ports if p['direction'] == 'output') == 129,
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
    # A fixed complete real transaction prefix is P-only. Its source and gold
    # remain the same existing corpus entry, never candidate-dependent data.
    warmup = provenance.get('power_warmup')
    need(type(warmup) is dict, 'fixed real-pin P warmup provenance required')
    warmup_module = r.module(warmup['module'], PINS['power_warmup'])
    policy = r.doc(warmup['policy'], PINS['power_warmup_policy'])
    prefix_fact = next(x for x in registry['cases'] if x['functional_case_id'] == policy['prefix_case_id'])
    r.path(policy['prefix_stimulus'], prefix_fact['raw_stimulus_sha256'])
    r.path(policy['prefix_gold'], prefix_fact['oracle_gold_sha256'])
    prefix_guard = next(x for x in guard['cases'] if x['case_id'] == policy['prefix_case_id'])
    need(policy['prefix_rows'] == prefix_fact['samples'] == prefix_guard['samples']
         and policy['prefix_known_bits'] == prefix_fact['oracle_defined_bits'] == prefix_guard['defined_bits']
         and prefix_guard['gold']['sha256'] == policy['prefix_gold']['sha256'],
         'P prefix is not the complete guarded existing case')
    prepared_input, prepared_gold = r.path(warmup['stimulus']), r.path(warmup['gold'])
    prepared_receipt = r.doc(warmup['receipt'])
    actual_warmup = warmup_module.verify(policy, r.path(provenance['original_stimulus']), power_input,
        r.path(provenance['current_gold']), prepared_input, prepared_gold, r.path(warmup['receipt']))
    need(actual_warmup == prepared_receipt, 'P warmup reconstruction differs')
    actual_window = warmup_module.actual_window(window, actual_warmup)
    window_ns = (actual_window['start_tick'] // 1000000, actual_window['end_tick'] // 1000000)
    power_state = dict(power_state, external_storage_model=stimulus_state['external_storage_model'],
                       external_storage_determinized_bits=stimulus_state['determinized_bits'],
                       power_stimulus=stimulus_state)
    execution = r.doc(execution_ref)
    need(r.path(execution['runtime_receipt']) == r.path(provenance['runtime_receipt']),
         'actual native runtime ref differs')
    runtime = _runtime(r, execution, provenance['runtime_receipt'], provenance['runtime_request'],
                       provenance['child_limits'], provenance['runtime_stdout'], provenance['runtime_stderr'])
    observed, wave = r.path(provenance['actual_observed']), r.path(provenance['waveform'])
    argv = execution['argv']
    need(argv == ['/opt/ppa-cad/bin/vvp', str(power_model),
                  '+INPUT=' + str(prepared_input),
                  '+OUTPUT=' + str(observed), '+WAVE=' + str(wave),
                  '+CAPTURE_START=' + str(window_ns[0]), '+CAPTURE_END=' + str(window_ns[1])]
         and tuple(provenance.get(k) for k in ('capture_start_ns', 'capture_end_ns')) == window_ns
         and provenance.get('scope') == 'pin_replay/model',
         'actual complete own-wave argv/window/scope differs')
    need(not observed.samefile(r.path(provenance['current_gold'])), 'actual output aliases its gold')
    need(not observed.samefile(prepared_gold), 'actual output aliases prepared gold')
    count = _int(fact['samples'], 'complete input rows', positive=True)
    actual_count = _int(actual_warmup['total_rows'], 'complete prefix and target rows', positive=True)
    _rows(r.path(provenance['original_stimulus']), 390, count)
    _rows(power_input, 390, count)
    _rows(prepared_input, 390, actual_count)
    _rows(observed, 129, actual_count)
    _rows(prepared_gold, 129, actual_count)
    _rows(r.path(provenance['current_gold']), 129, count)
    comparer = r.module(provenance['original_comparer'], PINS['original_comparer'])
    full_verdict = comparer.compare_files(prepared_gold, observed, actual_count, ports)
    need(full_verdict['passed'] is True and full_verdict['samples'] == actual_count
         and full_verdict['defined_bits'] == actual_warmup['prefix_known_bits'] + fact['oracle_defined_bits'],
         'complete real prefix or target output differs from guarded known bits')
    with tempfile.TemporaryDirectory(prefix='whole-pin-P-warmup-target-') as tmp:
        suffix = Path(tmp) / 'target.bits'
        suffix.write_bytes(b''.join(observed.read_bytes().splitlines(keepends=True)[actual_warmup['prefix_rows']:]))
        verdict = comparer.compare_files(r.path(provenance['current_gold']), suffix, count, ports)
    need(verdict['passed'] is True and verdict['samples'] == count
         and verdict['defined_bits'] == fact['oracle_defined_bits'],
         'complete native output differs from current oracle-defined bits')
    old_verdict = r.doc(provenance['original_complete_case_verdict'])
    need(all(old_verdict.get(k) == v for k, v in full_verdict.items())
         and old_verdict['actual_execution'] == execution
         and r.path(old_verdict['compiled_model']) == power_model
         and old_verdict['compile_receipt'] == power_compile_ref,
         'retained raw complete comparison differs')
    finish = re.findall(r'\$finish called at (\d+) \(1ps\)', r.path(provenance['runtime_stdout']).read_text())
    need(finish == [str((1 + 25 * actual_count) * 1000)], 'actual complete prefix and target EOF/finish time differs')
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
            'actual_complete_input_rows': actual_count, 'actual_complete_sample_count': actual_count,
            'power_warmup': dict(actual_warmup, provenance=warmup,
                                full_comparison=full_verdict, target_comparison=verdict),
            'full_case_completed': True, 'cycle_exact': True, 'case_result': verdict,
            'actual_netlist_gold_comparison': True, 'original_comparer_executed_unmodified': True,
            'oracle_defined_bits': verdict['defined_bits'], 'defined_bits_compared': verdict['defined_bits'],
            'reference_gold': provenance['current_gold'], 'original_stimulus': provenance['original_stimulus'],
            'observed': provenance['actual_observed'], 'execution': execution_ref,
            'compiled_model': provenance['power_model']['compiled_model'],
            'functional_compiled_model': provenance['compiled_model'], 'functional_binding': provenance['functional_binding'],
            'actual_runtime': runtime, 'bounded_runtime_sha256': PINS['runtime'],
            'actual_end_time_fs': (1 + 25 * actual_count) * 1000000,
            'window_exact': {'time_unit_s': '0.000000000000001',
                             'start_tick': window['start_tick'], 'end_tick': window['end_tick']},
            'actual_window_exact': actual_window,
            'scope': 'pin_replay/model', 'vcd': provenance['waveform'],
            'power_model': provenance['power_model'], 'power_initial_state': power_state,
            'power_stimulus': provenance['power_stimulus'],
            'comparator': provenance['original_comparer'], 'interface': provenance['interface'],
            'functional_registry': provenance['functional_registry'],
            'physical_pin_knownness_qualified': False, 'native_activity_consumption_qualified': False,
            'numeric_power_executed': False, 'scope_of_proof': 'Complete actual #1/#25 source-specific case and model/R7/current-gold binding only; original physical pin inventory, continuous knownness and consumed native power remain mandatory.'}
