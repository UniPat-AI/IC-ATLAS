"""Rebuild and check all signoff views from the final ODB."""
from pathlib import Path
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET

OUT=Path(os.environ.get('EDB_OUT_DIR', '/app/out')).resolve()
OR='/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad'

def run(args,log):
    print('Running',' '.join(args),flush=True)
    with (OUT/log).open('w') as output:
        subprocess.run(args,stdout=output,stderr=subprocess.STDOUT,check=True,cwd=OUT)

def export():
    run([OR,'-exit','/app/flow/check_final.tcl'],'check_final.log')
    run(['klayout','-b','-r','/app/flow/stream_out.py'],'stream.log')

export()
run(['klayout','-b','-r','/app/flow/plan_metal_patches.py'],'patch_plan.log')
if json.loads((OUT/'metal_patches.json').read_text()):
    run([OR,'-python','/app/flow/apply_metal_patches.py'],'patch_apply.log')
    export()
run(['python3','/app/flow/prepare_lvs.py'],'prepare_lvs.log')
run(['klayout','-b','-rd',f'in_gds={OUT}/6_final.gds','-rd',f'report_file={OUT}/drc.lyrdb',
     '-r','/app/pdk/drc/sky130hd.lydrc'],'drc.log')
items=ET.parse(OUT/'drc.lyrdb').findall('.//item')
if items: raise RuntimeError(f'GDS DRC has {len(items)} violations')
run(['klayout','-b','-rd',f'in_gds={OUT}/6_final.gds','-rd',f'cdl_file={OUT}/lvs_reference.cir',
     '-rd',f'target_netlist={OUT}/extracted.cir','-r',str(OUT/'device_lvs.lvs')],'lvs.log')
if 'Netlists match.' not in (OUT/'lvs.log').read_text(): raise RuntimeError('Device LVS mismatch')
sta=(OUT/'check_final.log').read_text()
hold=float(re.search(r'worst slack min\s+([-\d.]+)',sta)[1])
if hold<0: raise RuntimeError(f'Hold slack {hold}')
if 'VIOLATED' in (OUT/'final_drv.rpt').read_text(): raise RuntimeError('Electrical limit violation')
print('Final ODB passed route, placement, antenna, power continuity, extraction, hold, electrical limits, GDS DRC and device LVS.',flush=True)
