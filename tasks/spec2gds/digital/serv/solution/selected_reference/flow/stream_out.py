"""Build GDS from this flow's DEF and the trusted cell layouts."""
import pya
import os
from pathlib import Path

out=Path(os.environ.get('EDB_OUT_DIR', '/app/out')).resolve()

tech=pya.Technology()
tech.load('/app/pdk/sky130hd.lyt')
opts=tech.load_layout_options
opts.lefdef_config.lef_files=['/app/pdk/lef/sky130_fd_sc_hd.tlef','/app/pdk/lef/sky130_fd_sc_hd_merged.lef']
opts.lefdef_config.read_lef_with_def=True
layout=pya.Layout()
layout.read(str(out/'6_final.def'),opts)
top=layout.cell('serv_synth_wrapper')
for cell in layout.each_cell():
    if cell.name.startswith('sky130_fd_sc_hd__'):
        cell.clear()
layout.read('/app/pdk/gds/sky130_fd_sc_hd.gds')
result=pya.Layout()
out_top=result.create_cell('serv_synth_wrapper')
out_top.copy_tree(top)
                                                                             
for layer in range(67,73):
    pins=result.find_layer(layer,16)
    if pins is not None:
        drawing=result.layer(layer,20)
        for shape in list(out_top.shapes(pins).each()):
            if shape.is_box(): out_top.shapes(drawing).insert(shape.box)
            elif shape.is_polygon(): out_top.shapes(drawing).insert(shape.polygon)
for cell in result.each_cell():
    if cell.is_empty():
        raise RuntimeError('Empty referenced cell: '+cell.name)
    if cell.name.startswith('sky130_fd_sc_hd__'):
                                                                             
        bulk=result.layer(236,0)
        cell.shapes(bulk).insert(cell.bbox())
result.write(str(out/'6_final.gds'))
print('GDS written:',len(list(result.each_cell())),'cells')
