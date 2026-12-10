"""Safe package bytes only; FD/O_NOFOLLOW algorithm derived from the qualified reader.
No HDL conversion/parser, entry filename requirement, or public wrapper is added.
Byte budget is explicit; None means no artificial package-byte cap.
"""
import base64,hashlib,json,os,re,signal,subprocess,sys,time
from pathlib import Path,PurePosixPath
class CandidateError(ValueError):pass
class InfrastructureError(RuntimeError):pass
ORIGINAL_READER_SHA256='6d2f4b47e5a0685e1ff81a20fa7f46c6f7399bf13f1926462201ebeb3ad0d2de'
READER="\nimport base64,json,os,re,stat,sys\npolicy=json.loads(sys.argv[2]);limit=policy['max_bytes'];count=policy['max_files'];depth_limit=policy['max_depth'];dir_limit=policy['max_dirs'];path_limit=policy['max_path'];used=0;files=[];dirs=0\ndef walk(top):\n global used,dirs\n stack=[(top,'',0)]\n try:\n  while stack:\n   fd,prefix,depth=stack.pop()\n   try:\n    found=[]\n    for item in os.scandir(fd):\n     found.append(item)\n     if len(found)>policy['max_entries_per_directory']: raise ValueError('submission directory exceeds 2048 entries')\n    for item in sorted(found, key=lambda x:x.name):\n     if not re.fullmatch(r'[A-Za-z0-9_.-]+',item.name): raise ValueError('unsupported filename')\n     relative=prefix+item.name\n     if len(relative)>path_limit: raise ValueError('submission path longer than 512 characters')\n     metadata=os.stat(item.name,dir_fd=fd,follow_symlinks=False)\n     if stat.S_ISDIR(metadata.st_mode):\n      dirs+=1\n      if depth+1>depth_limit or dirs>dir_limit: raise ValueError('submission exceeds 16 directory levels or 256 directories')\n      stack.append((os.open(item.name,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd),relative+'/',depth+1))\n     elif stat.S_ISREG(metadata.st_mode):\n      if len(files)>=count or (limit is not None and used+metadata.st_size>limit): raise ValueError('submission exceeds explicit package file/byte budget')\n      child=os.open(item.name,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd)\n      try:\n       if not stat.S_ISREG(os.fstat(child).st_mode): raise ValueError('nonregular submission file')\n       with os.fdopen(child,'rb',closefd=False) as stream: data=stream.read() if limit is None else stream.read(limit-used+1)\n      finally: os.close(child)\n      used+=len(data)\n      if limit is not None and used>limit: raise ValueError('submission exceeds explicit package byte budget')\n      files.append([relative,base64.b64encode(data).decode('ascii')])\n     else: raise ValueError('symlinks and special files are not allowed')\n   finally:\n    if fd!=top: os.close(fd)\n finally:\n  for fd,_,_ in stack:\n   if fd!=top: os.close(fd)\nroot=sys.argv[1]\n# Open every ancestor without following links, including a linked root folder.\nfd=os.open('/',os.O_RDONLY|os.O_DIRECTORY)\ntry:\n for part in root.split('/'):\n  if not part: continue\n  child=os.open(part,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)\n  os.close(fd); fd=child\n walk(fd)\nfinally: os.close(fd)\nfiles.sort()\nprint(json.dumps({'files':files,'actual_uid':os.getuid(),'actual_euid':os.geteuid(),'used_bytes':used}))\n"

def snapshot_netlist(package,destination,*,reader_uid=1000,timeout_sec=120,limits=None):
    package=Path(package).absolute();destination=Path(destination)
    if destination.exists():raise InfrastructureError('new snapshot directory required')
    policy={'max_bytes':None,'max_files':1024,'max_depth':16,'max_dirs':256,'max_path':512,'max_entries_per_directory':2048}
    if limits:
        if set(limits)-set(policy):raise InfrastructureError('unknown explicit snapshot budget')
        policy.update(limits)
    for key,value in policy.items():
        if key=='max_bytes' and value is None:continue
        if isinstance(value,bool) or not isinstance(value,int) or value<=0:raise InfrastructureError('invalid snapshot budget '+key)
    program="import errno,sys\ntry:\n exec(compile("+repr(READER)+",'<fixed-netlist-reader>','exec'))\nexcept (ValueError,OSError) as e:\n if isinstance(e,OSError) and e.errno not in (errno.ENOENT,errno.ENOTDIR,errno.EACCES,errno.EPERM,errno.ELOOP): raise\n print('CANDIDATE_REJECTED:'+str(e),file=sys.stderr);sys.exit(42)\n"
    identity={} if reader_uid is None else dict(user=reader_uid,group=reader_uid,extra_groups=[])
    argv=[sys.executable,'-I','-B','-c',program,str(package),json.dumps(policy,sort_keys=True)]
    began=time.monotonic();process=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,start_new_session=True,**identity)
    try:output,errors=process.communicate(timeout=timeout_sec)
    except BaseException as exc:
        try:os.killpg(process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        process.communicate()
        if isinstance(exc,subprocess.TimeoutExpired):raise InfrastructureError('snapshot wall timeout; not a functional design failure') from exc
        raise
    if process.returncode==42 and errors.startswith(b'CANDIDATE_REJECTED:'):raise CandidateError(errors.decode(errors='replace')[-1000:])
    if process.returncode:raise InfrastructureError('trusted snapshot reader failed: '+errors.decode(errors='replace')[-1000:])
    result=json.loads(output);records=[]
    if reader_uid is not None and result['actual_euid']!=reader_uid:raise InfrastructureError('snapshot actual UID mismatch')
    if not result['files']:raise CandidateError('empty structural netlist package')
    names=set()
    for name,data in result['files']:
        member=PurePosixPath(name)
        if member.is_absolute() or any(part in ('','.','..') or not re.fullmatch(r'[A-Za-z0-9_.-]+',part) for part in member.parts) or str(member) in names:raise InfrastructureError('invalid reader member')
        if member.suffix.lower() not in ('.v','.sv'):raise CandidateError('submission contains non-.v/.sv file')
        names.add(str(member))
    destination.mkdir(mode=0o700)
    try:
        for name,data in result['files']:
            raw=base64.b64decode(data,validate=True);path=destination/name;path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('xb') as stream:stream.write(raw)
            path.chmod(0o444)
            records.append({'relative_path':name,'path':str(path.absolute()),'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()})
    except BaseException:
        # A failed copy is evidence, never an accepted partial package.
        raise
    receipt={'format':'chip-fixedlib-safe-snapshot-v1','source_root':str(destination.absolute()),'files':records,'actual_reader_uid':result['actual_uid'],'actual_reader_euid':result['actual_euid'],'reader_exit_code':process.returncode,'reader_pid':process.pid,'seconds':time.monotonic()-began,'total_bytes':result['used_bytes'],'snapshot_policy':policy,'source_walker_sha256':ORIGINAL_READER_SHA256,'snapshot_helper_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),'no_HDL_rewrite':True,'reader_process_group_reaped':True}
    receipt['package_sha256']=hashlib.sha256(json.dumps([{k:r[k] for k in ('relative_path','bytes','sha256')} for r in records],sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return receipt
