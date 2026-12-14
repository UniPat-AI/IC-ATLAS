import pathlib
import math
import re
import xml.etree.ElementTree as ET

out = pathlib.Path('/app/out')
assert 'PASS:' in (out / 'gate_sim.log').read_text(), 'Gate simulation failed'
for test in ('rtl_sim', 'rtl_stress', 'rtl_powerup', 'rtl_reset', 'gate_stress', 'gate_reset'):
    assert 'PASS:' in (out / f'{test}.log').read_text(), f'{test} failed'
assert not list(ET.parse(out / 'drc.lyrdb').getroot().find('items')), 'GDS DRC violations'
assert 'Netlists match.' in (out / 'lvs.log').read_text(), 'LVS mismatch'
assert not (out / 'drv.rpt').read_text().strip(), 'Electrical violations'
measure = (out / 'measure.log').read_text()
assert 'ODB physical checks passed' in measure, 'ODB physical checks failed'
setup = float(re.search(r'worst slack max ([-.\d]+)', measure)[1])
hold = float(re.search(r'worst slack min ([-.\d]+)', measure)[1])
area = float(re.search(r'physical cells: ([.\d]+)', measure)[1])
power = float(re.search(r'^Total\s+\S+\s+\S+\s+\S+\s+(\S+)', measure, re.M)[1])
assert hold >= 0, 'Hold violation'
assert all(math.isfinite(value) for value in (setup, hold, area, power)), 'Nonfinite measurement'
assert area > 0 and power > 0 and 20 - setup > 0, 'Invalid measurement'
print(f'LOCAL PASS: placed area={area:.2f} um^2, effective period={20-setup:.2f} ns, activity power={power*1000:.3f} mW, hold slack={hold:.2f} ns')
