"""Strict reader for two actual native compilations differing only by observer.

This proves a compilation-source projection, not general simulator equivalence.
The exact observer renderer requires separate actual passivity qualification.
Original full-F and own-P case comparisons retain independent actual models.
"""
import hashlib
import importlib.util
import json
import re
from pathlib import Path

BINDING_SHA='be2653654cdb09b6e62d0025c6b2b45804a18efc42176dbdd328428aba13d08f'
RENDERER_SHA='ecddcad646fb58fb4e67dec43f4d275f5237206cdc0ccbb9754e5c6bf8140a2e'

def sha(path):
 h=hashlib.sha256()
 with Path(path).open('rb')as f:
  for block in iter(lambda:f.read(1048576),b''):h.update(block)
 return h.hexdigest()

def checked(ref):
 p=Path(ref['path']).resolve(strict=True)
 if sha(p)!=ref['sha256']:raise ValueError('changed original compilation/projection input')
 return p

def doc(ref):return json.loads(checked(ref).read_text())
def load(ref,name):
 p=checked(ref);s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def vvp_precision_fs(model_ref):
    model=checked(model_ref)
    with model.open('rb')as stream:header=stream.read(4096)
    lines=re.findall(rb'^:vpi_time_precision[^\n]*$',header,re.M)
    match=re.fullmatch(rb':vpi_time_precision[ \t]+-[ \t]*(12|15);[ \t\r]*',lines[0]) if len(lines)==1 else None
    if match is None:
        raise ValueError('one actual native VVP precision exactly1fs or1ps required')
    return 1 if match[1]==b'15' else 1000


def _normalized_argv(step,*,observer=None,power_cells=None):
 argv=list(step['argv'])
 if observer is not None:
  observed_path=checked(observer);matches=[]
  for i,item in enumerate(argv[1:],1):
   p=Path(item)
   if not p.is_absolute():p=Path(step['cwd'])/p
   try:same=p.resolve()==observed_path
   except (OSError,RuntimeError):same=False
   if same:matches.append(i)
  if len(matches)!=1:raise ValueError('exactly one extra passive observer source required')
  del argv[matches[0]]
  pairs=[i for i in range(len(argv)-1)if argv[i:i+2]==['-s','chip_own_wave_observer']]
  if len(pairs)!=1:raise ValueError('exactly one extra passive observer root required')
  del argv[pairs[0]:pairs[0]+2]
 if power_cells is not None:
  clone_path=checked(power_cells);matches=[]
  for i,item in enumerate(argv[1:],1):
   p=Path(item)
   if not p.is_absolute():p=Path(step['cwd'])/p
   if p.resolve()==clone_path:matches.append(i)
  if len(matches)!=1:raise ValueError('exactly one derived private UDP clone source required')
  del argv[matches[0]]
 locations=[i for i,x in enumerate(argv)if x=='-o']
 if len(locations)!=1 or locations[0]+1>=len(argv):raise ValueError('one actual compiler output required')
 argv[locations[0]+1]='<actual separately bound compiler output>'
 return argv

def verify_compile_projection(f_compile_ref,p_compile_ref,observer_ref,renderer_ref,
                              scope,original_tb_ref,binding_validator_ref):
 if renderer_ref['sha256']!=RENDERER_SHA or binding_validator_ref['sha256']!=BINDING_SHA:raise ValueError('unqualified projection renderer/compile validator')
 renderer=load(renderer_ref,'_chip_passive_wave_renderer');validator=load(binding_validator_ref,'_chip_projection_compile_validator')
 F=doc(f_compile_ref);P=doc(p_compile_ref)
 precision_fs=vvp_precision_fs(F['model'])
 if vvp_precision_fs(P['model'])!=precision_fs:raise ValueError('observer compilation changed global simulator precision/default timeformat')
 if checked(observer_ref).read_bytes()!=renderer.source(scope,precision_fs).encode():raise ValueError('extra source is not exact precision-preserving passive observer')
 if 'steps'in F or 'steps'in P:raise ValueError('first native observer projection supports single actual Icarus compilation only')
 for step in [F,P]:
  if step.get('format')!='chip-direct-netlist-functional-compile-v1':raise ValueError('actual native compile format required')
  validator.check_step(step,0)
  model_path=checked(step['model']);outs=[i for i,x in enumerate(step['argv'])if x=='-o']
  if len(outs)!=1 or step['argv'][outs[0]+1]!=step['model'].get('argv_path'):raise ValueError('compiled model is not actual output argument')
  validator.argument_artifact(step['argv'],step['cwd'],step['model']['argv_path'],{'path':str(model_path)},'observer compiled output')
 if F['cwd']!=P['cwd']:raise ValueError('observer compile must preserve original compiler cwd')
 if F['argv'][0]!=P['argv'][0] or F['tools']!=P['tools'] or F.get('runtime_dependencies',[])!=P.get('runtime_dependencies',[]) or F['compiler_uid']!=P['compiler_uid']:raise ValueError('original compiler/tool/runtime identity changed')
 old=F['inputs']
 power_view=None;clone_ref=None;startup=None
 if 'power_view' in P:
  import power_view as view_validator
  power_view=view_validator.verify_view(P['power_view'])
  import power_startup
  startup=power_startup.verify(P['power_testbench'], original_tb_ref)
  clone_ref=power_view['power_cells']
  clone_path=checked(clone_ref)
  clone_inputs=[item for item in P['inputs'] if Path(item['path']).resolve()==clone_path]
  if len(clone_inputs)!=1 or any(clone_inputs[0][key]!=clone_ref['sha256'] for key in ['sha256_before','sha256_after']):raise ValueError('actual compile must bind exactly the verified private UDP clone file')
 excluded={checked(observer_ref)}
 if clone_ref:excluded.add(checked(clone_ref))
 new=[item for item in P['inputs'] if Path(item['path']).resolve() not in excluded]
 extra=2 if clone_ref else 1
 if len(P['inputs'])!=len(old)+extra or len(new)!=len(old):raise ValueError('original native compilation input count changed')
 f_argv=_normalized_argv(F);p_argv=_normalized_argv(P,observer=observer_ref,power_cells=clone_ref)
 if power_view:
  changed=0;changed_tb=0
  for before,after in zip(old,new):
   if Path(before['path']).resolve()==checked(power_view['functional_view']):
    changed+=1
    if (before['sha256_before']!=power_view['functional_view']['sha256']
        or after['sha256_before']!=power_view['power_view']['sha256']
        or Path(after['path']).resolve()!=checked(power_view['power_view'])):raise ValueError('power compile did not consume the checked official UDP view')
    f_argv=[('<checked-netlist-view>' if value==before['argv_path'] else value) for value in f_argv]
    p_argv=[('<checked-netlist-view>' if value==after['argv_path'] else value) for value in p_argv]
   elif startup and Path(before['path']).resolve()==checked(original_tb_ref):
    changed_tb+=1
    expected=dict(before)
    p_tb=checked(startup['power_testbench'])
    expected.update(path=str(p_tb),argv_path=str(p_tb),sha256_before=sha(p_tb),sha256_after=sha(p_tb))
    if after!=expected:raise ValueError('power compile did not consume the exact checked startup TB')
    f_argv=[('<checked-startup-testbench>' if value==before['argv_path'] else value) for value in f_argv]
    p_argv=[('<checked-startup-testbench>' if value==after['argv_path'] else value) for value in p_argv]
   elif before!=after:raise ValueError('non-netlist compilation input changed')
  if changed_tb!=1:raise ValueError('power projection requires exactly one independently regenerated startup TB')
  if changed!=1:raise ValueError('power identity projection requires exactly one functional netlist input')
  original_cells=checked(power_view['fixed_cell_model'])
  matches=[item for item in old if Path(item['path']).resolve()==original_cells]
  if len(matches)!=1 or matches[0]['sha256_before']!=power_view['fixed_cell_model']['sha256']:raise ValueError('unchanged original official model not actually compiled')
 elif new!=old:raise ValueError('original native compilation inputs changed')
 if f_argv!=p_argv:raise ValueError('native compile changed beyond exact P view/clone/observer/output/root')
 tb=checked(original_tb_ref)
 if not any(Path(item['path']).resolve()==tb and item['sha256_before']==original_tb_ref['sha256'] and item['sha256_after']==original_tb_ref['sha256'] for item in old):raise ValueError('unchanged original native TB not actually compiled')
 checked(F['model']);checked(P['model'])
 if checked(F['model'])==checked(P['model']):raise ValueError('two actual compiled outputs must retain independent paths')
 return {'format':'chip-native-passive-observer-compile-projection-v1','qualified':True,
         'functional_compilation':f_compile_ref,'power_compilation':p_compile_ref,
         'functional_compiled_model':F['model'],'power_compiled_model':P['model'],
         'original_testbench':original_tb_ref,'observer':observer_ref,'renderer':renderer_ref,
         'scope':scope,'actual_global_precision_fs':precision_fs,
         'functional_global_precision_fs':precision_fs,'power_global_precision_fs':precision_fs,
         'compilation_relation':'official_udp_estimate_clones_and_observer' if power_view else 'observer_only_second_compilation',
         'power_initialization_view':power_view, 'private_power_cells':clone_ref, 'power_testbench':startup,
         'projection_checker_sha256':sha(__file__),
         'scope_of_proof':'Exact original sources/tools/options plus the independently derived UDP clone source, checked P view, exact declaration-only external startup TB, and one qualified passive observer/root. No identity alias between F and P executables; no full-F or own-case verdict is inferred.'}
