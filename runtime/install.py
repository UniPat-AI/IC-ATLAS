#!/usr/bin/env python3
"""Install a verified release on a trusted Linux Docker host."""
from pathlib import Path
import argparse, hashlib, json, os, shutil, subprocess as sp, sys, tarfile, tempfile
from urllib.parse import urlsplit, urlencode, parse_qsl
import requests
from volumes import install

HERE = Path(__file__).resolve().parent
HOST = '127.0.0.1:5000'
REPO = 'neutral/circuit'
API = 'http://' + HOST + '/v2/' + REPO
def digest(p):
    with p.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def check_files():
    for record in (HERE/'SHA256SUMS').read_text().splitlines():
        h, name = record.split('  ', 1)
        if digest(HERE/name) != h:
            raise ValueError('Invalid release file ' + name)

def registry(path, check_only):
    s = requests.Session()
    s.trust_env = False
    def upload(h):
        target = API + '/blobs/sha256:' + h
        if s.head(target).status_code == 200:
            return
        if check_only:
            raise ValueError('Required layer missing')
        resp = s.post(API + '/blobs/uploads/')
        resp.raise_for_status()
        u = urlsplit(resp.headers['Location'])
        query = parse_qsl(u.query) + [('digest', 'sha256:' + h)]
        with (path/'blobs'/h).open('rb') as f:
            resp = s.put('http://' + HOST + u.path + '?' + urlencode(query), data=f, headers={'Content-Type':'application/octet-stream'})
            resp.raise_for_status()
    idx = json.loads((path/'index.json').read_text())
    for f in (path/'blobs').iterdir():
        if digest(f) != f.name:
            raise ValueError('Invalid image blob')
    for tag,h in idx.items():
        body = (path/'blobs'/h).read_bytes()
        m = json.loads(body)
        for d in [m['config']] + m['layers']:
            upload(d['digest'].split(':')[1])
        headers = {'Accept':m['mediaType'],'Content-Type':m['mediaType']}
        if not check_only:
            s.put(API+'/manifests/'+tag, data=body, headers=headers).raise_for_status()
        if s.get(API+'/manifests/sha256:'+h, headers=headers).content != body:
            raise ValueError('Registry manifest mismatch')
        pin = HOST + '/' + REPO + '@sha256:' + h
        if not check_only:
            sp.run(['docker','pull',pin],check=True,stdout=sp.DEVNULL)
        if sp.check_output(['docker','image','inspect','--format','{{.Id}}',pin],text=True).strip() != m['config']['digest']:
            raise ValueError('Wrong local image')
    print('Verified',len(idx),'image pins')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('destination',type=Path,help='New permanent directory on the Docker host')
    p.add_argument('--key',type=Path,help='Operator key file')
    p.add_argument('--check-only',action='store_true',help='Check an existing installation without importing anything')
    a = p.parse_args()
    os.umask(0o077)
    check_files()
    root = a.destination.resolve()
    if not a.check_only:
        if not a.key or not a.key.is_file():
            p.error('Supply the separate operator key with --key')
        root.mkdir(mode=0o700,parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        temp = Path(tmp)
        with tarfile.open(HERE/'images.tar') as ar:
            for item in ar:
                if not item.isfile() or not (item.name=='index.json' or (item.name.startswith('blobs/') and len(item.name)==70 and all(c in '0123456789abcdef' for c in item.name[6:]))):
                    raise ValueError('Invalid image archive')
                ar.extract(item,temp)
        registry(temp,a.check_only)
        if not a.check_only:
            # Authenticate the encrypted archive before extracting anything as root.
            os.environ['GNUPGHOME']=str(temp/'gnupg')
            (temp/'gnupg').mkdir(mode=0o700)
            sp.run(['gpg','--batch','--no-symkey-cache','--pinentry-mode','loopback','--passphrase-file',str(a.key.resolve()),'--output',str(temp/'private.zst'),'--decrypt',str(HERE/'operator.tar.zst.gpg')],check=True)
            sp.run(['tar','--zstd','--numeric-owner','--xattrs','-xpf',str(temp/'private.zst'),'-C',str(root)],check=True)
            sp.run(['tar','--zstd','-xf',str(HERE/'tasks.tar.zst'),'-C',str(root)],check=True)
    vault = root/'vault'
    from volumes import inventory
    expected = json.loads((root/'tasks-sanitized'/'RUNTIME-LOCK.json').read_text())
    if inventory(vault) != expected:
        raise ValueError('Private runtime checksum mismatch')
    print('Verified',len(expected),'private volumes')
    dirs = list(vault.iterdir())
    if len(dirs)!=36:
        raise ValueError('Missing runtime directories')
    for k in dirs:
        for part in k.iterdir():
            if a.check_only:
                from volumes import name
                d=json.loads(sp.check_output(['docker','volume','inspect',name(k.name,part.name)]))[0]
                if d['Options']!={'device':str(part.resolve()),'o':'bind,ro','type':'none'}:
                    raise ValueError('Invalid runtime mount')
            else:
                install(vault,k.name,part.name)
    tasks=root/'tasks-sanitized'
    sp.run(['sha256sum','--check','--quiet','SHA256SUMS'],cwd=tasks,check=True)
    print('Ready',tasks)
if __name__=='__main__':
    main()
