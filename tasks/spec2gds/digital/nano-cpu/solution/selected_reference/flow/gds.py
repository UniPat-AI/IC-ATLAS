import pya
import os

out_dir = os.environ.get('NANO_OUT', '/app/out')
layout = pya.Layout()
tech = pya.Technology()
tech.load('/app/pdk/sky130hd.lyt')
options = tech.load_layout_options
options.lefdef_config.lef_files = ['/app/pdk/lef/sky130_fd_sc_hd.tlef', '/app/pdk/lef/sky130_fd_sc_hd_merged.lef']
options.lefdef_config.read_lef_with_def = False
options.lefdef_config.produce_blockages = True
options.lefdef_config.produce_obstructions = True
layout.read(out_dir + '/6_final.def', options)
top = layout.cell('Nano_cpu')
if top is None:
    raise RuntimeError('Missing top cell')
for layer_number in range(67,73):
    pin_layer=layout.find_layer(layer_number,16)
    if pin_layer is not None:
        drawing_layer=layout.layer(layer_number,20)
        for shape in list(top.shapes(pin_layer).each()):
            if not shape.is_text():
                top.shapes(drawing_layer).insert(shape)
for cell in layout.each_cell():
    if cell.name.startswith('sky130_fd_sc_hd__'):
        cell.clear()
layout.read('/app/pdk/gds/sky130_fd_sc_hd.gds')
for cell in list(layout.top_cells()):
    if cell.name != 'Nano_cpu':
        layout.delete_cell(cell.cell_index())
save_options = pya.SaveLayoutOptions()
save_options.select_cell(top.cell_index())
layout.write(out_dir + '/6_final.gds', save_options)
print('GDS written:', top.bbox())
