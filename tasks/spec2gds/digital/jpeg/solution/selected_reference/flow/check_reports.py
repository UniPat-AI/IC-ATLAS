"""Reject failed physical checks even when a tool returned exit status zero."""
import json
import os
import xml.etree.ElementTree as ET
from pathlib import Path

result = Path(os.environ.get('RESULT_DIR', '/app/out'))
if 'VIOLATED' in (result/'drv.rpt').read_text():
    raise RuntimeError('Electrical design-rule violations remain')
if 'PASS final ODB' not in (result/'verify_odb.log').read_text():
    raise RuntimeError('Final database checks did not pass')
if (result/'final_route_drc.rpt').stat().st_size:
    raise RuntimeError('The final ODB has routing DRC violations')
items = ET.parse(result/'drc.lyrdb').findall('.//items/item')
if items:
    raise RuntimeError(f'DRC has {len(items)} violations')
lvs = (result/'lvs.log').read_text()
if 'INFO : Congratulations! Netlists match.' not in lvs or "ERROR : Netlists don't match" in lvs:
    raise RuntimeError('LVS did not pass')
continuity = json.loads((result/'continuity.json').read_text())
if continuity['errors'] or continuity['no_geometry']:
    raise RuntimeError('Terminal continuity or coverage failed')
gates = (result/'gates.log').read_text()
if 'PASS' not in gates or 'FATAL' in gates:
    raise RuntimeError('Gate simulation did not pass')
print('PASS: gate simulation, BEOL/off-grid DRC, device LVS, and geometric continuity')
