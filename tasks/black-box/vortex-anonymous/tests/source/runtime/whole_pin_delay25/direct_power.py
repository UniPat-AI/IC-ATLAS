"""Private whole-pin delay25 own-wave adapter; original native numerical core.

Only case/source/role binding is new. No activity, power, delay, area or score
algorithm is implemented here. Caller supplies the original single R7 manager.
"""
from decimal import Decimal
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys
import threading
import tempfile
from types import SimpleNamespace

CORE_SHA = 'f427d6df5f5288624469066c18111fad11ccb143cef6dbe9dc5c338f28983d54'
PAYLOAD_SHA = '3d9c188fe57b87bfab88592fb51a1ffddad7db5d24cb8a73030c6ce01d6acd24'
BINDING_SHA = 'be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
READER_SHA = '56b57bf0b02abd7b42d83d83a2fd38d7d27ff5cfc0995fc41afe5b58803ba030'
SCORER_SHA = '1fc6d798d214c76b0b86e6539f6fe6401730d53b6dd741406f4af01234ffe529'
DIRECT_AD_SHA = '219ba7667d3d0180b8b8aa9ea244099117795316530c2256c6b22af74389b865'
BOUNDED_RUNTIME_SHA = 'bb70676ec3bf1870a36372154ca07d4fb5b2783c044d2f7d0fab3d1167ae1ecd'
FOURSTATE_RUNTIME_SHA = 'bdef49c246af9bdd5e8b7a61b5b45210e46eae8296e087b5288ab14388db7638'
GOLD_SHA = 'c26df03e07467602575aa600235d0375e57385128e39a6ad7e2139ef292a0793'
GOLD_API_SHA = 'da57a6cd92a600cd7388bebb843dea8612713a2b723adb1c6e9e022840de9b43'

def sha(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1048576), b''):
            value.update(block)
    return value.hexdigest()


def dump(path, value):
    Path(path).write_text(json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+'\n')


def checked(ref):
    path = Path(ref['path']).resolve(strict=True)
    if sha(path) != ref['sha256']:
        raise ValueError('trusted artifact changed: '+str(path))
    return path


def load(ref, name):
    path = checked(ref)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def document(ref):
    return json.loads(checked(ref).read_text())


def install_run_manager(manager, support, common, *, runtime_sha256):
    """Install a single caller-owned qualified manager on this fresh common module."""
    keys = {BOUNDED_RUNTIME_SHA: 'bounded_runtime', FOURSTATE_RUNTIME_SHA: 'bounded_runtime_fourstate'}
    if runtime_sha256 not in keys:
        raise ValueError('actual F/P route requires an exact qualified runtime')
    runtime = support[keys[runtime_sha256]]
    if runtime['sha256'] != runtime_sha256:
        raise ValueError('sealed runtime differs from the actual F/P route')
    runtime_path = checked(runtime)
    if type(manager).__name__ != 'RunManager':
        raise ValueError('caller must supply one qualified RunManager per grade')
    for name in ('run', 'run_process', 'cancel_owned'):
        method = getattr(manager, name, None)
        function = getattr(method, '__func__', None)
        if (getattr(method, '__self__', None) is not manager
                or function is not getattr(type(manager), name, None)
                or Path(function.__code__.co_filename).resolve() != runtime_path):
            raise ValueError('runtime method is not from the pinned shared manager')
    common.run = manager.run
    return runtime


def _cold_current_score(support, scorer_ref, check):
    if (support['current_gold_guard']['sha256'] != GOLD_SHA
            or support['current_gold_api']['sha256'] != GOLD_API_SHA
            or scorer_ref['sha256'] != SCORER_SHA):
        raise ValueError('exact current-gold provenance API and original1fc required')
    gold_path = checked(support['current_gold_guard'])
    api_path = checked(support['current_gold_api'])
    if gold_path != api_path.parent/'gold_production.py':
        raise ValueError('exact current-gold source sibling required')
    gold = load(support['current_gold_guard'], '_whole_pin_current_gold')
    previous = sys.modules.get('gold_production')
    try:
        sys.modules['gold_production'] = gold
        api = load(support['current_gold_api'], '_whole_pin_guarded_original_score')
    finally:
        if previous is None:
            sys.modules.pop('gold_production', None)
        else:
            sys.modules['gold_production'] = previous
    return api.scoring_api(scorer_ref, check)


WARM_DIGESTS = {'power_warm_guard': '2b6e83e4005f0162c2578c25816706f871d1a973cb6a13be0f413a4b16a29f21', 'power_warm_target_manifest': '46fdc29f1f6f887e72b56b64bcc5ed32c5b7f2654d4235997cf0946eed8c0fc2', 'power_validation_registry': '2e9619c7cfb30bf08d84209e2f0bc241f44c5bf1070c05c25aa27fbc6cc7fc1b', 'warm_entry_api': 'e04e41cf97cd0423eecb90649debd9a65ce88b30c805d79344e4375d9ed710f5', 'original_F_registry': '165b378a2d651648b847628b5d27e1cc61c69ce6f6b72cdbce78dd96342313e2'}

_SCORE_FACTORY_LOCK = threading.RLock()

def _current_score(support, scorer_ref, check):
    with _SCORE_FACTORY_LOCK:
        return _unlocked_current_score(support, scorer_ref, check)

def _unlocked_current_score(support, scorer_ref, check):
    _cold_current_score(support, scorer_ref, check)
    for key, digest in WARM_DIGESTS.items():
        if support[key]['sha256'] != digest:
            raise ValueError('exact original-F and real-warm P support required: '+key)
        checked(support[key])
    reader = load(support['native_case_validator'], '_warm_target_file_reader').Reader()
    factory = load(support['warm_entry_api'], '_warm_dual_registry_entry_api')
    gold = load(support['current_gold_guard'], '_warm_original_gold_producer_guard')
    previous = sys.modules.get('gold_production')
    try:
        sys.modules['gold_production'] = gold
        rebind = load(support['current_gold_api'], '_warm_original_numerical_rebind')
    finally:
        if previous is None:
            sys.modules.pop('gold_production', None)
        else:
            sys.modules['gold_production'] = previous
    return factory.entry_api(rebind, scorer_ref, check, reader,
        cold_registry_ref=support['original_F_registry'],warm_guard_ref=support['power_warm_guard'],
        warm_manifest_ref=support['power_warm_target_manifest'],power_registry_ref=support['power_validation_registry'])


def measure_case(config_path, intake_path, binding_path, case_record_path,
                 full_f_path, expected_case_ids, work, output, *, power_plan_path,
                 preflight_only=False, run_manager=None, reference=False):
    if type(reference) is not bool or type(preflight_only) is not bool:
        raise ValueError('explicit Boolean caller role required')
    if reference is not False:
        raise ValueError('Vortex accepts actual ordinary163 F only; controlled source portfolio is unavailable')
    config_path = Path(config_path).resolve(strict=True)
    cfg = json.loads(config_path.read_text())
    support = cfg['direct_netlist_runtime']
    expected_sources = {'power_core': CORE_SHA, 'functional_binding': BINDING_SHA,
        'native_case_validator': READER_SHA, 'bounded_runtime': BOUNDED_RUNTIME_SHA,
        'direct_ad': DIRECT_AD_SHA, 'scorer': SCORER_SHA,
        'common': '846b77bd434c12778640c1a4a222dde15e698a9726c0953176622b7c12d154f4'}
    if (cfg['sta_payload']['sha256'] != PAYLOAD_SHA
            or cfg['simulation_model']['sha256'] != '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
            or cfg['liberty']['sha256'] != '8d540a4d4cf6d09d27c87ad067857a9c0c2eeb023ab7a56e058cd3113db4e9b1'):
        raise ValueError('original qualified numerical payload/model/library required')
    for item in cfg['pinned_files']:
        checked(item)
    def pinned(item):
        return any(checked(ref) == checked(item) and ref['sha256'] == item['sha256']
                   for ref in cfg['pinned_files'] if ref['sha256'] == item['sha256'])
    if not pinned({'path':str(Path(__file__).resolve()), 'sha256':sha(__file__)}):
        raise ValueError('actual adapter absent from source-sealed configuration')
    if checked(cfg['native_power_adapter']) != Path(__file__).resolve():
        raise ValueError('native_power_adapter head differs from this actual source')
    for key, digest in expected_sources.items():
        if support[key]['sha256'] != digest:
            raise ValueError('wrong qualified direct source: ' + key)
    for item in support.values():
        if not pinned(item):
            raise ValueError('actual runtime support is absent from sealed configuration')
    timing = load(support['direct_ad'], '_whole_pin_direct_timing')
    core = load(support['power_core'], '_whole_pin_original_power_core')
    common = load(support['common'], '_whole_pin_original_process')
    validator = load(support['functional_binding'], '_whole_pin_original_binding')
    source_reader = load(support['native_case_validator'], '_whole_pin_source_case')
    accepted = timing.verify_intake(intake_path)
    for filename, field in [('netlist_intake.py','intake_engine_sha256'),
                            ('structural_verilog.py','grammar_sha256'),
                            ('dag_intake.py','dag_engine_sha256'),
                            ('source_census.py','source_census_engine_sha256')]:
        if field in accepted:
            sibling = Path(support['direct_ad']['path']).resolve().parent/filename
            if sha(sibling) != accepted[field] or not pinned({'path':str(sibling),'sha256':accepted[field]}):
                raise ValueError('actual accepted intake helper differs from sealed source')
    binding_path = Path(binding_path).resolve(strict=True)
    binding = json.loads(binding_path.read_text())
    if checked(binding['intake_receipt']) != Path(intake_path).resolve(strict=True):
        raise ValueError('F/P compilation is not this accepted submitted graph')
    with tempfile.TemporaryDirectory(prefix='chip-whole-pin-binding-') as temporary:
        rebound = Path(temporary)/'binding.json'
        validator.bind(intake_path, checked(binding['compiler_receipt']), rebound)
        if json.loads(rebound.read_text()) != binding:
            raise ValueError('actual same-model compilation binding does not reproduce')
    request = json.loads(Path(case_record_path).read_text())
    if request.get('format') != 'chip-native-case-source-request-v1':
        raise ValueError('source-bound whole-pin case request required')
    provenance = request['provenance']
    if checked(provenance['functional_binding']) != binding_path:
        raise ValueError('case source bound another actual candidate model')
    qualification = provenance['reference_source_qualification' if reference else 'full_functional']
    if checked(qualification) != Path(full_f_path).resolve(strict=True):
        raise ValueError('actual qualification path differs from explicit caller role')
    input_proof = source_reader.verify_native_case(request['native_execution_ref'], provenance)
    role = 'controlled_reference_baseline' if reference else 'fresh_submitted_candidate'
    if input_proof.get('compilation_role') != role:
        raise ValueError('controlled reference evidence cannot grade an ordinary candidate')
    registry = document(provenance['functional_registry'])
    if registry['expected_case_ids'] != expected_case_ids or len(expected_case_ids) != 163:
        raise ValueError('complete independent current163 functional denominator required')
    score = _current_score(support, support['scorer'], document(provenance['current_gold_guard']))
    plan = json.loads(Path(power_plan_path).read_text())
    planned_cases, _ = score.validate_power_plan(plan)
    score.validate_power_functional_plan(plan, registry, expected_case_ids, 'default')
    if (plan['cases'] != document(provenance['fixed_plan'])['cases']
            or plan['library_sha256'] != cfg['liberty']['sha256']
            or plan['constraints_sha256'] != score.canonical_sha256(cfg['constraints'])):
        raise ValueError('numeric plan changed source windows, library or operating constraints')
    cid = input_proof['functional_case_id']
    planned = planned_cases[cid]
    window = planned['window']
    source_window = input_proof['window_exact']
    if (planned['functional_case_id'] != cid
            or (window['start_tick'],window['end_tick']) !=
                (source_window['start_tick'],source_window['end_tick'])
            or Decimal(str(window['time_unit_s'])) != Decimal(str(source_window['time_unit_s']))):
        raise ValueError('actual source case/window differs from fixed numeric request')
    start, end, unit = window['start_tick'], window['end_tick'], Decimal(str(window['time_unit_s']))
    vcd, scope = checked(input_proof['vcd']), input_proof['scope']
    if preflight_only:
        return {'format':'chip-whole-pin-delay25-native-case-admission-v1','qualified':True,
            'numeric_power_executed':False,'compilation_role':role,'reference_only':reference,
            'hardware_graph_sha256':accepted['hardware_graph_sha256'],
            'initial_state_sha256':accepted['initial_state_sha256'],
            'functional_binding_sha256':sha(binding_path),
            'functional_model_sha256':binding['compiled_model']['sha256'],
            'whole_pin_input_binding':input_proof,'actual_runtime_source':support['bounded_runtime'],
            'fixed_window':window,'actual_vcd':input_proof['vcd'],
            'actual_case_record_sha256':sha(case_record_path),
            'fixed_power_plan_sha256':sha(power_plan_path),'checker_sha256':sha(__file__),
            'power_simulation_model_sha256':input_proof['power_model']['compiled_model']['sha256'],
            'power_initial_state':input_proof['power_initial_state']}
    install_run_manager(run_manager, support, common, runtime_sha256=BOUNDED_RUNTIME_SHA)
    work = Path(work).resolve()
    if work.exists():
        raise ValueError('fresh independent native analysis directory required')
    work.mkdir(parents=True)
    header = timing.generate_sta_header(config_path, accepted['artifacts']['hardware.json']['path'],
                                       accepted['artifacts']['physical.v']['path'], work/'header')
    core.sta_header = lambda config, netlist: Path(header['header_tcl']['path']).read_text()
    def launch(sta, script, root, stem, timeout):
        path = root/(stem+'.tcl');path.write_text(script)
        limits = dict(cfg['limits']);limits['timeout_sec'] = min(timeout, limits['timeout_sec'])
        common.run([sta, '-no_init', '-exit', str(path)], root, root/(stem+'.log'), limits)
        text = (root/(stem+'.log')).read_text(errors='replace')
        if re.search(r'(?m)^\s*(?:Error(?:\s+\d+|:)|POWER_ERROR:)', text):
            raise core.Unavailable('OpenSTA error; see original '+stem+'.log')
        return text
    core.run = launch
    start_ns, end_ns = (float(Decimal(value)*unit*Decimal('1e9')) for value in (start, end))
    manifest = {'format':'chip-power-test-manifest-v1','case_ids':[cid],
        'netlist_sha256':accepted['physical_netlist_sha256'],'vcd_sha256':sha(vcd),
        'scope':scope,'window_ns':[start_ns,end_ns],'window_exact':window,
        'testcase_manifest_sha256':sha(power_plan_path),'stimulus_sha256':planned['stimulus_sha256'],
        'simulation_model_sha256':cfg['simulation_model']['sha256'],
        'replay_driver_sha256':provenance['driver']['sha256'],'mapping_executed':False,
        'functional_binding_sha256':sha(binding_path),
        'compiled_simulation_model_sha256':input_proof['power_model']['compiled_model']['sha256'],
        'functional_simulation_model_sha256':binding['compiled_model']['sha256'],
        'whole_pin_input_binding':input_proof,'reference_only':reference,'compilation_role':role,
        'bounded_runtime_sha256':BOUNDED_RUNTIME_SHA,
        'initial_state_sha256':accepted['initial_state_sha256'],
        'power_simulation_model_sha256':input_proof['power_model']['compiled_model']['sha256'],
        'power_initial_state':input_proof['power_initial_state']}
    dump(work/'manifest.json',manifest)
    result = core.measure(SimpleNamespace(config=str(config_path), manifest=str(work/'manifest.json'),
            netlist=accepted['artifacts']['physical.v']['path'], vcd=str(vcd), scope=scope,
            start_ns=start_ns, end_ns=end_ns, work=str(work/'native'), output=str(output)))
    result.update(method='native-direct-submitted-netlist-own-vcd-consumed-activity-v1',
        mapping_executed=False,intake_result_sha256=sha(intake_path),
        fixed_power_plan_sha256=sha(power_plan_path),power_case_id=cid,functional_case_id=cid,
        hardware_graph_sha256=accepted['hardware_graph_sha256'],initial_state_sha256=accepted['initial_state_sha256'],
        functional_binding_sha256=sha(binding_path),full_functional_result_sha256=sha(full_f_path),
        actual_case_record_sha256=sha(case_record_path),fixed_cell_model_sha256=cfg['simulation_model']['sha256'],
        functional_model_sha256=binding['compiled_model']['sha256'],
        whole_pin_input_binding=input_proof,reference_only=reference,compilation_role=role,
        direct_power_adapter_sha256=sha(__file__),core_sha256=CORE_SHA,
        bounded_runtime_sha256=BOUNDED_RUNTIME_SHA,actual_runtime_source=support['bounded_runtime'],
        executed_header_sha256=header['header_tcl']['sha256'],
        power_simulation_model_sha256=input_proof['power_model']['compiled_model']['sha256'],
        power_initial_state=input_proof['power_initial_state'])
    result.pop('measurement_id',None)
    result['measurement_id'] = score.canonical_sha256(result)
    dump(output,result)
    return result


def verify_case(config_path,intake_path,binding_path,case_record_path,full_f_path,
                expected_case_ids,*,power_plan_path,reference=False):
    return measure_case(config_path,intake_path,binding_path,case_record_path,
        full_f_path,expected_case_ids,None,None,power_plan_path=power_plan_path,
        preflight_only=True,reference=reference)
