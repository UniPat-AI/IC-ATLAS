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


def _normalized_argv(step,*,observer=None):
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
 locations=[i for i,x in enumerate(argv)if x=='-o']
 if len(locations)!=1 or locations[0]+1>=len(argv):raise ValueError('one actual compiler output required')
 argv[locations[0]+1]='<actual separately bound compiler output>'
 return argv

def verify_compile_projection(f_compile_ref,p_compile_ref,observer_ref,renderer_ref,
                              scope,original_tb_ref,binding_validator_ref):
 if renderer_ref['sha256']!=RENDERER_SHA or binding_validator_ref['sha256']!=BINDING_SHA:raise ValueError('unqualified projection renderer/compile validator')
 renderer=load(renderer_ref,'_chip_passive_wave_renderer');validator=load(binding_validator_ref,'_chip_projection_compile_validator')
 F=doc(f_compile_ref);P=doc(p_compile_ref)
 if 'power_view' in P:
  helper=load(P['power_view_helper'],'_native_power_view_projection')
  if P['power_view_helper']['sha256']!='97929121598a35eaa7bf431b2f337a4acc41c9290911769844d29fd57219441a':raise ValueError('unqualified power-view projection helper')
  return helper.projection(f_compile_ref,p_compile_ref,observer_ref,renderer_ref,scope,original_tb_ref,binding_validator_ref)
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
 if _normalized_argv(F)!=_normalized_argv(P,observer=observer_ref):raise ValueError('native compile changed beyond observer/output/root')
 old=F['inputs'];new=[item for item in P['inputs']if Path(item['path']).resolve()!=checked(observer_ref)]
 if new!=old or len(P['inputs'])!=len(old)+1:raise ValueError('original native compilation inputs changed')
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
         'compilation_relation':'observer_only_second_compilation',
         'projection_checker_sha256':sha(__file__),
         'scope_of_proof':'Exact original sources/tools/options plus one qualified passive observer/root. No identity alias between F and P executables; no full-F or own-case verdict is inferred.'}
