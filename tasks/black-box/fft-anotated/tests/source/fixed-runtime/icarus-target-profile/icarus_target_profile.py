"""Fixed Icarus mapped-simulation target configuration; no hardware changes."""
import hashlib,json
from pathlib import Path
HERE=Path(__file__).resolve().parent
PROFILE_SHA256='626caae08b8b5f237b45454a2f460bec14af614dc3b0db8fc5afc84e5516ee86'
def sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb')as f:
  for b in iter(lambda:f.read(1048576),b''):h.update(b)
 return h.hexdigest()
def profile(compiler):
 manifest=HERE/'profile.json'
 if sha(manifest)!=PROFILE_SHA256:raise ValueError('Icarus profile manifest changed')
 cfg=json.loads(manifest.read_text());root=Path(compiler).resolve().parent.parent
 for relative,want in cfg['qualified_runtime_relative_files'].items():
  if sha(root/relative)!=want:raise ValueError('Unqualified Icarus target runtime component '+relative)
 if sha(compiler)!=cfg['qualified_runtime_relative_files']['bin/iverilog']:raise ValueError('Use the qualified Icarus wrapper')
 original=(root/'lib/ivl/vvp.conf').read_bytes();selected=(HERE/'vvp.conf').read_bytes()
 if sha(HERE/'vvp.conf')!=cfg['target_config_sha256'] or original.count(b'functor:nodangle\n')!=1 or original.replace(b'functor:nodangle\n',b'')!=selected:raise ValueError('Target configuration changed beyond exact nodangle deletion')
 return cfg

def compile_argv(compiler,arguments):
 """Keep the actual original compiler tail; return real supported -B tDIR argv.
 Pin this helper/profile/config and runtime closure in public/private configs.
 The caller runs this exact argv with the existing trusted resource supervisor.
 """
 profile(compiler);tail=list(map(str,arguments))
 if any(a=='-S' or a.startswith('-B') or a.startswith('-t') for a in tail):raise ValueError('Conflicting Icarus target or synthesis option')
 return [str(compiler),'-B','t'+str(HERE),*tail]

def context_fields(compiler):
 cfg=profile(compiler)
 return {'format':cfg['format'],'profile_id':cfg['id'],'profile_sha256':PROFILE_SHA256,'helper_sha256':sha(__file__),'target_config_sha256':cfg['target_config_sha256'],'qualified_runtime_relative_files':cfg['qualified_runtime_relative_files']}
