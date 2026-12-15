"""R-only candidate reader for the external-array JPEG pin boundary.

No subprocess, compilation, simulation, initialization, power arithmetic or
schema publication. The common P3 consumer must independently validate F=1,
the accepted graph, both bindings, the fixed context and actual consumption.

input_provenance has the exact keys listed in REQUIRED. All references are
private trusted {path,sha256} values, not submission-provided metadata.
"""
import ast
import gzip
from decimal import Decimal
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import stat
import tempfile

TB_SHA = '3240dccf08b1691d238bf2b02e2ce5dd1290fbedbdffa0db57172ee6702ddbf9'
COMPARER_SHA = 'dc9c3bc0097e6bf4852a4fc870c45030a8dfc93de5fc661708f18940117c491a'
REGISTRY_SHA = '68023e47d521458261eb386abaf59b92b088156aef2074bc3312559f4290e59b'
DESCRIPTOR_SHA = '5b58d716b8f8934de8b215393efe6648cb744e85a0fdfbd22a3125e6f11e927e'
CELLS_SHA = '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
RENDERER_SHA = 'ecddcad646fb58fb4e67dec43f4d275f5237206cdc0ccbb9754e5c6bf8140a2e'
PROJECTION_SHA = 'ddd64e1126f49d03d12bbd830d08cfe89fdd74b93b7ace17eeba0a24befadbc0'
CANONICAL_API_SHA = '82fe034d02e001734eaf4c015600d7302d0d7617c2ab5b31a3abcc73b4db045f'
CANONICAL_POLICY_FILE_SHA = 'c7de6544d19594803c6132ddb9e1bf176185d9efb9b51dbfc592d56ad6a19cce'
CANONICAL_POLICY_SHA = '5901c8028da31c301f39add481ee6dca7be25c9056481fa30241b624b5f1d679'
REQUIRED = {'functional_case_id', 'power_case_id', 'stimulus', 'gold',
            'original_testbench', 'comparer', 'functional_registry',
            'configuration', 'power_plan', 'functional_compile_receipt',
            'power_compile_receipt', 'power_compiled_model', 'observer_source',
            'observer_renderer', 'observer_projection', 'binding_validator',
            'vvp', 'runner_uid', 'functional_binding', 'power_binding',
            'canonical_api', 'canonical_policy', 'ports','power_cells','power_initial_state_receipt','power_view_helper','power_init_rule','power_stimulus_helper',
            'power_startup','power_startup_inventory','power_startup_policy'}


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
        self.protected = set()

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
        if label not in {'actual output','actual vcd'}:
            self.protected.add(path)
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


def compare_complete(observed, stimulus, gold, ports, comparer, *, actual_vcd, original_testbench):
    """Re-execute original compare_sample on every L/H output, including X masks."""
    outputs, responses = ports['output_order'], ports['response_order']
    widths = {name:ports['interface']['outputs'][name] for name in outputs}
    response_widths = [ports['interface']['inputs'][name] for name in responses]
    require(len(outputs)==25 and len(responses)==4 and sum(widths.values())==257,
            'complete new boundary schema required')
    count, defined, vcd_info_count = 0, 0, 0
    with Path(observed).open() as obs, Path(stimulus).open() as inp, gzip.open(gold,'rt') as ref:
        for source_line in inp:
            driven = source_line.split()
            require(len(driven)==5 and re.fullmatch('[0-9a-fA-F]{10}',driven[0]) is not None,
                    'incomplete host40 plus SRAM read-data input row')
            for value,width in zip(driven[1:],response_widths):
                require(len(value)==width and re.fullmatch('[01xXzZ]+',value) is not None,
                        'malformed fullwidth four-state SRAM read data')
            for index,phase in enumerate(('L','H')):
                line=obs.readline()
                while line and not line.startswith('J '):
                    require(line=='VCD info: dumpfile '+str(actual_vcd)+' opened for output.\n' and vcd_info_count==0,
                            'unexpected/duplicate/wrongpath VCD info in original stdout')
                    vcd_info_count+=1
                    line=obs.readline()
                fields=line.split()
                require(len(fields)==32 and fields[:3]==['J',str(count),phase],
                        'native sample missing, reordered or malformed')
                wanted=driven[1:1+4]
                require([x.lower()for x in fields[3:7]]==[x.lower()for x in wanted],
                        'actual SRAM read-data input echo differs')
                expected=ref.readline().split()
                require(len(expected)==27 and expected[:2]==[str(count),phase],
                        'reference full L/H sample missing or reordered')
                values=dict(zip(outputs,fields[7:])); targets=dict(zip(outputs,expected[2:]))
                difference=comparer.compare_sample(values,targets,widths)
                require(difference is None,'original complete gold comparison failed: '+str(difference))
                defined+=comparer.defined_bits(targets,widths)
            count+=1
        require(count>0 and not ref.read(1),'reference has extra/missing samples')
        tail=obs.read()
        finish=re.fullmatch(re.escape(str(original_testbench))+r':62: \$finish called at ([0-9]+) \(1ps\)\s*',tail)
        require(vcd_info_count==1 and finish is not None and int(finish[1])==count*10000,
                'original EOF/finish time differs from complete10ns rows or native1ps precision')
    return count,2*count,defined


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
                    found |= '/'.join(stack) == 'jpeg_ext_tb/dut_inst'
                elif line.startswith('$upscope'):
                    require(bool(stack), 'unbalanced VCD scope')
                    stack.pop()
                elif line.startswith('$enddefinitions'):
                    require(not collecting and timescale is not None and found and not stack, 'original jpeg_ext_tb/dut_inst VCD scope/timescale absent')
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
            'scope': 'jpeg_ext_tb/dut_inst', 'physical_pin_activity_coverage': 'must be checked by common numerical core'}



def validate_runtime_identity(e,runtime,F,P,runner_uid,observed):
    require(all(type(value) is int for value in (runner_uid,F.get('compiler_uid'),P.get('compiler_uid'),
                e.get('compiler_uid'),runtime.get('tool_uid'),runtime.get('exit_code'))),
            'actual compiler/runner UID and exit must be integers, not Boolean')
    require(F['compiler_uid']==P['compiler_uid']==e['compiler_uid']==runtime['tool_uid']==runner_uid,
            'actual runtime UID differs from both original compilations')
    require(e['runtime_source_sha256']=='bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
            and runtime['runtime_sha256']==e['runtime_source_sha256']
            and runtime['argv']==e['argv'] and runtime['cwd']==e['cwd']
            and runtime['exit_code']==0 and runtime['timed_out'] is False
            and runtime['cleanup_errors']==[] and runtime['owned_remaining']==[]
            and runtime['owned_process_tree_reaped'] is True
            and runtime['log']==observed['path'] and observed['sha256']==e['stdout_sha256'],
            'comparison output is not the original bounded native VVP stdout')


def isolate_outputs(actual,protected):
    for name in ('output','vcd'):
        target=Path(actual[name]['path'])
        require(all(not target.samefile(path) for path in protected),
                'output/VCD aliases a protected original or late metadata role')
    require(not Path(actual['output']['path']).samefile(actual['vcd']['path']),
            'output and VCD roles alias')


def verify_native_case(execution_ref, input_provenance):
    o = input_provenance
    require(type(o) is dict and set(o) == REQUIRED, 'exact trusted input_provenance fields required')
    require(type(o['runner_uid']) is int and o['runner_uid'] >= 0, 'trusted runner UID required')
    a = Artifacts()
    refs = {k:a.ref(v,k) for k,v in o.items() if isinstance(v,dict)}
    pinned = {'power_view_helper':'97929121598a35eaa7bf431b2f337a4acc41c9290911769844d29fd57219441a','power_init_rule':'0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8','power_stimulus_helper':'6280889a181e853db594dcb0db12aebcdfc7b099a498f40736059e0d5c4ead3f','original_testbench':TB_SHA, 'comparer':COMPARER_SHA,
              'power_startup':'914682a55962016b6eddb77eb98b528b4e68467fd0c6c95ed90752448bd14699',
              'functional_registry':REGISTRY_SHA, 'configuration':DESCRIPTOR_SHA,
              'binding_validator':BINDING_SHA, 'observer_renderer':RENDERER_SHA,
              'observer_projection':PROJECTION_SHA, 'canonical_api':CANONICAL_API_SHA,
              'canonical_policy':CANONICAL_POLICY_FILE_SHA,
              'ports':'77eb3533bb606735f8dfccf271d83b28f8f74ad90a48285d44a30b9c9a552611'}
    for key,digest in pinned.items():
        require(refs[key]['sha256'] == digest, 'unqualified original/shared source '+key)
    require(REGISTRY_SHA is not None, 'new boundary formal registry not yet frozen for this reader')
    registry = a.document(refs['functional_registry'], 'functional registry')
    require(registry['oracle_comparator_sha256'] == refs['comparer']['sha256'], 'reference comparer identity changed')
    rows = {r['functional_case_id']:r for r in registry['cases']}
    require(len(rows) == len(registry['cases']) == 168 and o['functional_case_id'] in rows, 'original full case identity missing')
    row = rows[o['functional_case_id']]
    require(refs['stimulus']['sha256'] == row['raw_stimulus_sha256']
            and refs['gold']['sha256'] == row['oracle_gold_sha256'], 'original input/gold SHA differs from independent registry')
    with Path(refs['stimulus']['path']).open() as stream:
        count=sum(1 for _ in stream)
    require(count>0 and 2*count == row['samples'] == row['gold_records'] == row['sample_events'],
            'independent L/H gold sample count differs from complete input rows')
    canonical_api = load(refs['canonical_api'], '_jpeg_external_pin_canonical')
    descriptor = canonical_api.load_configuration(descriptor_path=refs['configuration']['path'], task_kind='jpeg_decoder')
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
    projection = load(refs['observer_projection'], '_jpeg_native_compile_projection')
    projected = projection.verify_compile_projection(refs['functional_compile_receipt'],
        refs['power_compile_receipt'], refs['observer_source'], refs['observer_renderer'],
        'jpeg_ext_tb/dut_inst', refs['original_testbench'], refs['binding_validator'])
    precision = projected['actual_global_precision_fs']
    require(precision == 1000 and projected['functional_global_precision_fs']==precision
            and projected['power_global_precision_fs']==precision, 'actual F/P global precision differs')
    F = a.document(refs['functional_compile_receipt'], 'F compilation')
    P = a.document(refs['power_compile_receipt'], 'P compilation')
    require(P['power_startup']['transform']==refs['power_startup']
            and P['power_startup']['inventory']==refs['power_startup_inventory']
            and P['power_startup']['policy']==refs['power_startup_policy'],
            'P startup helper/inventory/policy differs from fixed context')
    require(len(P['inputs']) == 5, 'official P needs source/model/TB/observer/UDP clones')
    require(same(refs['power_cells'], a.ref(P['power_cells'],'P UDP clone source'))
            and same(refs['power_initial_state_receipt'],a.ref(P['power_initial_state_receipt'],'P UDP initial-state receipt')),
            'official UDP clone or receipt role differs')
    require(len(F['inputs']) == 3 and any(x['sha256_before'] == CELLS_SHA for x in F['inputs']), 'original three-source fixed-model compilation required')
    for step in (F,P):
        for item in step['inputs']:
            require(item['sha256_before']==item['sha256_after'],'compiled input changed during compilation')
            a.ref({'path':item['path'],'sha256':item['sha256_before']}, 'actual compiled input')
        for item in step['tools']+step['runtime_dependencies']:
            a.ref(item, 'actual compiler/tool dependency')
        a.ref(step['model'], 'actual compiled output')
    fb = a.document(refs['functional_binding'], 'actual functional binding')
    pb = a.document(refs['power_binding'], 'actual power binding')
    validator = load(refs['binding_validator'], '_jpeg_original_compile_binding')
    for bound,step,receipt_ref,binding_ref in [(fb,F,refs['functional_compile_receipt'],refs['functional_binding']),(pb,P,refs['power_compile_receipt'],refs['power_binding'])]:
        require(bound.get('format') in ('chip-submitted-netlist-functional-binding-v1','chip-power-view-binding-v1') and bound.get('mapping_executed') is False, 'actual distinct view binding required')
        require(same(a.ref(bound['compiler_receipt'],'bound compiler receipt'),receipt_ref)
                and same(a.ref(bound['compiled_model'],'bound actual model'),a.ref(step['model'],'actual compiler output')), 'binding/actual compilation role differs')
        require(bound['fixed_cell_model_sha256'] == CELLS_SHA, 'fixed cell model differs')
        for key in ('intake_receipt','hardware_graph','functional_simulation','physical_netlist','initial_state'):
            a.ref(bound[key], 'bound '+key)
        # Reuse the unchanged be265 validator, not a parallel binding algorithm.
        # Only a newly owned temporary metadata file is written/deleted.
        if bound['format']=='chip-submitted-netlist-functional-binding-v1':
            with tempfile.TemporaryDirectory(prefix='jpeg-revalidate-binding-') as temporary:
                recomputed = validator.bind(bound['intake_receipt']['path'], receipt_ref['path'],str(Path(temporary)/'binding.json'))
                require(recomputed['binding_sha256'] == binding_ref['sha256'], 'be265 binding revalidation differs')
        else:
            helper=load(refs['power_view_helper'],'_native_power_binding')
            helper.verify(binding_ref,refs['functional_binding'],refs['power_compile_receipt'],refs['observer_source'],refs['observer_renderer'],'jpeg_ext_tb/dut_inst',refs['original_testbench'],refs['binding_validator'])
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
    stimulus_helper=load(refs['power_stimulus_helper'],'_native_power_stimulus_rule')
    stimulus_proof=stimulus_helper.verify(refs['stimulus']['path'],actual['stimulus']['path'],e['power_stimulus'])
    actual_canonical = canonical_api.canonical_full_input(refs['stimulus']['path'],configuration=descriptor,input_format='pinput')
    require(actual_canonical==row['canonical_stimulus_sha256']==selected['canonical_stimulus_sha256'], 'actual complete four-state pin events canonical identity differs')
    runtime=a.document(e['runtime_receipt'],'original bounded runtime receipt')
    validate_runtime_identity(e,runtime,F,P,o['runner_uid'],actual['output'])
    # Classify artifacts by role, not by a path subtraction: late runtime receipt
    # aliases remain protected even if they name the same pathname as stdout.
    isolate_outputs(actual,a.protected)

    require(e['vcd'].get('scope') == 'jpeg_ext_tb/dut_inst', 'actual observer scope differs')
    cwd = Path(e['cwd'])
    require(cwd.is_absolute() and cwd.is_dir(), 'actual native cwd is missing')
    cwd = cwd.resolve(strict=True)
    argv = e['argv']
    require(type(argv) is list and len(argv) == 6 and all(isinstance(x,str) and '\x00' not in x for x in argv), 'actual native argv malformed')
    require(Path(argv[0]).is_absolute() and argument_path(argv[0],cwd) == refs['vvp']['path']
            and argv[1] == '-n' and argument_path(argv[2],cwd) == actual['compiled_model']['path'], 'native argv does not use the actual pinned P model/vvp')
    args = {}
    for arg in argv[3:]:
        require(arg.startswith('+') and '=' in arg, 'extra runtime/plugin option forbidden')
        key,value = arg[1:].split('=',1)
        require(key not in args and value, 'duplicate/empty original or observer argument')
        args[key] = value
    required = {'INPUT','CHIP_OWN_VCD','CHIP_OWN_START_FS'}
    require(set(args) == required, 'native argument roles changed or ports-only +vcd enabled')
    for flag,key in [('INPUT','stimulus'),('CHIP_OWN_VCD','vcd')]:
        require(argument_path(packed_path_argument(args[flag]),cwd) == actual[key]['path'], 'actual +'+flag+' resolves to another file')
    require(re.fullmatch('[0-9]+',args['CHIP_OWN_START_FS']) is not None, 'integer observer start required')
    capture_start = int(args['CHIP_OWN_START_FS'])
    require(type(e.get('capture_start_fs')) is int and e['capture_start_fs'] == capture_start
            and 0 <= capture_start == start and capture_start%precision==0, 'actual capture starts after the fixed window or exceeds simulator precision')
    capture_end = None
    if 'CHIP_OWN_END_FS' in args:
        require(re.fullmatch('[0-9]+',args['CHIP_OWN_END_FS']) is not None, 'integer observer end required')
        capture_end = int(args['CHIP_OWN_END_FS'])
        require(type(e.get('capture_end_fs')) is int and e['capture_end_fs'] == capture_end
                and capture_start < capture_end <= original_end and capture_end >= end and capture_end%precision==0, 'observer end changes/extends the original window')
    else:
        require(e.get('capture_end_fs') is None, 'unexecuted observer end was declared')
    for key,expected in [('original_complete_input_rows',count),('original_complete_sample_count',2*count),
                         ('original_complete_sample_events',2*count),('actual_end_time_fs',original_end),('duration_fs',original_end)]:
        if key in e:
            require(type(e[key]) is int and e[key] == expected, 'self-declared '+key+' contradicts original TB/input')
    comparer=load(refs['comparer'],'_jpeg_external_original_comparer')
    complete_rows,sample_count,defined=compare_complete(actual['output']['path'],
        actual['stimulus']['path'],refs['gold']['path'],a.document(refs['ports'],'ports'),comparer,
        actual_vcd=actual['vcd']['path'],original_testbench=P['power_startup_testbench']['path'])
    require(complete_rows==count and sample_count==row['samples'] and defined==row['oracle_defined_bits'],
            'complete original input/sample/defined-bit counts differ')
    passed,detail=True,'all original defined bits match at both phases'
    tree=ast.parse(Path(refs['comparer']['path']).read_text())
    identities={node.name:hashlib.sha256(ast.get_source_segment(Path(refs['comparer']['path']).read_text(),node).encode()).hexdigest()
                for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in {'compare_sample','defined_bits'}}
    vcd = vcd_bounds(actual['vcd']['path'], capture_start, end, original_end, precision)
    a.stable()
    case_result = {'name':o['functional_case_id'],'evaluated':True,'passed':passed,'detail':detail,
                   'output_trace_path':actual['output']['path'],'output_trace_sha256':actual['output']['sha256']}
    return {'qualified':True, 'original_function_executed_unmodified':False,'power_view_matches_functional_graph':True,'power_initial_state':pb['power_initial_state'],'power_stimulus':stimulus_proof,
            'reference_gold':refs['gold'], 'comparator':refs['comparer'],
            'full_case_completed':True, 'cycle_exact':True,
            'oracle_defined_bits':row['oracle_defined_bits'], 'defined_bits_compared':row['oracle_defined_bits'],
            'canonical_stimulus_policy_sha256':registry['canonical_stimulus_policy_sha256'],
            'actual_global_precision_fs':precision, 'global_precision_preserved':True,
            'functional_case_id':o['functional_case_id'], 'power_case_id':o['power_case_id'],
            'original_stimulus':refs['stimulus'], 'original_gold':refs['gold'],
            'original_testbench':refs['original_testbench'], 'oracle_comparator':refs['comparer'],
            'power_startup':P['power_startup'],'power_startup_testbench':P['power_startup_testbench'],
            'comparer_function_sha256':identities, 'original_complete_input_rows':count,
            'original_complete_sample_count':2*count, 'original_complete_sample_events':2*count, 'gold_records':2*count, 'actual_end_time_fs':original_end,
            'end_derivation':'complete 5-field rows *10ns; v2 core P TB L@4/H@7, host at0, SRAM read data at6, clock5/10, final fall then EOF/finish at 10N; static clock/host0 and designated P-only SRAM read data0 before the first scheduled response',
            'observed':actual['output'], 'case_result':case_result,
            'power_compiled_model':actual['compiled_model'], 'power_compile_receipt':actual['compile_receipt'],
            'observer_compile_projection':projected, 'execution':a.ref(execution_ref,'execution receipt'),
            'vcd_transport':vcd, 'fixed_window':selected['window'],
            'functional_registry':refs['functional_registry'], 'reference_input_configuration':refs['configuration'],
            'canonical_stimulus_sha256':row['canonical_stimulus_sha256'], 'fixed_power_plan':refs['power_plan'],
            'scope_of_proof':'Complete original input identity, persistent source-array initial estimate, qualified gate gold and separate native scalar estimate plus observer compilation. Full F, physical context and pin consumption remain separate checks.'}
