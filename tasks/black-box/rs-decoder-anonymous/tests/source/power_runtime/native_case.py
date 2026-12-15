"""R-only candidate reader for the upstream-SRAM core pin boundary (v2).

No subprocess, compilation, simulation, initialization, power arithmetic or
schema publication. The common P3 consumer must independently validate F=1,
the accepted graph, both bindings, the fixed context and actual consumption.

input_provenance has the exact keys listed in REQUIRED. All references are
private trusted {path,sha256} values, not submission-provided metadata.
"""
import ast
import copy
from decimal import Decimal
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import stat
import tempfile
import power_view

TB_SHA = '1131ba827cbcf81abd158f2c537614cf73fe63641c0fde18885eaf591e6ed6b8'
COMPARER_SHA = '255ff196091cf1e564d55ec1e7dc6948bab7bf0aa98f38565451f41c514d7645'
REGISTRY_SHA = 'b58c41b532067336b328a8526ec4689f8db37752819d823ef7e24ed8870a9cc9'
DESCRIPTOR_SHA = '92197caf4476ddbf007822feabc34877646a2be658bf49d1bf3b5bd5cf73ded6'
CELLS_SHA = '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
RENDERER_SHA = 'ecddcad646fb58fb4e67dec43f4d275f5237206cdc0ccbb9754e5c6bf8140a2e'
PROJECTION_SHA = '9ac0651a60ae52d5fa411bcd34af13fc813432acd7f2ee25ca92b0b5488942c5'
CANONICAL_API_SHA = 'e2b6b4527304bd497ee52358248d3f0712ff3227bfa71477b02f9337689cf530'
CANONICAL_POLICY_FILE_SHA = 'a49bdefdc17cd0ca178150739d855132a9efafe46fdddda3c8669450fcafd35f'
CANONICAL_POLICY_SHA = '8b7a380e93019846e2dd2802e21762aeae4a449870b39c5bbfae06f5ae4a64f5'
REQUIRED = {'functional_case_id', 'power_case_id', 'stimulus', 'gold',
            'original_testbench', 'comparer', 'functional_registry',
            'configuration', 'power_plan', 'functional_compile_receipt',
            'power_compile_receipt', 'power_compiled_model', 'observer_source',
            'observer_renderer', 'observer_projection', 'binding_validator',
            'vvp', 'runner_uid', 'functional_binding', 'power_binding',
            'canonical_api', 'canonical_policy'}


class NativeCaseError(ValueError):
    pass


def require(value, message):
    if not value:
        raise NativeCaseError(message)


def sha(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


class Artifacts:
    def __init__(self):
        self.seen = {}

    @staticmethod
    def signature(path):
        s = path.stat()
        return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns

    def ref(self, value, label):
        require(type(value) is dict and isinstance(value.get('path'), str), 'missing '+label)
        digest = value.get('sha256')
        require(isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest), 'invalid SHA '+label)
        path = Path(value['path'])
        require(path.is_absolute() and path.is_file() and not path.is_symlink(), 'missing regular absolute '+label)
        path = path.resolve(strict=True)
        require(stat.S_ISREG(path.stat().st_mode), 'nonregular '+label)
        before = self.signature(path)
        require(sha(path) == digest, 'changed artifact '+label)
        require(self.signature(path) == before, 'artifact changed while hashing '+label)
        if path in self.seen:
            require(self.seen[path] == (digest, before), 'conflicting artifact identity '+label)
        self.seen[path] = digest, before
        return {'path': str(path), 'sha256': digest}

    def document(self, value, label):
        ref = self.ref(value, label)
        doc = json.loads(Path(ref['path']).read_bytes())
        require(type(doc) is dict, 'object required '+label)
        return doc

    def stable(self):
        for path, (_, signature) in self.seen.items():
            require(path.resolve(strict=True) == path and self.signature(path) == signature,
                    'retained artifact mutated during validation')


def load(ref, label):
    spec = importlib.util.spec_from_file_location(label, ref['path'])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def same(left, right):
    return left['path'] == right['path'] and left['sha256'] == right['sha256']


def argument_path(value, cwd):
    require(isinstance(value, str) and value and '\x00' not in value, 'invalid native path argument')
    path = Path(value)
    if not path.is_absolute():
        path = cwd/path
    return str(path.resolve(strict=True))


def packed_path_argument(value):
    require(isinstance(value,str) and value and '\x00' not in value, 'invalid packed path argument')
    try:
        encoded=value.encode('ascii')
    except UnicodeEncodeError as error:
        raise NativeCaseError('packed path argument must be ASCII') from error
    require(len(encoded)<=1023, 'packed path argument exceeds 1023 bytes')
    return value


def original_comparer(source):
    """Execute the exact original functions, avoiding module import side effects."""
    text = Path(source['path']).read_text()
    tree = ast.parse(text)
    names = ('read_rows', 'first_difference', 'judge')
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    require({n.name for n in functions} == set(names), 'original comparer functions missing')
    row = [n for n in tree.body if isinstance(n, ast.Assign)
           and any(isinstance(t, ast.Name) and t.id in {'WIDTHS','ROW_BYTES','ROW'} for t in n.targets)]
    require(len(row) == 3, 'exact 218-bit original ROW policy constants missing')
    namespace = {'re': re}
    module = ast.fix_missing_locations(ast.Module(body=copy.deepcopy(row+functions), type_ignores=[]))
    exec(compile(module, source['path'], 'exec'), namespace)
    identities = {n.name: hashlib.sha256(ast.get_source_segment(text, n).encode()).hexdigest()
                  for n in functions}
    return namespace, identities


def window_fs(window):
    require(type(window) is dict and set(window) == {'start_tick','end_tick','time_unit_s'}, 'exact planned window required')
    start, end = window['start_tick'], window['end_tick']
    require(type(start) is int and type(end) is int and 0 <= start < end, 'invalid planned ticks')
    unit = Decimal(str(window['time_unit_s']))
    require(unit.is_finite() and unit > 0, 'invalid window time unit')
    values = [Fraction(x)*Fraction(unit)*10**15 for x in (start,end)]
    require(all(x.denominator == 1 for x in values), 'window is not exact integer fs')
    return tuple(x.numerator for x in values)


def vcd_bounds(path, capture_start, window_end, original_end, precision):
    """Header/scope/timestamp transport only; activity and pin coverage are P3 core's job."""
    stack, found, timescale, collecting = [], False, None, False
    header, scale, first, last = True, [], None, None
    factors = {'s':10**15, 'ms':10**12, 'us':10**9, 'ns':10**6, 'ps':10**3, 'fs':1}
    with Path(path).open('rt', encoding='ascii') as stream:
        for line in stream:
            line = line.strip()
            if header:
                if line.startswith('$timescale'):
                    require(timescale is None and not collecting, 'multiple VCD timescales')
                    collecting = True
                    scale = [line.removeprefix('$timescale')]
                elif collecting:
                    scale.append(line)
                if collecting and '$end' in line:
                    match = re.fullmatch(r'\s*(1|10|100)\s*(s|ms|us|ns|ps|fs)\s*\$end\s*', ' '.join(scale))
                    require(match is not None, 'unsupported VCD timescale')
                    timescale = int(match[1])*factors[match[2]]
                    collecting = False
                if line.startswith('$scope '):
                    words = line.split()
                    require(len(words) == 4 and words[-1] == '$end', 'malformed VCD scope')
                    stack.append(words[2])
                    found |= '/'.join(stack) == 'tb/u'
                elif line.startswith('$upscope'):
                    require(bool(stack), 'unbalanced VCD scope')
                    stack.pop()
                elif line.startswith('$enddefinitions'):
                    require(not collecting and timescale is not None and found and not stack, 'original tb/u VCD scope/timescale absent')
                    header = False
            elif line.startswith('#'):
                require(re.fullmatch('#[0-9]+', line) is not None, 'malformed VCD timestamp')
                tick = int(line[1:])*timescale
                require(last is None or tick >= last, 'VCD timestamps run backwards')
                require(tick <= original_end, 'VCD extends past trusted original EOF')
                require(tick%precision==0, 'VCD adds a tick below actual simulator precision')
                first = tick if first is None else first
                last = tick
    require(not header and first == capture_start and last is not None and last >= window_end,
            'VCD does not cover the exact fixed window')
    return {'first_timestamp_fs': first, 'last_timestamp_fs': last, 'time_unit_fs': timescale,
            'scope': 'tb/u', 'physical_pin_activity_coverage': 'must be checked by common numerical core'}


def verify_native_case(execution_ref, input_provenance):
    o = input_provenance
    require(type(o) is dict and set(o) == REQUIRED, 'exact trusted input_provenance fields required')
    require(type(o['runner_uid']) is int and o['runner_uid'] >= 0, 'trusted runner UID required')
    a = Artifacts()
    refs = {k:a.ref(v,k) for k,v in o.items() if isinstance(v,dict)}
    pinned = {'original_testbench':TB_SHA, 'comparer':COMPARER_SHA,
              'functional_registry':REGISTRY_SHA, 'configuration':DESCRIPTOR_SHA,
              'binding_validator':BINDING_SHA, 'observer_renderer':RENDERER_SHA,
              'observer_projection':PROJECTION_SHA, 'canonical_api':CANONICAL_API_SHA,
              'canonical_policy':CANONICAL_POLICY_FILE_SHA}
    for key,digest in pinned.items():
        require(refs[key]['sha256'] == digest, 'unqualified original/shared source '+key)
    require(REGISTRY_SHA is not None, 'new boundary formal registry not yet frozen for this reader')
    registry = a.document(refs['functional_registry'], 'functional registry')
    require(registry['oracle_comparator_sha256'] == refs['comparer']['sha256'], 'reference comparer identity changed')
    rows = {r['functional_case_id']:r for r in registry['cases']}
    require(len(rows) == len(registry['cases']) == 112 and o['functional_case_id'] in rows, 'original full case identity missing')
    row = rows[o['functional_case_id']]
    require(refs['stimulus']['sha256'] == row['raw_stimulus_sha256']
            and refs['gold']['sha256'] == row['oracle_gold_sha256'], 'original input/gold SHA differs from independent registry')
    raw = Path(refs['stimulus']['path']).read_bytes()
    lines = raw.splitlines(keepends=True)
    require(lines and all(re.fullmatch(rb'[01] [01] [0-9a-fA-F]{2}(?: [01xXzZ]{8}){4}\n',x) for x in lines), 'incomplete/malformed full seven-field four-state pin input')
    count = len(lines)
    require(count == row['samples'] == row['gold_records'] and row['sample_events']==2*count, 'independent gold-record/sample-event count differs')
    canonical_api = load(refs['canonical_api'], '_rs_external_pin_canonical')
    descriptor = canonical_api.load_configuration(descriptor_path=refs['configuration']['path'], task_kind='rs_decoder')
    require(canonical_api.policy_sha256()==CANONICAL_POLICY_SHA
            and a.document(refs['canonical_policy'],'canonical policy')==canonical_api.POLICY
            and registry['canonical_stimulus_policy_sha256']==CANONICAL_POLICY_SHA, 'new canonical policy differs')
    original_end = count*10_000_000
    plan = a.document(refs['power_plan'], 'independent fixed plan')
    require(plan.get('format') == 'chip-ppa-power-plan-v1', 'independent fixed power plan required')
    planned = {r['id']:r for r in plan['cases']}
    require(len(planned) == len(plan['cases']) and set(planned) == set(plan['expected_case_ids']), 'fixed plan IDs differ')
    require(o['power_case_id'] in planned, 'unknown fixed power case')
    selected = planned[o['power_case_id']]
    require(selected['functional_case_id'] == o['functional_case_id']
            and selected['stimulus_sha256'] == refs['stimulus']['sha256']
            and selected['canonical_stimulus_sha256'] == row['canonical_stimulus_sha256']
            and selected['oracle_gold_sha256'] == refs['gold']['sha256'], 'fixed plan original-case binding differs')
    start,end = window_fs(selected['window'])
    require(end <= original_end, 'planned window exceeds trusted original EOF')
    projection = load(refs['observer_projection'], '_rs_native_compile_projection')
    projected = projection.verify_compile_projection(refs['functional_compile_receipt'],
        refs['power_compile_receipt'], refs['observer_source'], refs['observer_renderer'],
        'tb/u', refs['original_testbench'], refs['binding_validator'])
    precision = projected['actual_global_precision_fs']
    require(precision == 1000 and projected['functional_global_precision_fs']==precision
            and projected['power_global_precision_fs']==precision, 'actual F/P global precision differs')
    F = a.document(refs['functional_compile_receipt'], 'F compilation')
    P = a.document(refs['power_compile_receipt'], 'P compilation')
    require(len(F['inputs']) == 3 and any(x['sha256_before'] == CELLS_SHA for x in F['inputs']), 'original three-source fixed-model compilation required')
    for step in (F,P):
        for item in step['inputs']:
            a.ref({'path':item['path'],'sha256':item['sha256_before']}, 'actual compiled input')
        for item in step['tools']+step['runtime_dependencies']:
            a.ref(item, 'actual compiler/tool dependency')
        a.ref(step['model'], 'actual compiled output')
    fb = a.document(refs['functional_binding'], 'actual functional binding')
    pb = a.document(refs['power_binding'], 'actual power binding')
    validator = load(refs['binding_validator'], '_rs_original_compile_binding')
    for role,bound,step,receipt_ref,binding_ref in [('F',fb,F,refs['functional_compile_receipt'],refs['functional_binding']),('P',pb,P,refs['power_compile_receipt'],refs['power_binding'])]:
        expected_format = 'chip-submitted-netlist-functional-binding-v1' if role == 'F' else power_view.BINDING_FORMAT
        require(bound.get('format') == expected_format and bound.get('mapping_executed') is False, 'actual native compilation binding required')
        require(same(a.ref(bound['compiler_receipt'],'bound compiler receipt'),receipt_ref)
                and same(a.ref(bound['compiled_model'],'bound actual model'),a.ref(step['model'],'actual compiler output')), 'binding/actual compilation role differs')
        require(bound['fixed_cell_model_sha256'] == CELLS_SHA, 'fixed cell model differs')
        for key in ('intake_receipt','hardware_graph','functional_simulation','physical_netlist','initial_state'):
            a.ref(bound[key], 'bound '+key)
        # Reuse the unchanged be265 validator, not a parallel binding algorithm.
        # Only a newly owned temporary metadata file is written/deleted.
        if role == 'F':
            with tempfile.TemporaryDirectory(prefix='rs-revalidate-binding-') as temporary:
                recomputed = validator.bind(bound['intake_receipt']['path'], receipt_ref['path'],
                                            str(Path(temporary)/'binding.json'))
                require(recomputed['binding_sha256'] == binding_ref['sha256'], 'functional binding revalidation differs')
        else:
            power_view.verify_binding(bound, bound['intake_receipt']['path'])
    for key in ('submitted_netlist_sha256','library_sha256','fixed_cell_model_sha256'):
        require(fb[key] == pb[key], 'F/P accepted hardware/library identity differs')
    for key in ('intake_receipt','hardware_graph','functional_simulation','physical_netlist','initial_state'):
        require(same(a.ref(fb[key],'F '+key),a.ref(pb[key],'P '+key)), 'F/P accepted artifact differs: '+key)
    require(not Path(F['model']['path']).samefile(P['model']['path']), 'F and P compiled outputs alias one inode')
    require(same(a.ref(P['model'],'actual P model'), refs['power_compiled_model']), 'P compiled model role changed')
    require(any(same(a.ref(x,'runtime tool'),refs['vvp']) for x in P['tools']+P['runtime_dependencies']), 'actual vvp is absent from original tool closure')
    e = a.document(execution_ref, 'actual native execution')
    require(e.get('format') == 'chip-native-testbench-execution-v1', 'actual native TB execution format required')
    require(type(e.get('exit_code')) is int and e['exit_code'] == 0
            and e.get('timed_out') is False and e.get('cleanup_errors') == []
            and e.get('inputs_unchanged') is True and type(e.get('compiler_uid')) is int
            and e.get('compiler_uid') == o['runner_uid'], 'native execution is unhealthy')
    actual = {key:a.ref(e[key], 'actual '+key) for key in ('stimulus','output','vcd','compiled_model','compile_receipt')}
    require(same(actual['compiled_model'],refs['power_compiled_model'])
            and same(actual['compile_receipt'],refs['power_compile_receipt']), 'execution used another F/P compiled artifact')
    power_view.verify_stimulus(a.ref(e['power_stimulus'], 'power stimulus projection'), refs['stimulus'], actual['stimulus'])
    actual_canonical = canonical_api.canonical_full_input(refs['stimulus']['path'],configuration=descriptor,input_format='pinput')
    require(actual_canonical==row['canonical_stimulus_sha256']==selected['canonical_stimulus_sha256'], 'actual complete four-state pin events canonical identity differs')
    # A P observation may never stand in for its own independent oracle gold,
    # or overwrite a protected source/receipt/model under another pathname.
    for key in ('output','vcd'):
        target = Path(actual[key]['path'])
        require(all(not target.samefile(item['path']) for item in refs.values()), 'P output aliases a protected original artifact')
        require(not target.samefile(actual['stimulus']['path']), 'P output aliases actual stimulus')
    require(not Path(actual['output']['path']).samefile(actual['vcd']['path']), 'output and VCD roles alias')

    require(e['vcd'].get('scope') == 'tb/u', 'actual observer scope differs')
    cwd = Path(e['cwd'])
    require(cwd.is_absolute() and cwd.is_dir(), 'actual native cwd is missing')
    cwd = cwd.resolve(strict=True)
    argv = e['argv']
    require(type(argv) is list and len(argv) >= 7 and all(isinstance(x,str) and '\x00' not in x for x in argv), 'actual native argv malformed')
    require(Path(argv[0]).is_absolute() and argument_path(argv[0],cwd) == refs['vvp']['path']
            and argv[1] == '-n' and argument_path(argv[2],cwd) == actual['compiled_model']['path'], 'native argv does not use the actual pinned P model/vvp')
    args = {}
    for arg in argv[3:]:
        require(arg.startswith('+') and '=' in arg, 'extra runtime/plugin option forbidden')
        key,value = arg[1:].split('=',1)
        require(key not in args and value, 'duplicate/empty original or observer argument')
        args[key] = value
    required = {'stim','out','CHIP_OWN_VCD','CHIP_OWN_START_FS'}
    require(required <= set(args) <= required|{'CHIP_OWN_END_FS'}, 'native argument roles changed or ports-only +vcd enabled')
    for flag,key in [('stim','stimulus'),('out','output'),('CHIP_OWN_VCD','vcd')]:
        require(argument_path(packed_path_argument(args[flag]),cwd) == actual[key]['path'], 'actual +'+flag+' resolves to another file')
    require(re.fullmatch('[0-9]+',args['CHIP_OWN_START_FS']) is not None, 'integer observer start required')
    capture_start = int(args['CHIP_OWN_START_FS'])
    require(type(e.get('capture_start_fs')) is int and e['capture_start_fs'] == capture_start
            and 0 <= capture_start <= start and capture_start%precision==0, 'actual capture starts after the fixed window or exceeds simulator precision')
    capture_end = None
    if 'CHIP_OWN_END_FS' in args:
        require(re.fullmatch('[0-9]+',args['CHIP_OWN_END_FS']) is not None, 'integer observer end required')
        capture_end = int(args['CHIP_OWN_END_FS'])
        require(type(e.get('capture_end_fs')) is int and e['capture_end_fs'] == capture_end
                and capture_start < capture_end <= original_end and capture_end >= end and capture_end%precision==0, 'observer end changes/extends the original window')
    else:
        require(e.get('capture_end_fs') is None, 'unexecuted observer end was declared')
    for key,expected in [('original_complete_input_rows',count),('original_complete_sample_count',count),
                         ('original_complete_sample_events',2*count),('actual_end_time_fs',original_end),('duration_fs',original_end)]:
        if key in e:
            require(type(e[key]) is int and e[key] == expected, 'self-declared '+key+' contradicts original TB/input')
    functions, identities = original_comparer(refs['comparer'])
    gold = functions['read_rows'](refs['gold']['path'], count)
    require(gold is not None and len(gold) == count, 'independent original gold is incomplete')
    require(sum(ch != 'x' for line in gold for ch in line if ch != ' ') == row['oracle_defined_bits'], 'original gold defined-bit policy changed')
    passed,detail = functions['judge']({'cycles':count,'expected':gold}, actual['output']['path'])
    require(passed is True, 'original complete gold comparison failed: '+detail)
    vcd = vcd_bounds(actual['vcd']['path'], capture_start, end, original_end, precision)
    a.stable()
    case_result = {'name':o['functional_case_id'],'evaluated':True,'passed':passed,'detail':detail,
                   'output_trace_path':actual['output']['path'],'output_trace_sha256':actual['output']['sha256']}
    return {'qualified':True, 'native_driver_and_known_inputs_preserved':True, 'power_initial_state_determinized':True, 'initialization_via_complete_caller_stimulus':True,
            'reference_gold':refs['gold'], 'comparator':refs['comparer'],
            'full_case_completed':True, 'cycle_exact':True,
            'oracle_defined_bits':row['oracle_defined_bits'], 'defined_bits_compared':row['oracle_defined_bits'],
            'canonical_stimulus_policy_sha256':registry['canonical_stimulus_policy_sha256'],
            'actual_global_precision_fs':precision, 'global_precision_preserved':True,
            'functional_case_id':o['functional_case_id'], 'power_case_id':o['power_case_id'],
            'original_stimulus':refs['stimulus'], 'original_gold':refs['gold'],
            'original_testbench':refs['original_testbench'], 'oracle_comparator':refs['comparer'],
            'comparer_function_sha256':identities, 'original_complete_input_rows':count,
            'original_complete_sample_count':count, 'original_complete_sample_events':2*count, 'gold_records':count, 'actual_end_time_fs':original_end,
            'end_derivation':'complete seven-field pin rows *10ns; exact pinned v2 core TB: inputs@0, SRAM requests@4, clock rise@5, SRAM read data@6, outputs and requests@9, last+9 sample then+1 EOF/close/finish, clock1, no extra finalfall/drive/sample/eval',
            'observed':actual['output'], 'case_result':case_result,
            'power_compiled_model':actual['compiled_model'], 'power_compile_receipt':actual['compile_receipt'],
            'observer_compile_projection':projected, 'execution':a.ref(execution_ref,'execution receipt'),
            'vcd_transport':vcd, 'fixed_window':selected['window'],
            'functional_registry':refs['functional_registry'], 'reference_input_configuration':refs['configuration'],
            'canonical_stimulus_sha256':row['canonical_stimulus_sha256'], 'fixed_power_plan':refs['power_plan'],
            'scope_of_proof':'Original complete input/gold/native-argv and observer-only compilation projection. Accepted graph, full F, context, power/bindings and physical pin consumption remain common P3 checks.'}
