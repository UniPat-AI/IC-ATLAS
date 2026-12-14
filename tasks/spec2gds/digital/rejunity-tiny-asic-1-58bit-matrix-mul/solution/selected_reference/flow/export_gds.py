import pya

tech = pya.Technology()
tech.load('/app/pdk/sky130hd.lyt')
options = tech.load_layout_options
options.lefdef_config.lef_files = [
    '/app/pdk/lef/sky130_fd_sc_hd.tlef',
    '/app/pdk/lef/sky130_fd_sc_hd_merged.lef',
]
layout = pya.Layout()
layout.read('/app/out/6_final.def', options)
top = layout.cell('tt_um_rejunity_1_58bit')
for cell in layout.each_cell():
    if cell.name.startswith('sky130_fd_sc_hd__'):
        cell.clear()
layout.read('/app/pdk/gds/sky130_fd_sc_hd.gds')
                                                                              
for number in range(67, 73):
    pin_layer = layout.find_layer(number, 16)
    if pin_layer is not None:
        top.shapes(layout.layer(number, 20)).insert(top.shapes(pin_layer))
for index in top.called_cells():
    cell = layout.cell(index)
    if cell.is_empty():
        raise RuntimeError('Missing geometry for ' + cell.name)
save = pya.SaveLayoutOptions()
save.select_cell(top.cell_index())
layout.write('/app/out/6_final.gds', save)
print('GDS export complete: ' + top.name)
