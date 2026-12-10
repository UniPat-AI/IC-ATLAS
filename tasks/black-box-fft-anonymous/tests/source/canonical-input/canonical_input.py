"""Private explicit external-memory pin/event canonicalizer; no F verdicts.
A trusted producer descriptor fixes the exact row grammar, state lifecycle,
ordered port assignments, evaluation barriers, sampling and EOF protocol.
"""
import gzip,hashlib,json,re
from pathlib import Path
FORMAT='chip-ram-boundary-input-configuration-v1'
POLICY={'format':'chip-ram-boundary-canonical-policy-v2','domain':'chip-ram-boundary-ordered-events-sha256-v2','time_unit':'fs','value_encoding':'exact-width-msb-first-lowercase-01xz','events':'preserve absolute time, order, duplicate drives, assignment grouping, samples, explicit evaluation barriers and EOF; never sort or coalesce','configuration':'SHA256 of exact trusted descriptor context; no case name, filename, compressed bytes, gold or result salt','transport':'plain/gzip by content; trusted explicit cycle grammar supports packed slices, declared config header/repeat expansion and four-state binary/hexadecimal; absolute D/R grammar retains every recorded operation and excludes R expected values','unknowns':'x and z remain distinct and are never filled; only formats that admit them accept them'}
def stable(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
def policy_sha256():return hashlib.sha256(stable(POLICY)).hexdigest()
def _need(v,msg):
 if not v:raise ValueError(msg)
def _sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def configuration_context_sha256(d):return hashlib.sha256(stable(d['context'])).hexdigest()
def validate_configuration(d):
 _need(d.get('format')==FORMAT,'Wrong external-memory descriptor format')
 _need(d.get('canonical_stimulus_policy_sha256')==policy_sha256(),'Canonical policy mismatch')
 _need(d.get('configuration_context_sha256')==configuration_context_sha256(d),'Descriptor context digest mismatch')
 c=d['context'];names=[x[0] for x in c['inputs']];_need(len(names)==len(set(names)),'Duplicate input name')
 _need((c.get('transport')=='absolute-pin-events-v1' and c['outputs']) or (c['cycle_fs']>0 and c['columns'] and c['row_actions']),'Incomplete timed input schema')
 return d

def load_configuration(task_root=None,configuration_id='default',*,task_kind=None,descriptor_path=None):
 _need(descriptor_path is not None,'Use sole-producer portable descriptor_path; no candidate solution-derived configuration')
 d=json.loads(Path(descriptor_path).read_text());validate_configuration(d)
 _need(d['configuration_id']==configuration_id and (task_kind is None or d['task_kind']==task_kind),'Wrong task/configuration')
 if task_root is not None:
  root=Path(task_root)
  for row in d['context']['reference_files']+d['context']['protocol_files']:_need(_sha(root/row['path'])==row['sha256'],'Actual reference/protocol source changed: '+row['path'])
 return d

def _lines(source,strict_no_comments=False):
 p=Path(source)
 with p.open('rb') as f:magic=f.read(2)
 opener=gzip.open if magic==b'\x1f\x8b' else open
 with opener(p,'rt',encoding='ascii',newline=None) as f:
  for n,line in enumerate(f,1):
   s=line.strip()
   if not s:continue
   if s.startswith('#'):
    _need(not strict_no_comments,'Headerless actual transport must not contain comment/header records');continue
   yield n,s.split()

def _value(token,width,encoding):
 if encoding=='four-state-binary':
  s=token.lower();_need(len(s)==width and re.fullmatch('[01xz]+',s),'Expected exact-width four-state binary');return s
 if encoding=='four-state-hexadecimal':
  _need(len(token)==(width+3)//4 and re.fullmatch('[0-9a-fA-FxXzZ]+',token),'Expected exact hexadecimal fourstate width');bits=''.join(c.lower()*4 if c.lower() in 'xz' else format(int(c,16),'04b') for c in token);padding=bits[:-width];_need(not padding or set(padding)<=set('0x'),'Nonzero hexadecimal padding');return bits[-width:]
 base={'decimal':10,'hexadecimal':16}[encoding]
 _need(re.fullmatch('[0-9]+' if base==10 else '[0-9a-fA-F]+',token),'Invalid unsigned numeric input')
 n=int(token,base);_need(0<=n<(1<<width),'Input value exceeds declared width');return format(n,'0%db'%width)

def _cycle_events(source,configuration,input_format):
 d=validate_configuration(configuration);c=d['context'];widths=dict(c['inputs'])
 for event in c['initial_events']:yield event
 rows=0
 for lineno,tokens,columns in _cycle_rows(source,c,input_format):
  fields={s['name']:_value(t,s['width'],s['encoding']) for s,t in zip(columns,tokens)}
  for name,sl in c.get('field_slices',{}).items():
   if sl['column'] in fields:
    bits=fields[sl['column']];start=len(bits)-sl['lsb']-sl['width'];_need(start>=0,'Packed input slice outside width');fields[name]=bits[start:start+sl['width']]
  for a in c['row_actions']:
   op=a['op'];event={'time_fs':rows*c['cycle_fs']+a['offset_fs'],'op':op}
   if 'scheduling_group' in a:event['scheduling_group']=a['scheduling_group']
   if op=='drive':
    vals=[]
    for pin,value in a['assignments']:
     v=fields[value['column']] if isinstance(value,dict) else value
     _need(len(v)==widths[pin] and re.fullmatch('[01xz]+',v),'Invalid normalized drive width/value');vals.append([pin,v])
    event['assignments']=vals
   elif op=='sample':event['outputs']=a['outputs'];event['phase']=a.get('phase','')
   elif op=='evaluate':event['barrier']=a['barrier']
   else:raise ValueError('Unsupported row operation')
   yield event
  rows+=1
 _need(rows>0,'Empty stimulus')
 yield {'op':'end','time_fs':rows*c['cycle_fs'],'policy':c['end_policy'],'rows':rows}

def _canonical_scan(source,*,configuration,configuration_id='default',input_format='functional_trace',case_id=None,task_root=None):
 d=validate_configuration(configuration);_need(d['configuration_id']==configuration_id,'Wrong configuration ID')
 _need(input_format in ['functional_trace','pinput','native','probe','expanded_rows','raw_rows',d['context']['input_format']],'Unsupported external-memory input transport')
 h=hashlib.sha256();h.update(stable({'domain':POLICY['domain'],'policy':policy_sha256(),'configuration_context_sha256':d['configuration_context_sha256']} )+b'\n')
 counts={'event_count':0,'drive_events':0,'sample_events':0,'cycles':0}
 for event in iter_events(source,d,input_format):
  h.update(stable(event)+b'\n');counts['event_count']+=1;counts['drive_events']+=event['op']=='drive';counts['sample_events']+=event['op']=='sample'
  if event['op']=='end':counts['cycles']=event.get('rows',0)
 return h.hexdigest(),counts

def canonical_full_input(source,*,configuration,configuration_id='default',input_format='functional_trace',case_id=None,task_root=None):
 return _canonical_scan(source,configuration=configuration,configuration_id=configuration_id,input_format=input_format,case_id=case_id,task_root=task_root)[0]

def inspect_gold(gold,configuration):
 d=validate_configuration(configuration);c=d['context'];cols=c['gold_columns'];count=known=0
 for lineno,tokens in _lines(gold):
  _need(len(tokens)==len(cols),'Wrong gold field count at line '+str(lineno))
  for col,t in zip(cols,tokens):
   if col.get('kind','output')=='literal':_need(t==col['value'],'Wrong gold phase/prefix')
   elif col.get('kind','output')=='cycle':_need(int(t)==count//c['samples_per_cycle'],'Wrong gold sample cycle')
   elif col.get('kind','output')=='phase':_need(t==col['values'][count%c['samples_per_cycle']],'Wrong gold phase order')
   else:
    bits=_value(t,col['width'],col['encoding']);known+=sum(bits.count(x) for x in c.get('defined_reference_symbols','01'))
  count+=1
 return {'samples':count,'gold_records':count,'oracle_defined_bits':known,'oracle_gold_sha256':_sha(gold)}

def inspect_functional_case(source,*,gold,configuration,configuration_id='default',case_id=None,input_format='functional_trace'):
 facts=inspect_gold(gold,configuration)
 c=configuration['context'];canonical,counts=_canonical_scan(source,configuration=configuration,configuration_id=configuration_id,input_format=input_format,case_id=case_id);_need(facts['gold_records']==counts['cycles']*c['samples_per_cycle'],'Input cycle/gold record count mismatch');facts.update(counts)
 facts.update({'functional_case_id':case_id,'configuration_id':configuration_id,'canonical_stimulus_sha256':canonical,'canonical_stimulus_policy_sha256':policy_sha256(),'configuration_context_sha256':configuration['configuration_context_sha256'],'raw_stimulus_sha256':_sha(source),'case_kind':'external_memory_boundary_migration'})
 return facts



def _cycle_rows(source,c,input_format):
 columns=c.get('alternate_columns') if input_format=='expanded_rows' else c['columns'];_need(columns,'Alternate transport not declared');pending=[];seen_header=False;rowcount=0
 if c.get('hash_config_header') and input_format!='raw_rows':
  path=Path(source)
  with path.open('rb') as f:magic=f.read(2)
  opener=gzip.open if magic==b'\x1f\x8b' else open
  with opener(path,'rt',encoding='ascii') as f:line=f.readline().strip()
  items=line.split();_need(items and items[0]=='#config','Required config header missing');pairs=[x.split('=',1) for x in items[1:]];_need(all(len(x)==2 for x in pairs) and len(dict(pairs))==len(pairs),'Malformed/duplicate config field');_need(dict(pairs)=={k:str(v) for k,v in c['hash_config_header'].items()},'Wrong fixed header configuration')
 for n,tokens in _lines(source,strict_no_comments=bool(c.get('hash_config_header') and input_format=='raw_rows')):
  if c.get('inline_comments'):
   raw=' '.join(tokens).split('#',1)[0];tokens=raw.split()
   if not tokens:continue
  if tokens and tokens[0]=='config':
   _need(c.get('header_tokens')==tokens and not seen_header and rowcount==0,'Unexpected/wrong/duplicate configuration header');seen_header=True;continue
  repeat=1
  if c.get('repeat_suffix') and len(tokens)==len(columns)+1 and tokens[-1].startswith('*'):
   count=tokens.pop()[1:];_need(re.fullmatch('[1-9][0-9]*',count),'Invalid repeat count');repeat=int(count)
  if c.get('whitespace_token_grouping'):
   pending+=tokens
   while len(pending)>=len(columns):
    row=pending[:len(columns)];del pending[:len(columns)];rowcount+=1;yield n,row,columns
  else:
   _need(len(tokens)==len(columns),'Wrong complete input field count at line '+str(n))
   for _ in range(repeat):
    rowcount+=1;_need(rowcount<=c.get('maximum_cycles',2**63),'Cycle limit exceeded');yield n,tokens,columns
 _need(not pending,'Partial input row at EOF')
 # Headerless expanded actual execution rows are explicitly accepted; when a
 # config header exists it is checked, never hashed as a pin event.

def _absolute_records(source,c,need_gold):
 p=Path(source)
 with p.open('rb') as f:magic=f.read(2)
 opener=gzip.open if magic==b'\x1f\x8b' else open
 last=None;count=drives=reads=0
 with opener(p,'rb') as stream:
  while True:
   raw=stream.readline(c.get('maximum_record_bytes',1048576)+1)
   if not raw:break
   _need(len(raw)<=c.get('maximum_record_bytes',1048576) and raw.endswith(b'\n'),'Truncated/overlong absolute event record')
   fields=raw.decode('ascii').split();_need(len(fields)>=2 and fields[0] in ['D','R'] and re.fullmatch('[0-9]+',fields[1]),'Expected absolute D/R event');op=fields[0];time=int(fields[1]);words=fields[2:]
   _need(0<=time<2**64 and (last is None or time>=last),'Event time decreased/overflow')
   if last is None:_need(op=='D' and (not c.get('first_drive_at_zero',True) or time==0),'Missing first full D at time0')
   pins=c['inputs'] if op=='D' else c['outputs'];_need(len(words)==len(pins) or (op=='R' and not need_gold and not words),'Incomplete absolute port vector')
   for (pin,width),word in zip(pins,words):_need(len(word)==width and re.fullmatch('['+c.get('record_alphabet','01xz')+']+',word),'Absolute port width/alphabet differs: '+pin)
   event={'op':'drive' if op=='D' else 'sample','time_fs':time}
   if op=='D':event['assignments']=[[pin,word] for (pin,width),word in zip(pins,words)];drives+=1
   else:event['outputs']=pins;reads+=1
   yield event,words if op=='R' else None
   count+=1;last=time
 _need(drives and reads,'Incomplete absolute event case')
 yield {'op':'end','time_fs':last,'policy':c['end_policy'],'records':count},None

def iter_events(source,configuration,input_format='functional_trace'):
 c=validate_configuration(configuration)['context']
 if c.get('transport')!='absolute-pin-events-v1':
  yield from _cycle_events(source,configuration,input_format);return
 for event in c['initial_events']:yield event
 for event,words in _absolute_records(source,c,input_format in ['functional_trace','native']):yield event

def inspect_event_case(source,*,configuration,configuration_id='default',case_id=None):
 d=validate_configuration(configuration);c=d['context'];_need(c.get('transport')=='absolute-pin-events-v1','Not an absolute event descriptor');_need(configuration_id==d['configuration_id'],'Wrong configuration ID')
 h=hashlib.sha256();h.update(stable({'domain':POLICY['domain'],'policy':policy_sha256(),'configuration_context_sha256':d['configuration_context_sha256']})+b'\n');counts={'event_count':0,'drive_events':0,'sample_events':0,'samples':0,'gold_records':0,'oracle_defined_bits':0}
 for event in c['initial_events']:h.update(stable(event)+b'\n');counts['event_count']+=1
 for event,words in _absolute_records(source,c,True):
  h.update(stable(event)+b'\n');counts['event_count']+=1
  if event['op']=='drive':counts['drive_events']+=1
  if event['op']=='sample':
   counts['sample_events']+=1;counts['samples']+=1;counts['gold_records']+=1;counts['oracle_defined_bits']+=sum(sum(w.count(x) for x in c.get('defined_reference_symbols','01')) for w in words)
 return {**counts,'functional_case_id':case_id,'configuration_id':configuration_id,'canonical_stimulus_sha256':h.hexdigest(),'canonical_stimulus_policy_sha256':policy_sha256(),'configuration_context_sha256':d['configuration_context_sha256'],'oracle_gold_sha256':_sha(source),'raw_stimulus_sha256':_sha(source),'case_kind':'external_memory_boundary_migration'}

if __name__=='__main__':
 import argparse
 a=argparse.ArgumentParser();a.add_argument('source');a.add_argument('--configuration',required=True);a.add_argument('--input-format',default='functional_trace');a.add_argument('--case-id');a.add_argument('--gold');args=a.parse_args();d=load_configuration(descriptor_path=args.configuration)
 if args.gold:out=inspect_functional_case(args.source,gold=args.gold,configuration=d,case_id=args.case_id,input_format=args.input_format)
 else:out={'canonical_stimulus_sha256':canonical_full_input(args.source,configuration=d,input_format=args.input_format),'canonical_stimulus_policy_sha256':policy_sha256()}
 print(json.dumps(out,sort_keys=True))
