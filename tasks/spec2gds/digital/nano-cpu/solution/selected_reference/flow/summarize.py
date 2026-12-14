import hashlib
import json
import math
import os
from pathlib import Path
import re

out=Path(os.environ.get('NANO_OUT','/app/out'))
check=(out/'check.log').read_text()
power=(out/'power.log').read_text()
activity=(out/'activity.log').read_text()

def value(pattern,text):
    match=re.search(pattern,text,re.MULTILINE)
    if match is None:
        raise RuntimeError('Missing measurement: '+pattern)
    number=float(match.group(1))
    if not math.isfinite(number):
        raise RuntimeError('Nonfinite measurement: '+pattern)
    return number

result={
    'die_area_um2':value(r'^DIE_AREA_UM2 (\S+)',check),
    'period_ns':value(r'^EXTRACTED_PERIOD_NS (\S+)',check),
    'hold_slack_ns':value(r'^HOLD_SLACK_NS (\S+)',check),
    'activity_power_w':value(r'^Total\s+\S+\s+\S+\s+\S+\s+(\S+)',power),
    'mean_program_cycles':value(r'ACTIVITY: 128 programs, \d+ clocks, mean (\S+)',activity),
    'odb_sha256':hashlib.sha256((out/'6_final.odb').read_bytes()).hexdigest(),
}
for key in ('die_area_um2','period_ns','activity_power_w','mean_program_cycles'):
    if result[key]<=0:
        raise RuntimeError('Nonpositive measurement: '+key)
(out/'local_metrics.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(result,indent=2))
