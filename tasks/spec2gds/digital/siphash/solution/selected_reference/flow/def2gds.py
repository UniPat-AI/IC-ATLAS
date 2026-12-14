                                                          
import pya

tech = pya.Technology()
tech.load("/app/pdk/sky130hd.lyt")
opts = tech.load_layout_options
opts.lefdef_config.lef_files = ["/app/pdk/lef/sky130_fd_sc_hd.tlef",
                                "/app/pdk/lef/sky130_fd_sc_hd_merged.lef"]
opts.lefdef_config.read_lef_with_def = False

layout = pya.Layout()
layout.read(in_def, opts)
top = layout.top_cell()

                                                                      
for c in layout.each_cell():
    if c.cell_index() != top.cell_index() and not c.name.startswith("VIA"):
        c.clear()
layout.read("/app/pdk/gds/sky130_fd_sc_hd.gds")

missing = []
for c in layout.each_cell():
    if c.cell_index() != top.cell_index() and c.is_empty() and not c.name.startswith("VIA"):
        missing.append(c.name)
if missing:
    print("MISSING CELLS:", missing)

for t in list(layout.top_cells()):
    if t.cell_index() != top.cell_index():
        t.prune_cell()                                          

layout.write(out_gds)
print("wrote", out_gds)
