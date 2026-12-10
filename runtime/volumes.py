from pathlib import Path
import json,subprocess as sp
revisions = {'cbx08-t008-ver-tests': 'a9b6210d520688e7', 'cbx08-t010-ver-tests': '12343429a8f0159f', 'cbx08-t009-ver-tests': '19af65a1f56ac5eb', 'cbx08-t001-ver-tests': '29dac918e87a029c', 'cbx08-t015-ver-tests': '8164760d33c6e456', 'cbx08-t014-ver-tests': '809345f58dffcc2e'}
def name(key,part):
 base='cbx08-'+key+'-'+part.lower()
 return base+('-'+revisions[base] if base in revisions else '')
def install(parent,key,part):
 path=(parent/key/part).resolve(strict=True)
 n=name(key,part)
 sp.run(['docker','volume','create','--driver','local','--opt','type=none','--opt','o=bind,ro','--opt','device='+str(path),n],stdout=sp.DEVNULL,check=True)
 info=json.loads(sp.check_output(['docker','volume','inspect',n]))[0]
 if info['Options']!={'device':str(path),'o':'bind,ro','type':'none'}:raise RuntimeError('volume conflict '+n)
if __name__=='__main__':
 p=Path(__file__).resolve().parent/'vault'
 for k in sorted(p.iterdir()):
  for x in sorted(k.iterdir()):install(p,k.name,x.name)

def fingerprint(path):
    """Hash object type, permissions, ownership, relative name and contents."""
    import hashlib, os, stat
    h=hashlib.sha256()
    for f in [path]+sorted(path.rglob('*')):
        st=f.lstat()
        if stat.S_ISREG(st.st_mode):
            with f.open('rb') as src:
                value=hashlib.file_digest(src,'sha256').hexdigest()
        elif stat.S_ISLNK(st.st_mode):
            value=os.readlink(f)
        elif stat.S_ISDIR(st.st_mode):
            value=None
        else:
            raise ValueError('Unsupported volume entry')
        line=[str(f.relative_to(path)),st.st_mode,st.st_uid,st.st_gid,value]
        h.update(json.dumps(line,separators=(',',':')).encode()+b'\n')
    return h.hexdigest()

def inventory(vault):
    return {name(k.name,part.name):fingerprint(part) for k in sorted(vault.iterdir()) for part in sorted(k.iterdir())}
