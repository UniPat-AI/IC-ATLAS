"""P-only initial-unknown estimates for declared boundary storage response fields."""
from pathlib import Path
import hashlib,json
RULE='chip-power-only-declared-storage-X-estimate-v1'
def sha(p):
 with Path(p).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def derive(source,roles_path,output,*,fill='0',seed=0):
 if fill not in ('0','1','random')or type(seed)is not int:raise ValueError('invalid P-only estimate mode')
 roles=json.loads(Path(roles_path).read_text())
 if roles['rule']!=RULE or roles['format']!='chip-power-stimulus-storage-responses-v1':raise ValueError('declared fixed storage roles required')
 fields=roles['storage_response_fields'];indices=[f['field_index']for f in fields]
 if len(set(indices))!=len(indices):raise ValueError('duplicate storage field')
 patterns={};counts={i:0 for i in indices};rows=zkept=otherxz=0
 for f in fields:
  i,w=f['field_index'],f['width']
  if f['radix']!='b'or not 0<=i<roles['row_field_count']or w<=0:raise ValueError('binary declared response fields required')
  # A fixed random initial word per array, shared by its unknown addresses;
  # repeated reads of an unchanged unknown bit receive the same estimate.
  patterns[i]=bytes(ord(fill)if fill!='random'else 48+(hashlib.sha256(json.dumps({'seed':seed,'external_array':f['external_array_index'],'bit_from_msb':b},sort_keys=True,separators=(',',':')).encode()).digest()[0]&1)for b in range(w))
 with Path(source).open('rb')as a,Path(output).open('xb')as b:
  for line in a:
   fields_in=line.rstrip(b'\n').split(b' ')
   if len(fields_in)!=roles['row_field_count']or b' '.join(fields_in)+b'\n'!=line:raise ValueError('fixed stimulus row layout required')
   for f in fields:
    i,w=f['field_index'],f['width'];token=fields_in[i]
    if len(token)!=w or set(token)-set(b'01xz'):raise ValueError('storage response width/alphabet differs')
    unknown=token.count(b'x');counts[i]+=unknown;zkept+=token.count(b'z')
    if unknown:
     if fill in ('0','1'):token=token.replace(b'x',fill.encode())
     elif unknown==len(token):token=patterns[i]
     else:token=bytes(patterns[i][bit]if v==120 else v for bit,v in enumerate(token))
    fields_in[i]=token
   otherxz+=sum(t.count(b'x')+t.count(b'z')for i,t in enumerate(fields_in)if i not in counts)
   b.write(b' '.join(fields_in)+b'\n');rows+=1
 return {'format':'chip-power-only-declared-storage-X-estimate-v1','rule':RULE,'fill':fill,'seed':seed if fill=='random'else None,'scoring_rule_view':fill=='0','prepared_stimulus_sha256':sha(source),'power_stimulus_sha256':sha(output),'roles_sha256':sha(roles_path),'rows':rows,'external_storage_override':True,'estimated_bits':sum(counts.values()),'storage_fields':[{'field_index':f['field_index'],'width':f['width'],'estimated_bits':counts[f['field_index']]}for f in fields],'storage_Z_bits_kept':zkept,'other_input_XZ_bits_kept':otherxz,'known_input_bits_unchanged':True,'random_initial_word_scope':'fixed seeded word per array, same initial pattern at every unwritten address; real source writes remain in the frozen prepared stimulus','applies_to':'P simulation only, never F/probe/gold or recorded VCD'}
