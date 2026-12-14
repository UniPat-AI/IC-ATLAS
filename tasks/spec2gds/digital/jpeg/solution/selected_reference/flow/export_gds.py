"""Merge the routed DEF with the trusted standard-cell GDS."""
import pya
import os

result = os.environ.get('RESULT_DIR', '/app/out')

tech = pya.Technology()
tech.load('/app/pdk/sky130hd.lyt')
opts = tech.load_layout_options
cfg = opts.lefdef_config
cfg.lef_files = ['/app/pdk/lef/sky130_fd_sc_hd.tlef', '/app/pdk/lef/sky130_fd_sc_hd_merged.lef']
opts.lefdef_config = cfg
layout = pya.Layout()
layout.read(result+'/6_final.def', opts)
top = layout.cell('jpeg_encoder')
for cell in layout.each_cell():
    if cell.name.startswith('sky130_fd_sc_hd__'):
        cell.clear()
layout.read('/app/pdk/gds/sky130_fd_sc_hd.gds')
                                                                         
                                                                 
for layer in range(67,73):
    top.shapes(layout.layer(layer,20)).insert(pya.Region(top.shapes(layout.layer(layer,16))))
                                                                         
                                                                        
boundary=pya.Region(top.shapes(layout.layer(235,4)))
top.shapes(layout.layer(236,0)).insert(boundary)
for ci in top.called_cells():
    cell = layout.cell(ci)
    if cell.is_empty():
        raise RuntimeError('Empty referenced cell: '+cell.name)
save = pya.SaveLayoutOptions()
save.select_cell(top.cell_index())
layout.write(result+'/6_final.gds', save)
print('Wrote '+result+'/6_final.gds')
