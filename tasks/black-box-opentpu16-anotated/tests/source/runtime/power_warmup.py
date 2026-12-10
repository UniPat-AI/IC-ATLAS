"""Fixed real-pin power setup; no state writes, candidate inspection, or P math."""
from pathlib import Path
from decimal import Decimal
import hashlib,json
HERE=Path(__file__).resolve().parent
PREFIX_SHA='6c127328c9b68799e73c0a86f4e90082bdac358a4cedac7b0ebbbc6e329d4d9d'
PREFIX_ROWS=4676
def sha(path):
 with Path(path).open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def ref(path):return dict(path=str(Path(path).resolve(strict=True)),sha256=sha(path))
def need(ok,reason):
 if not ok:raise ValueError(reason)
def policy(path):
 p=json.loads(Path(path).read_text())
 need(p.get('format')=='chip-fixed-real-pin-power-prefix-policy-v1'and p.get('prefix_rows')==PREFIX_ROWS and p.get('prefix_sha256')==PREFIX_SHA and p.get('row_step_ns')==25 and p.get('input_bits')==2035,'fixed warmup policy identity differs')
 need([s['id']for s in p['segments']]==['layer_n255_none','weightfifo_5t_SSSSS']and [s['rows']for s in p['segments']]==[2466,2210],'fixed complete prefix segments differ')
 return p
def pieces(p):
 for segment in p['segments']:
  yield from segment['inputs']
def digest_inputs(items,*,output=None,register=None):
 digest=hashlib.sha256();rows=0
 for item in items:
  source=register(item)if register else Path(item['path']).resolve(strict=True)
  actual=hashlib.sha256();size=0;pending=b''
  with source.open('rb')as stream:
   for block in iter(lambda:stream.read(65536),b''):
    actual.update(block);digest.update(block);size+=len(block)
    if output is not None:output.write(block)
    pending+=block;lines=pending.split(b'\n');pending=lines.pop()
    for line in lines:
     need(len(line)==2035 and not set(line)-set(b'01xz'),'warmup input row differs')
     rows+=1
  need(not pending and actual.hexdigest()==item['sha256']and size==item['bytes'],'warmup source input bytes differ')
 return digest.hexdigest(),rows
def window(p,case_id,measured):
 rows=[r for r in p['windows']if r['id']==case_id];need(len(rows)==1,'unplanned warmup target')
 original=rows[0]['original_window'];expected=rows[0]['new_window'];shift=25*PREFIX_ROWS*1000000
 need(measured==expected and Decimal(str(original['time_unit_s']))==Decimal('1e-15')and Decimal(str(measured['time_unit_s']))==Decimal('1e-15')and all(measured[k]==original[k]+shift for k in ['start_tick','end_tick']),'warmup changed relative measurement window')
 return original
def prepare(case,planned,directory,*,policy_path=None):
 path=Path(policy_path or HERE/'power-warmup-policy.json');p=policy(path)
 need(case['name']==planned['id']==planned['functional_case_id'],'warmup case selection differs')
 original_window=window(p,case['name'],planned['window'])
 setup=Path(case['setup']['path']);need(sha(setup)==case['setup']['sha256']and case['setup_rows']==1,'original real setup changed')
 destination=Path(directory)/'power-setup.bits'
 with destination.open('xb')as stream:
  prefix_sha,prefix_rows=digest_inputs(list(pieces(p)),output=stream)
  need(prefix_sha==PREFIX_SHA and prefix_rows==PREFIX_ROWS,'fixed prefix digest/rows differ')
  setup_item=dict(case['setup'],bytes=setup.stat().st_size)
  _,setup_rows=digest_inputs([setup_item],output=stream)
 need(setup_rows==case['setup_rows'],'original setup rows differ')
 destination.chmod(0o444)
 proof=dict(format='chip-fixed-real-pin-power-warmup-v1',rule_module=ref(__file__),policy=ref(path),prefix_sha256=prefix_sha,prefix_rows=prefix_rows,prepared_setup=ref(destination),prepared_setup_rows=prefix_rows+setup_rows,original_setup=case['setup'],original_setup_rows=setup_rows,actual_driven_rows=prefix_rows+case['driven_rows'],measurement_shift_ns=25*prefix_rows,original_window=original_window,measurement_window=planned['window'])
 (Path(directory)/'power-warmup.json').write_text(json.dumps(proof,indent=2,sort_keys=True)+'\n')
 return dict(case,setup=proof['prepared_setup'],setup_rows=proof['prepared_setup_rows'],driven_rows=proof['actual_driven_rows']),proof
def verify(reader,proof,case_id,original_setup,original_setup_rows,original_driven_rows,measured_window,*,policy_sha):
 """Re-derive the complete actual setup from immutable ordinary input bytes."""
 p=policy(reader.path(proof['policy'],policy_sha));old_window=window(p,case_id,measured_window)
 need(proof.get('format')=='chip-fixed-real-pin-power-warmup-v1'and proof.get('prefix_rows')==PREFIX_ROWS and proof.get('prefix_sha256')==PREFIX_SHA,'power warmup proof identity differs')
 prefix_sha,prefix_rows=digest_inputs(list(pieces(p)),register=reader.path)
 need(prefix_sha==PREFIX_SHA and prefix_rows==PREFIX_ROWS,'independent prefix input digest differs')
 original=reader.path(original_setup);setup_item=dict(original_setup,bytes=original.stat().st_size)
 complete_sha,rows=digest_inputs(list(pieces(p))+[setup_item],register=reader.path)
 actual=reader.path(proof['prepared_setup'])
 need(sha(actual)==complete_sha and actual.stat().st_size==rows*2036 and rows==PREFIX_ROWS+original_setup_rows,'actual complete prefix/setup stream differs')
 need(proof['original_setup']==original_setup and proof['original_setup_rows']==original_setup_rows and proof['prepared_setup_rows']==rows and proof['actual_driven_rows']==PREFIX_ROWS+original_driven_rows and proof['measurement_shift_ns']==25*PREFIX_ROWS and proof['original_window']==old_window and proof['measurement_window']==measured_window,'actual warmup counts/window binding differs')
 return actual,rows,PREFIX_ROWS+original_driven_rows
