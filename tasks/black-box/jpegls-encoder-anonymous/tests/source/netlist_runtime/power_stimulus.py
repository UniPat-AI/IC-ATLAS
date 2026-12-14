"""Separate P-only initial unknown estimates for declared storage response fields.

Only x/X in those fields is estimated, before actual reset and workload warm-up.
Binary values, z/Z, other inputs, whitespace, rows and timing remain unchanged.
The default zero mode is scoring; one/random are author sensitivity controls.
"""
import hashlib,json,re
from pathlib import Path
RULE='chip-power-only-boundary-storage-estimate-v2'
FORMAT='chip-power-boundary-storage-estimation-v2'
MODEL='boundary_replayed_storage_initial_unknown_estimate'
_SPLIT=re.compile(rb'(\s+)')
def sha_bytes(data):return hashlib.sha256(data).hexdigest()
def storage_columns(field_order,formats,storage_fields):
 if(type(storage_fields)is not list or len(set(storage_fields))!=len(storage_fields)or any(n not in field_order or formats.get(n)!='b'for n in storage_fields)):
  raise ValueError('storage responses must be distinct declared four-state fields')
 if len(set(field_order))!=len(field_order):raise ValueError('typed fields must be distinct')
 return sorted(field_order.index(n)for n in storage_fields)
def _fill(fill,seed,source_sha,row,field,bit):
 if fill in('0','1'):return ord(fill)
 key=json.dumps({'seed':seed,'source_sha256':source_sha,'row':row,'field':field,'bit':bit},sort_keys=True,separators=(',',':')).encode()
 return ord('1')if hashlib.sha256(key).digest()[0]&1 else ord('0')
def derive(stimulus_bytes,field_order,formats,storage_fields,*,fill='0',seed=0):
 if fill not in('0','1','random')or type(seed)is not int:raise ValueError('invalid storage estimate mode')
 columns=set(storage_columns(field_order,formats,storage_fields));source_sha=sha_bytes(stimulus_bytes)
 out=[];bits=rows=changed=storage_z=other_xz=0
 for row_index,line in enumerate(stimulus_bytes.split(b'\n')):
  tokens=_SPLIT.split(line);index=row_bits=0
  for position,token in enumerate(tokens):
   if not token or token.isspace():continue
   if index in columns:
    if re.fullmatch(rb'[01xXzZ]+',token)is None:raise ValueError('storage input must be four-state binary')
    storage_z+=token.count(b'z')+token.count(b'Z');chars=bytearray(token)
    for bit,ch in enumerate(chars):
     if ch in(0x78,0x58):chars[bit]=_fill(fill,seed,source_sha,row_index,field_order[index],bit);row_bits+=1
    tokens[position]=bytes(chars)
   elif formats.get(field_order[index]if index<len(field_order)else'')=='b':other_xz+=sum(token.count(c)for c in(b'x',b'X',b'z',b'Z'))
   index+=1
  if index:
   rows+=1
   if index!=len(field_order):raise ValueError('storage estimate row field count differs')
  if row_bits:changed+=1;bits+=row_bits
  out.append(b''.join(tokens))
 power=b'\n'.join(out)
 receipt={'format':FORMAT,'rule':RULE,'fill':fill,'seed':seed if fill=='random'else None,'scoring_rule_view':fill=='0','external_storage_model':MODEL,'functional_stimulus_sha256':source_sha,'power_stimulus_sha256':sha_bytes(power),'storage_fields':list(storage_fields),'rows':rows,'rows_changed':changed,'external_storage_determinized_bits':bits,'storage_z_bits_kept':storage_z,'other_binary_input_x_or_z_bits_kept':other_xz,'applies_to':'separate measurement-only input estimate before real pin reset/workload warm-up; never F/probe/gold or recorded VCD'}
 return power,receipt
def write(functional_stimulus,field_order,formats,storage_fields,power_path,receipt_path,*,fill='0',seed=0):
 power,receipt=derive(Path(functional_stimulus).read_bytes(),field_order,formats,storage_fields,fill=fill,seed=seed)
 Path(power_path).write_bytes(power);Path(receipt_path).write_text(json.dumps(receipt,indent=2,sort_keys=True)+'\n');return receipt
