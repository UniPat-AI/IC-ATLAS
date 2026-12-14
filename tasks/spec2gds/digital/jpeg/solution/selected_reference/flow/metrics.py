"""Record local measurements with the exact routed-database digest."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import odb

result=Path(os.environ.get('RESULT_DIR','/app/out'))
db=odb.dbDatabase.create()
odb.read_db(db,str(result/'6_final.odb'))
block=db.getChip().getBlock()
scale=block.getDbUnitsPerMicron()
area=0
count=0
for inst in block.getInsts():
    master=inst.getMaster()
    kind=str(master.getType())
    if kind in ('CORE_SPACER','CORE_WELLTAP') or 'ENDCAP' in kind: continue
    area+=master.getWidth()*master.getHeight()/scale**2
    count+=1
timing=(result/'verify_odb.log').read_text()
wns=float(re.search(r'worst slack max\s+(-?[0-9.]+)',timing)[1])
hold=float(re.search(r'worst slack min\s+(-?[0-9.]+)',timing)[1])
sim=(result/'gates.log').read_text()
lat=float(re.search(r'average latency ([0-9.]+)',sim)[1])
power_text=(result/'power.log').read_text()
assert re.search(r'Annotated [1-9][0-9]* pin activities',power_text)
power=float(re.search(r'^Total\s+\S+\s+\S+\s+\S+\s+(\S+)',power_text,re.M)[1])
digest=hashlib.sha256()
with (result/'6_final.odb').open('rb') as odb_file:
    for chunk in iter(lambda: odb_file.read(1024*1024),b''): digest.update(chunk)
metrics={'odb_sha256':digest.hexdigest(),
         'cell_area_um2':area,'cell_count':count,'period_ns':7.0-wns,'hold_slack_ns':hold,
         'average_enabled_cycles':lat,'average_block_latency_ns':lat*(7.0-wns),
         'activity_power_w':power,'source':'Local testbench and fixed measurement SDC; not official scores'}
assert hold>=0
for key in ('cell_area_um2','period_ns','average_enabled_cycles','activity_power_w'):
    assert math.isfinite(metrics[key]) and metrics[key]>0
(result/'metrics.json').write_text(json.dumps(metrics,indent=2)+'\n')
print(json.dumps(metrics,indent=2))
