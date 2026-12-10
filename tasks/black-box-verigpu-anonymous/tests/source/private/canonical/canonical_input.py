"""Private explicit external-memory pin/event canonicalizer; no F verdicts.
A trusted producer descriptor fixes the exact row grammar, state lifecycle,
ordered port assignments, evaluation barriers, sampling and EOF protocol.
"""
import gzip,hashlib,json,re
from pathlib import Path
FORMAT='chip-ram-boundary-input-configuration-v1'
POLICY={'format':'chip-ram-boundary-canonical-policy-v1','domain':'chip-ram-boundary-ordered-events-sha256-v1','time_unit':'fs','value_encoding':'exact-width-msb-first-lowercase-01xz','events':'preserve absolute time, order, duplicate drives, assignment grouping, samples, explicit evaluation barriers and EOF; never sort or coalesce','configuration':'SHA256 of exact trusted descriptor context; no case name, filename, compressed bytes, gold or result salt','transport':'plain/gzip content decoded as complete rows by trusted explicit schema; columns may be decimal, hexadecimal or exact-width four-state binary','unknowns':'x and z remain distinct and are never filled; only formats that admit them accept them'}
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
 _need(c['cycle_fs']>0 and c['columns'] and c['row_actions'],'Incomplete timed input schema')
 return d

def load_configuration(task_root=None,configuration_id='default',*,task_kind=None,descriptor_path=None):
 _need(descriptor_path is not None,'Use sole-producer portable descriptor_path; no candidate solution-derived configuration')
 d=json.loads(Path(descriptor_path).read_text());validate_configuration(d)
 _need(d['configuration_id']==configuration_id and (task_kind is None or d['task_kind']==task_kind),'Wrong task/configuration')
 if task_root is not None:
  root=Path(task_root)
  for row in d['context']['reference_files']+d['context']['protocol_files']:_need(_sha(root/row['path'])==row['sha256'],'Actual reference/protocol source changed: '+row['path'])
 return d

def _lines(source):
 p=Path(source)
 with p.open('rb') as f:magic=f.read(2)
 opener=gzip.open if magic==b'\x1f\x8b' else open
 with opener(p,'rt',encoding='ascii',newline=None) as f:
  for n,line in enumerate(f,1):
   s=line.strip()
   if not s or s.startswith('#'):continue
   yield n,s.split()

def _value(token,width,encoding,allow_unknown=False):
 if allow_unknown and encoding=='decimal' and width==1 and token.lower() in ('x','z'):
  return token.lower()
 if encoding=='four-state-binary':
  s=token.lower();_need(len(s)==width and re.fullmatch('[01xz]+',s),'Expected exact-width four-state binary');return s
 if allow_unknown and encoding=='hexadecimal' and set(token.lower())&set('xz'):
  text=token.lower();_need(len(text)==(width+3)//4 and re.fullmatch('[0-9a-fxz]+',text),'Expected fixed-width four-state hexadecimal output')
  return ''.join(c*4 if c in 'xz' else format(int(c,16),'04b') for c in text)[-width:]
 base={'decimal':10,'hexadecimal':16}[encoding]
 _need(re.fullmatch('[0-9]+' if base==10 else '[0-9a-fA-F]+',token),'Invalid unsigned numeric input')
 n=int(token,base);_need(0<=n<(1<<width),'Input value exceeds declared width');return format(n,'0%db'%width)

def iter_events(source,configuration):
 d=validate_configuration(configuration);c=d['context'];widths=dict(c['inputs'])
 for event in c['initial_events']:yield event
 rows=0
 for lineno,tokens in _lines(source):
  _need(len(tokens)==len(c['columns']),'Wrong complete input field count at line '+str(lineno))
  fields={s['name']:_value(t,s['width'],s['encoding']) for s,t in zip(c['columns'],tokens)}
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
 _need(input_format in ['functional_trace','pinput','native',d['context']['input_format']],'Unsupported external-memory input transport')
 h=hashlib.sha256();h.update(stable({'domain':POLICY['domain'],'policy':policy_sha256(),'configuration_context_sha256':d['configuration_context_sha256']} )+b'\n')
 counts={'event_count':0,'drive_events':0,'sample_events':0,'cycles':0}
 for event in iter_events(source,d):
  h.update(stable(event)+b'\n');counts['event_count']+=1;counts['drive_events']+=event['op']=='drive';counts['sample_events']+=event['op']=='sample'
  if event['op']=='end':counts['cycles']=event['rows']
 return h.hexdigest(),counts

def canonical_full_input(source,*,configuration,configuration_id='default',input_format='functional_trace',case_id=None,task_root=None):
 return _canonical_scan(source,configuration=configuration,configuration_id=configuration_id,input_format=input_format,case_id=case_id,task_root=task_root)[0]

def inspect_gold(gold,configuration):
 d=validate_configuration(configuration);c=d['context'];cols=c['gold_columns'];count=known=0
 for lineno,tokens in _lines(gold):
  _need(len(tokens)==len(cols),'Wrong gold field count at line '+str(lineno))
  for col,t in zip(cols,tokens):
   if col['kind']=='literal':_need(t==col['value'],'Wrong gold phase/prefix')
   elif col['kind']=='cycle':_need(int(t)==count//c['samples_per_cycle'],'Wrong gold sample cycle')
   elif col['kind']=='phase':_need(t==col['values'][count%c['samples_per_cycle']],'Wrong gold phase order')
   else:
    bits=_value(t,col['width'],col['encoding'],allow_unknown=True);known+=sum(x in c.get('defined_reference_symbols','01') for x in bits)
  count+=1
 return {'samples':count,'gold_records':count,'oracle_defined_bits':known,'oracle_gold_sha256':_sha(gold)}

def inspect_functional_case(source,*,gold,configuration,configuration_id='default',case_id=None,input_format='functional_trace'):
 facts=inspect_gold(gold,configuration)
 c=configuration['context'];canonical,counts=_canonical_scan(source,configuration=configuration,configuration_id=configuration_id,input_format=input_format,case_id=case_id);_need(facts['gold_records']==counts['cycles']*c['samples_per_cycle'],'Input cycle/gold record count mismatch');facts.update(counts)
 facts.update({'functional_case_id':case_id,'configuration_id':configuration_id,'canonical_stimulus_sha256':canonical,'canonical_stimulus_policy_sha256':policy_sha256(),'configuration_context_sha256':configuration['configuration_context_sha256'],'raw_stimulus_sha256':_sha(source),'case_kind':'external_memory_boundary_migration'})
 return facts

if __name__=='__main__':
 import argparse
 a=argparse.ArgumentParser();a.add_argument('source');a.add_argument('--configuration',required=True);a.add_argument('--input-format',default='functional_trace');a.add_argument('--case-id');a.add_argument('--gold');args=a.parse_args();d=load_configuration(descriptor_path=args.configuration)
 if args.gold:out=inspect_functional_case(args.source,gold=args.gold,configuration=d,case_id=args.case_id,input_format=args.input_format)
 else:out={'canonical_stimulus_sha256':canonical_full_input(args.source,configuration=d,input_format=args.input_format),'canonical_stimulus_policy_sha256':policy_sha256()}
 print(json.dumps(out,sort_keys=True))
