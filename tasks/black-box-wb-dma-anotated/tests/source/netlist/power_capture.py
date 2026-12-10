"""Bind a separate measurement-only native-state estimate to unchanged F.

The fixed native cell model, physical graph, functional view, probe and gold
are never edited. The pinned helper/catalog derives a separate P view before
the original real reset/input warm-up. The actual three-input compilation and
all full-case comparisons remain independently bound and reverified.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

FORMAT = 'chip-power-only-init-view-binding-v1'
RULE = 'chip-power-only-official-udp-initial-state-estimate-v1'
RULE_SHA = 'f5f65c99740bef6400f9bce7e9e5de16cb8d918b6ee58ad1daff6cf1d988378f'
CATALOG = Path(__file__).with_name('power-state-catalog.json')
RECEIPT_KEYS = ('format','rule','fill','seed','scoring_rule_view',
                'functional_view_sha256','power_view_sha256','official_model_sha256',
                'power_cells_sha256','private_catalog_sha256','helper_sha256',
                'functional_profile','determinized_state_instances','udp_initial_values',
                'determinized_via_INIT_Q','notifier_assignments',
                'external_storage_determinized_bits','random_key','scope')


class PowerUnavailable(RuntimeError):
    """The power-only view cannot supply a valid measurement for this submission.

    Callers keep F and emit no final reward; this is not an infrastructure error."""


def sha(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1 << 20), b''):
            digest.update(block)
    return digest.hexdigest()


def ref(path):
    path = Path(path).resolve(strict=True)
    return {'path': str(path), 'sha256': sha(path)}


def require(value, message):
    if not value:
        raise ValueError(message)


def checked(item):
    require(type(item) is dict and isinstance(item.get('path'), str), 'missing trusted artifact')
    path = Path(item['path']).resolve(strict=True)
    require(sha(path) == item.get('sha256'), 'trusted power-view artifact changed: ' + str(path))
    return path


def document(item):
    value = json.loads(checked(item).read_text())
    require(type(value) is dict, 'trusted document must be an object')
    return value


def rule_module(rule_ref):
    require(rule_ref.get('sha256') == RULE_SHA, 'unsupported power initial-state rule module')
    spec = importlib.util.spec_from_file_location('_power_only_init_rule', checked(rule_ref))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    require(module.RULE == RULE, 'power initial-state rule identity differs')
    return module


def derive(rule_ref, intake_path, cell_model):
    """Return (F view ref, power view bytes, receipt) for the accepted intake (fill 0)."""
    intake = json.loads(Path(intake_path).read_text())
    require(intake.get('status') == 'accepted' and intake.get('mapping_executed') is False,
            'accepted unchanged netlist graph required')
    fview = intake['artifacts']['functional.v']
    checked(fview)
    require(fview['sha256'] == intake.get('functional_netlist_sha256'),
            'accepted functional view identity differs from its intake summary')
    rule = rule_module(rule_ref)
    view, clones, receipt = rule.derive(fview['path'], cell_model, fill='0',catalog_path=CATALOG)
    require(receipt.get('rule') == RULE and receipt.get('scoring_rule_view') is True
            and receipt.get('fill') == '0' and receipt.get('functional_view_sha256') == fview['sha256']
            and receipt.get('power_view_sha256') == hashlib.sha256(view).hexdigest()
            and receipt.get('official_model_sha256') == sha(cell_model)
            and receipt.get('power_cells_sha256') == hashlib.sha256(clones).hexdigest()
            and receipt.get('private_catalog_sha256') == sha(CATALOG)
            and receipt.get('helper_sha256') == RULE_SHA
            and receipt.get('determinized_via_INIT_Q') == 0
            and receipt.get('external_storage_determinized_bits') == 0
            and type(receipt.get('determinized_state_instances')) is int
            and receipt['determinized_state_instances'] >= 0
            and receipt.get('udp_initial_values') == receipt['determinized_state_instances']
            and receipt.get('notifier_assignments') == 0
            and all(c.get('inverse_exact') is True for c in receipt.get('clones',[]))
            and len(receipt.get('state_plan',[])) == receipt['determinized_state_instances'],
            'power view receipt differs from the public rule')
    return fview, view, clones, receipt


def summary(receipt, reused):
    value = {key: receipt[key] for key in RECEIPT_KEYS}
    value['clone_inverse_audit_sha256']=hashlib.sha256(json.dumps(receipt['clones'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    value['state_plan_sha256']=hashlib.sha256(json.dumps(receipt['state_plan'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    value['reused_functional_compilation'] = reused
    return value


def build_view(rule_ref, intake_path, cell_model, work):
    """Write the power view and its receipt under work (fresh)."""
    fview, view, clones, receipt = derive(rule_ref, intake_path, cell_model)
    work = Path(work)
    work.mkdir(parents=True, exist_ok=False)
    work.chmod(0o755)
    view_path, state_path = work / 'power-functional.v', work / 'power-init.json'
    clone_path=work/'power-cells.v';clone_path.write_bytes(clones);clone_path.chmod(0o444)
    view_path.write_bytes(view)
    state_path.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    view_path.chmod(0o444)
    state_path.chmod(0o444)
    return {'functional_view': fview, 'view': ref(view_path), 'state': ref(state_path),
            'power_cells':ref(clone_path), 'receipt': receipt, 'noop': receipt['determinized_state_instances'] == 0}


def _compile_relation(binder, f_binding, power_receipt, view_ref, cells_sha, clone_ref):
    """The power compilation is the F compilation with only the netlist view replaced."""
    f_steps = [binder.check_step(step, i) for i, step in
               enumerate(document(f_binding['compiler_receipt']).get('steps', [document(f_binding['compiler_receipt'])]))]
    p_steps = [binder.check_step(step, i) for i, step in enumerate(power_receipt.get('steps', [power_receipt]))]
    require(len(f_steps) == len(p_steps) == 1, 'single-step official cycle compilation required')
    f_step, p_step = f_steps[0], p_steps[0]
    f_view = f_binding['functional_simulation']['sha256']
    f_inputs = [item['sha256'] for item in f_step['inputs']]
    p_inputs = [item['sha256'] for item in p_step['inputs']]
    require(len(f_inputs) == 3 and len(p_inputs) == 4 and f_inputs[0] == f_view and p_inputs[0] == view_ref['sha256']
            and f_inputs[1:] == p_inputs[1:3] and cells_sha in p_inputs[1:3] and f_view not in p_inputs
            and p_inputs[3] == clone_ref['sha256']
            and Path(p_step['inputs'][3]['path']).resolve() == checked(clone_ref),
            'P compilation must consume exact P view, unchanged official cells, F TB, and one verified clone source')
    require(Path(p_step['inputs'][0]['path']) == Path(view_ref['path']).resolve(),
            'power compilation consumed another power view file')
    require(p_step['tools'] == f_step['tools'] and p_step['runtime_dependencies'] == f_step['runtime_dependencies']
            and p_step['compiler_uid'] == f_step['compiler_uid'],
            'power compilation used other tools, runtime or compiler identity')
    fa, pa = f_step['argv'], p_step['argv']
    require(fa[1:fa.index('-o')]==['-g2012','-gno-specify','-DTETRAMAX','-s','cp_netlist_tb'], 'original official functional profile required')
    require(len(pa) == len(fa)+1 and fa[:fa.index('-o')] == pa[:pa.index('-o')],
            'power compilation options differ from the F compilation')
    require(pa[pa.index('-o') + 2:] == [item['argv_path'] for item in p_step['inputs']]
            and fa[fa.index('-o') + 2:] == [item['argv_path'] for item in f_step['inputs']],
            'power compilation source order differs')
    return p_step


def write_binding(*, intake_path, functional_binding_path, rule_ref, cell_model, view, state, power_cells,
                  compile_receipt_path, profile_path, binder, output):
    """Write the power binding of a separate (non-no-op) power compilation."""
    f_binding_ref = ref(functional_binding_path)
    f_binding = document(f_binding_ref)
    fview, expected_view, expected_clones, expected_receipt = derive(rule_ref, intake_path, cell_model)
    require(expected_receipt['determinized_state_instances'] > 0, 'no-op rule must reuse the F binding')
    require(checked(view).read_bytes() == expected_view and document(state) == expected_receipt
            and checked(power_cells).read_bytes() == expected_clones,
            'staged power view differs from the public rule derivation')
    require(f_binding.get('format') == 'chip-submitted-netlist-functional-binding-v1'
            and f_binding.get('mapping_executed') is False
            and checked(f_binding['intake_receipt']) == Path(intake_path).resolve()
            and f_binding['functional_simulation']['sha256'] == fview['sha256'],
            'F binding belongs to another accepted view')
    receipt_ref = ref(compile_receipt_path)
    receipt = document(receipt_ref)
    require(receipt.get('format') == 'chip-direct-netlist-functional-compile-v1' and 'model' in receipt,
            'actual power compilation receipt required')
    _compile_relation(binder, f_binding, receipt, view, f_binding['fixed_cell_model_sha256'], power_cells)
    model = {'path': str(checked(receipt['model'])), 'sha256': receipt['model']['sha256'],
             'argv_path': receipt['model']['argv_path']}
    profile_ref = ref(profile_path)
    profile = document(profile_ref)
    require(profile.get('model') == receipt['model']
            and profile.get('compile_receipt') == receipt_ref,
            'power model profile is not this compilation')
    doc = {'format': FORMAT, 'rule': RULE, 'mapping_executed': False,
           'intake_receipt': ref(intake_path), 'functional_binding': f_binding_ref,
           'functional_simulation': f_binding['functional_simulation'],
           'hardware_graph': f_binding['hardware_graph'], 'physical_netlist': f_binding['physical_netlist'],
           'initial_state': f_binding['initial_state'], 'library_sha256': f_binding['library_sha256'],
           'fixed_cell_model_sha256': f_binding['fixed_cell_model_sha256'],
           'rule_module': dict(rule_ref), 'power_view': dict(view), 'power_initial_state': dict(state),
           'private_catalog':ref(CATALOG),'private_power_cells':dict(power_cells),
           'compiler_receipt': receipt_ref, 'compiled_model': model, 'model_profile': profile_ref,
           'reused_functional_compilation': False,
           'scope': 'Measurement only: separately compiled native-state estimate of unchanged F, followed by actual reset/input warm-up.'}
    output = Path(output)
    with output.open('x') as stream:
        stream.write(json.dumps(doc, indent=2, sort_keys=True, allow_nan=False) + '\n')
    return ref(output), doc


def verify(power_binding_ref, *, intake_path, functional_binding_ref, rule_ref, cell_model, binder):
    """Return (binding document used by the power execution, power profile ref or None, receipt summary)."""
    fview, expected_view, expected_clones, expected_receipt = derive(rule_ref, intake_path, cell_model)
    f_binding = document(functional_binding_ref)
    require(f_binding['functional_simulation']['sha256'] == fview['sha256'],
            'F binding belongs to another accepted view')
    if (Path(power_binding_ref['path']).resolve() == Path(functional_binding_ref['path']).resolve()
            and power_binding_ref['sha256'] == functional_binding_ref['sha256']):
        require(expected_receipt['determinized_state_instances'] == 0
                and expected_view == checked(fview).read_bytes(),
                'F compilation may be reused only when the rule changes nothing')
        return f_binding, None, summary(expected_receipt, True)
    doc = document(power_binding_ref)
    require(doc.get('format') == FORMAT and doc.get('rule') == RULE and doc.get('mapping_executed') is False
            and doc.get('reused_functional_compilation') is False
            and doc.get('functional_binding') == functional_binding_ref
            and checked(doc['intake_receipt']) == Path(intake_path).resolve()
            and doc.get('rule_module') == rule_ref,
            'power binding belongs to another accepted F compilation or rule')
    require(doc.get('private_catalog')==ref(CATALOG),'power binding uses another native private catalog')
    for key in ('functional_simulation', 'hardware_graph', 'physical_netlist', 'initial_state',
                'library_sha256', 'fixed_cell_model_sha256'):
        require(doc.get(key) == f_binding.get(key), 'power binding changed the accepted graph: ' + key)
    require(expected_receipt['determinized_state_instances'] > 0,
            'a no-op rule must reuse the F compilation')
    require(checked(doc['power_view']).read_bytes() == expected_view
            and document(doc['power_initial_state']) == expected_receipt
            and checked(doc['private_power_cells']).read_bytes() == expected_clones,
            'power view is not the public x->0 determinization of the accepted F view')
    receipt = document(doc['compiler_receipt'])
    _compile_relation(binder, f_binding, receipt, doc['power_view'], f_binding['fixed_cell_model_sha256'], doc['private_power_cells'])
    require(doc['compiled_model']['sha256'] == receipt['model']['sha256']
            and Path(doc['compiled_model']['path']).resolve() == checked(receipt['model'])
            and doc['compiled_model']['argv_path'] == receipt['model']['argv_path'],
            'power binding model is not the power compilation output')
    profile = document(doc['model_profile'])
    require(profile.get('model') == receipt['model'] and profile.get('compile_receipt') == doc['compiler_receipt'],
            'power model profile is not this compilation')
    return doc, doc['model_profile'], summary(expected_receipt, False)
