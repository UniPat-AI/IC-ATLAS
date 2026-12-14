"""Actual F/P compile binding for immutable official cells and private UDP clones.

The same accepted graph, original cells, flags, testbench, tools, UID, plugin and
events are retained. Only the P view, one extra derived clone source and output
model path differ. No original F receipt is rewritten.
"""
import hashlib
import importlib.util
import json
from pathlib import Path

FORMAT='chip-official-udp-power-only-initialization-binding-v1'
RULE='chip-power-only-official-udp-initial-state-estimate-v1'
RULE_SHA='0941a2a38ce7291ab1aea2225940ae279657210633ccacb474e59e743df3a8a8'
CATALOG=Path(__file__).resolve().parents[1]/'official_cells/catalog.json'
CATALOG_SHA='280397568aff554bda74050d920d7621347bfb5b5b3056d0910d67bce00cfdfe'
MODEL_SHA='7b80af03f2ed72d40f014b836b13526aff3f64105415587c74f2260588b74363'
FLAGS=['-g2012','-gno-specify','-DTETRAMAX']
RECEIPT_KEYS=('format','rule','fill','seed','functional_view_sha256','power_view_sha256','official_model_sha256',
    'power_cells_sha256','private_catalog_sha256','helper_sha256','functional_profile','determinized_state_instances',
    'udp_initial_values','determinized_via_INIT_Q','notifier_assignments','external_storage_determinized_bits')


class PowerUnavailable(RuntimeError):
    """Completed P replay/activity cannot supply a comparable measurement."""


def sha(path):
    with Path(path).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()


def ref(path):
    path=Path(path).resolve(strict=True);return dict(path=str(path),sha256=sha(path))


def require(value,why):
    if not value:raise ValueError(why)


def checked(item):
    require(type(item)is dict and isinstance(item.get('path'),str),'missing trusted artifact')
    path=Path(item['path']).resolve(strict=True)
    require(sha(path)==item.get('sha256'),'trusted artifact changed: '+str(path));return path


def document(item):
    value=json.loads(checked(item).read_text());require(type(value)is dict,'trusted document required');return value


def rule_module(item):
    require(item['sha256']==RULE_SHA,'unsupported official UDP initialization helper')
    spec=importlib.util.spec_from_file_location('_official_P_rule',checked(item));module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    require(module.RULE==RULE,'official P rule identity differs');return module


def derive(rule_ref,intake_path,cell_model,*,fill='0',seed=0):
    intake=json.loads(Path(intake_path).read_text())
    require(intake.get('status')=='accepted'and intake.get('mapping_executed')is False,'accepted structural F view required')
    fview=intake['artifacts']['functional.v'];checked(fview)
    require(fview['sha256']==intake['functional_netlist_sha256']and sha(cell_model)==MODEL_SHA,'accepted F/official model differs')
    require(sha(CATALOG)==CATALOG_SHA,'official private catalog differs')
    view,clones,receipt=rule_module(rule_ref).derive(checked(fview),cell_model,fill=fill,seed=seed,catalog_path=CATALOG)
    require(receipt['rule']==RULE and receipt['fill']==fill and receipt['seed']==(seed if fill=='random'else None)
        and receipt['scoring_rule_view']is(fill=='0')and receipt['functional_view_sha256']==fview['sha256']
        and receipt['power_view_sha256']==hashlib.sha256(view).hexdigest()
        and receipt['official_model_sha256']==MODEL_SHA and receipt['power_cells_sha256']==hashlib.sha256(clones).hexdigest()
        and receipt['private_catalog_sha256']==CATALOG_SHA and receipt['helper_sha256']==RULE_SHA
        and receipt['udp_initial_values']==receipt['determinized_state_instances']
        and receipt['notifier_assignments']==receipt['determinized_via_INIT_Q']==receipt['external_storage_determinized_bits']==0,
        'official P view/clone/state plan differs')
    return fview,view,clones,receipt


def summary(receipt,reused):
    value={key:receipt[key]for key in RECEIPT_KEYS};value['reused_functional_compilation']=reused;return value


def build_view(rule_ref,intake_path,cell_model,work,*,fill='0',seed=0):
    fview,view,clones,receipt=derive(rule_ref,intake_path,cell_model,fill=fill,seed=seed)
    work=Path(work);work.mkdir(parents=True,exist_ok=False);work.chmod(0o755)
    vp,cp,sp=work/'power-functional.v',work/'power-cells.v',work/'power-init.json'
    vp.write_bytes(view);cp.write_bytes(clones);sp.write_text(json.dumps(receipt,sort_keys=True,indent=2)+'\n')
    for p in [vp,cp,sp]:p.chmod(0o444)
    return dict(functional_view=fview,view=ref(vp),power_cells=ref(cp),state=ref(sp),receipt=receipt,noop=receipt['udp_initial_values']==0)


def compile_model(driver,functional_netlist,cell_model,clone_model,interface,work,*,compiler,vvp,plugin,cycle_runtime,
                  timeout=180,uid=None,output_fields=None):
    """Fresh four-input P producer; no post-hoc amendment of any F receipt."""
    driver.schema(interface);base=driver.runtime(cycle_runtime);work=Path(work).resolve();work.mkdir(parents=True,exist_ok=False)
    if uid is not None:base.os.chown(work,uid,uid)
    tb=work/'event-tb.sv';tb.write_text(driver.testbench(interface,output_fields));tb.chmod(0o644)
    sources=[Path(functional_netlist).resolve(),Path(cell_model).resolve(),tb,Path(clone_model).resolve()]
    before={str(p):base.sha(p)for p in sources};require(before[str(sources[1])]==MODEL_SHA,'original official model is not unchanged')
    compiler,vvp=Path(compiler).resolve(),Path(vvp).resolve();output=work/'submitted.vvp'
    argv=[str(compiler),*FLAGS,'-s','cp_netlist_events','-o',str(output),*map(str,sources)]
    require(base.sha(plugin['path'])==plugin['sha256'],'named-settle plugin changed')
    receipt=base.run_process(argv,work,timeout,uid=uid,stem='functional-compile')
    receipt.update(format='chip-direct-netlist-functional-compile-v1',
        inputs=[dict(path=str(p),argv_path=str(p),sha256_before=before[str(p)],sha256_after=base.sha(p))for p in sources],
        tools=[dict(path=str(p),sha256=base.sha(p))for p in [compiler,vvp]],
        inputs_unchanged=all(base.sha(p)==before[str(p)]for p in sources),runtime_dependencies=[dict(plugin)],
        official_P_compile_adapter=ref(__file__))
    if output.is_file():receipt['model']=dict(path=str(output),argv_path=str(output),sha256=base.sha(output))
    base.dump(work/'functional-compile-receipt.json',receipt)
    if receipt['exit_code']or receipt['timed_out']or not receipt['inputs_unchanged']or'model'not in receipt:
        raise RuntimeError('official P compiler failed; original receipt retained')
    profile=dict(format='chip-direct-netlist-event-model-v1',interface=interface,input_port_order=list(interface['inputs']),
        output_port_order=list(interface['outputs']),output_fields=driver.fields_for(interface,output_fields),model=receipt['model'],
        vvp=receipt['tools'][1],plugin=dict(plugin),cycle_runtime=cycle_runtime,
        compile_receipt=ref(work/'functional-compile-receipt.json'),scope='cp_netlist_events/dut_inst',
        first_input_policy=driver.FIRST_POLICY,producer_source_sha256=base.sha(driver.__file__),lifecycle_runtime=driver.lifecycle_ref(),
        storage_policy='Private official UDP initial estimate before exact real reset/write/warm-up; original official model unchanged',
        official_P_compile_adapter=ref(__file__))
    base.dump(work/'model-profile.json',profile);return profile


def _compile_relation(binder,f_binding,power_receipt,view,clones):
    original=document(f_binding['compiler_receipt'])
    fs=[binder.check_step(s,i)for i,s in enumerate(original.get('steps',[original]))]
    ps=[binder.check_step(s,i)for i,s in enumerate(power_receipt.get('steps',[power_receipt]))]
    require(len(fs)==len(ps)==1,'one actual F/P compilation each required');f,p=fs[0],ps[0]
    fi=[s['sha256']for s in f['inputs']];pi=[s['sha256']for s in p['inputs']]
    require(len(fi)==3 and len(pi)==4 and fi[0]==f_binding['functional_simulation']['sha256']and pi[0]==view['sha256']
        and fi[1:]==pi[1:3]and pi[1]==MODEL_SHA and pi[3]==clones['sha256'],
        'P requires exact P view, unchanged official source, same F TB and one derived clone source')
    require(Path(p['inputs'][0]['path'])==checked(view)and Path(p['inputs'][3]['path'])==checked(clones),'P source path differs')
    require(p['tools']==f['tools']and p['runtime_dependencies']==f['runtime_dependencies']and p['compiler_uid']==f['compiler_uid'],
        'F/P tools/runtime/UID differ')
    fa,pa=f['argv'],p['argv'];require(fa[:fa.index('-o')]==pa[:pa.index('-o')]and fa[1:4]==FLAGS,'F/P roots or functional options differ')
    require(pa[pa.index('-o')+2:]==[r['argv_path']for r in p['inputs']]
        and fa[fa.index('-o')+2:]==[r['argv_path']for r in f['inputs']], 'F/P ordered source argv differs')
    require(power_receipt.get('official_P_compile_adapter')==ref(__file__),'P producer identity differs')
    return p


def write_binding(*,intake_path,functional_binding_path,rule_ref,cell_model,view,power_cells,state,
                  compile_receipt_path,profile_path,binder,output,fill='0',seed=0):
    fref=ref(functional_binding_path);fb=document(fref)
    fview,expected,clones,receipt=derive(rule_ref,intake_path,cell_model,fill=fill,seed=seed)
    require(receipt['udp_initial_values']>0 and checked(view).read_bytes()==expected and checked(power_cells).read_bytes()==clones
        and document(state)==receipt,'staged official P view/clone/state differs')
    require(fb['format']=='chip-submitted-netlist-functional-binding-v1'and fb['mapping_executed']is False
        and checked(fb['intake_receipt'])==Path(intake_path).resolve()and fb['functional_simulation']['sha256']==fview['sha256'],'F binding differs')
    cr=ref(compile_receipt_path);compile_receipt=document(cr);_compile_relation(binder,fb,compile_receipt,view,power_cells)
    profile_ref=ref(profile_path);profile=document(profile_ref)
    require(profile['model']==compile_receipt['model']and profile['compile_receipt']==cr,'P profile differs')
    doc=dict(format=FORMAT,rule=RULE,fill=fill,seed=seed if fill=='random'else None,mapping_executed=False,
        intake_receipt=ref(intake_path),functional_binding=fref,
        **{k:fb[k]for k in ['functional_simulation','hardware_graph','physical_netlist','initial_state','library_sha256','fixed_cell_model_sha256']},
        rule_module=dict(rule_ref),power_view=dict(view),power_cells=dict(power_cells),power_initial_state=dict(state),
        compiler_receipt=cr,compiled_model=compile_receipt['model'],model_profile=profile_ref,reused_functional_compilation=False,
        scope='P only: official UDP clones initialize scalar state before unchanged real reset/write/warm-up; no F/probe/gold or official source edits')
    with Path(output).open('x')as stream:stream.write(json.dumps(doc,sort_keys=True,indent=2)+'\n')
    return ref(output),doc


def verify(power_binding_ref,*,intake_path,functional_binding_ref,rule_ref,cell_model,binder,fill='0',seed=0):
    fview,view,clones,expected=derive(rule_ref,intake_path,cell_model,fill=fill,seed=seed);fb=document(functional_binding_ref)
    require(fb['functional_simulation']['sha256']==fview['sha256'],'F view differs')
    if power_binding_ref==functional_binding_ref:
        require(expected['udp_initial_values']==0 and view==checked(fview).read_bytes()and not clones,'F compilation reuse requires an actual no-op')
        return fb,None,summary(expected,True)
    doc=document(power_binding_ref)
    require(doc.get('format')==FORMAT and doc.get('rule')==RULE and doc.get('fill')==fill and doc.get('seed')==(seed if fill=='random'else None)
        and doc.get('mapping_executed')is False and doc.get('reused_functional_compilation')is False
        and doc.get('functional_binding')==functional_binding_ref and checked(doc['intake_receipt'])==Path(intake_path).resolve()
        and doc['rule_module']==rule_ref,'official P binding differs')
    for key in ['functional_simulation','hardware_graph','physical_netlist','initial_state','library_sha256','fixed_cell_model_sha256']:
        require(doc[key]==fb[key],'P graph or F identity differs: '+key)
    require(expected['udp_initial_values']>0 and checked(doc['power_view']).read_bytes()==view
        and checked(doc['power_cells']).read_bytes()==clones and document(doc['power_initial_state'])==expected,'official P derivation does not reproduce')
    # Invoke the frozen shared reader as well as reconstructing the complete bytes.
    rule_module(rule_ref).verify(checked(fview),cell_model,checked(doc['power_view']),checked(doc['power_cells']),checked(doc['power_initial_state']),
        fill=fill,seed=seed,catalog_path=CATALOG)
    receipt=document(doc['compiler_receipt']);_compile_relation(binder,fb,receipt,doc['power_view'],doc['power_cells'])
    require(doc['compiled_model']==receipt['model'],'P model output differs')
    profile=document(doc['model_profile']);require(profile['model']==receipt['model']and profile['compile_receipt']==doc['compiler_receipt'],'P profile differs')
    return doc,doc['model_profile'],summary(expected,False)
