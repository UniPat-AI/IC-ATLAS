"""Private official-UDP power estimate and passive-observer compile binding."""
from pathlib import Path
import hashlib, importlib.util, json, re
import power_init

CATALOG_SHA = '760c3ddf96fdeabb6437554535259a5ff7b85c9ffe5b3c8a5b51981ad64671fd'
HELPER_SHA = 'f5f65c99740bef6400f9bce7e9e5de16cb8d918b6ee58ad1daff6cf1d988378f'
MODEL_SHA = '7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
FLAGS = ['-g2012', '-gno-specify', '-DTETRAMAX']
STARTUP_SHA = '914682a55962016b6eddb77eb98b528b4e68467fd0c6c95ed90752448bd14699'


def sha(p):
    with Path(p).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def ref(p):
    return {'path': str(Path(p).resolve(strict=True)), 'sha256': sha(p)}


def catalog(cells):
    path = Path(cells).with_name('model-contract.json')
    if (sha(path) != CATALOG_SHA or sha(power_init.__file__) != HELPER_SHA
            or sha(cells) != MODEL_SHA):
        raise ValueError('unqualified official model, UDP helper or catalog')
    return path


def read(r):
    if sha(r['path']) != r['sha256']:
        raise ValueError('power-view bound artifact changed')
    return json.loads(Path(r['path']).read_text())


def load(r, name):
    if sha(r['path']) != r['sha256']:
        raise ValueError('power-view helper changed')
    s = importlib.util.spec_from_file_location(name, r['path'])
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


def build(functional, cells, output, power_cells, receipt):
    return power_init.write(functional, cells, output, power_cells, receipt,
                            fill='0', catalog_path=catalog(cells))


def precision(r):
    p = Path(r['path'])
    if sha(p) != r['sha256']:
        raise ValueError('compiled power model changed')
    with p.open('rb') as stream:
        header = stream.read(4096)
    lines = re.findall(rb'^:vpi_time_precision[^\n]*$', header, re.M)
    match = re.fullmatch(rb':vpi_time_precision[ \t]+-[ \t]*(12|15);[ \t\r]*', lines[0]) if len(lines) == 1 else None
    if match is None:
        raise ValueError('one supported VVP precision required')
    return 1000 if match[1] == b'12' else 1


def projection(fref, pref, observer, renderer, scope, tb, binder):
    F, P = read(fref), read(pref)
    B, V = load(binder, '_power_binding_checker'), load(renderer, '_power_observer_renderer')
    B.check_step(F, 0)
    B.check_step(P, 0)
    if F['format'] != P['format'] or F['format'] != 'chip-direct-netlist-functional-compile-v1':
        raise ValueError('native compile format')
    if len(F['inputs']) != 3 or len(P['inputs']) != 5:
        raise ValueError('F source/model/TB and P view/model/TB/observer/UDP clones required')
    source, cells = F['inputs'][:2]
    view, clones, initial_receipt = P['power_view'], P['power_cells'], P['power_initial_state_receipt']
    for item in (view, clones, initial_receipt):
        if sha(item['path']) != item['sha256']:
            raise ValueError('derived UDP source or receipt changed')
    state = power_init.verify(source['path'], cells['path'], view['path'],
                             clones['path'], initial_receipt['path'], fill='0',
                             catalog_path=catalog(cells['path']))
    if state != P['power_initial_state']:
        raise ValueError('UDP estimate receipt differs from independent derivation')
    if F['argv'] != [F['argv'][0], *FLAGS, '-s', 'jpeg_ext_tb', '-o',
                     F['model']['argv_path'], *[x['argv_path'] for x in F['inputs']]]:
        raise ValueError('functional compilation differs from exact official profile')
    if F['inputs'][1] != P['inputs'][1]:
        raise ValueError('P changed original vendor model')
    if F['inputs'][2]['sha256_before'] != tb['sha256'] or sha(tb['path']) != tb['sha256']:
        raise ValueError('original testbench mismatch')
    if P['power_startup_helper']['sha256']!=STARTUP_SHA or P['power_startup']['transform']!=P['power_startup_helper']:
        raise ValueError('P startup helper differs from fixed transform')
    startup=load(P['power_startup_helper'],'_jpeg_power_startup_projection')
    startup.verify(Path(tb['path']).read_text(),P['power_startup_testbench']['path'],P['power_startup'])
    for compiled, expected in [(P['inputs'][0], view), (P['inputs'][2],P['power_startup_testbench']), (P['inputs'][3], observer), (P['inputs'][4], clones)]:
        if compiled != {'path': expected['path'], 'argv_path': expected['path'],
                        'sha256_before': expected['sha256'], 'sha256_after': expected['sha256']}:
            raise ValueError('P did not compile exact derived view, observer and UDP clones')
    t = precision(F['model'])
    if precision(P['model']) != t or Path(observer['path']).read_bytes() != V.source(scope, t).encode():
        raise ValueError('power observer changes timing')
    for key in ('cwd', 'tools', 'runtime_dependencies', 'compiler_uid'):
        if F[key] != P[key]:
            raise ValueError('power compilation changes ' + key)
    fa, pa = list(F['argv']), list(P['argv'])
    for extra in (observer['path'], clones['path']):
        if pa.count(extra) != 1:
            raise ValueError('one exact extra observer/UDP-clone source required')
        pa.remove(extra)
    roots = [i for i in range(len(pa)-1) if pa[i:i+2] == ['-s', 'chip_own_wave_observer']]
    if len(roots) != 1:
        raise ValueError('one observer root required')
    del pa[roots[0]:roots[0]+2]
    if pa.count(view['path']) != 1:
        raise ValueError('one derived P view required')
    pa[pa.index(view['path'])] = source['argv_path']
    if pa.count(P['power_startup_testbench']['path'])!=1:
        raise ValueError('one independently derived P startup testbench required')
    pa[pa.index(P['power_startup_testbench']['path'])]=F['inputs'][2]['argv_path']
    for argv in (fa, pa):
        if argv.count('-o') != 1:
            raise ValueError('one compile output required')
        argv[argv.index('-o')+1] = '<model>'
    if fa != pa:
        raise ValueError('P compile differs beyond view, clone source, observer/root and output')
    return {'format': 'chip-native-power-view-observer-projection-v1', 'qualified': True,
            'compilation_relation': 'official_udp_initial_estimate_and_observer_second_compilation',
            'actual_global_precision_fs': t, 'functional_global_precision_fs': t,
            'power_global_precision_fs': t, 'functional_compilation': fref,
            'power_compilation': pref, 'power_view': view, 'power_cells': clones,
            'power_initial_state_receipt': initial_receipt, 'power_initial_state': state,
            'source_testbench': tb, 'observer': observer, 'scope': scope,
            'power_startup':P['power_startup'],'power_startup_testbench':P['power_startup_testbench'],
            'same_functional_physical_graph': True}


def binding_document(F, fbinding, P, pref, proof):
    return {**F, 'format': 'chip-power-view-binding-v1', 'functional_origin': fbinding,
            'compiler_receipt': pref, 'compiled_model': P['model'], 'power_view': P['power_view'],
            'power_cells': P['power_cells'], 'power_initial_state_receipt': P['power_initial_state_receipt'],
            'power_initial_state': P['power_initial_state'], 'power_projection': proof,
            'power_startup':P['power_startup'],'power_startup_testbench':P['power_startup_testbench']}


def bind(fbinding, pref, observer, renderer, scope, tb, binder, output):
    F, P = read(fbinding), read(pref)
    proof = projection(F['compiler_receipt'], pref, observer, renderer, scope, tb, binder)
    result = binding_document(F, fbinding, P, pref, proof)
    Path(output).write_text(json.dumps(result, indent=2, sort_keys=True)+'\n')
    return result


def verify(binding, fbinding, pref, observer, renderer, scope, tb, binder):
    F, P = read(fbinding), read(pref)
    proof = projection(F['compiler_receipt'], pref, observer, renderer, scope, tb, binder)
    if read(binding) != binding_document(F, fbinding, P, pref, proof):
        raise ValueError('power binding differs from independent official UDP derivation')
    return proof
