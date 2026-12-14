                                                                                      
import pya
P = "/app/pdk"
tech = pya.Technology()
tech.load(P + "/sky130hd.lyt")
opt = tech.load_layout_options
opt.lefdef_config.lef_files = [P + "/lef/sky130_fd_sc_hd.tlef", P + "/lef/sky130_fd_sc_hd_merged.lef"]
opt.lefdef_config.read_lef_with_def = False
layout = pya.Layout()
layout.read(in_def, opt)
top = layout.cell("wb_adapter")
for c in layout.each_cell():
    if c.cell_index() != top.cell_index() and not c.name.startswith("VIA_"):
        c.clear()
layout.read(P + "/gds/sky130_fd_sc_hd.gds")
out = pya.Layout()
out.dbu = layout.dbu
t = out.create_cell("wb_adapter")
t.copy_tree(layout.cell("wb_adapter"))
out.write(out_gds)
print("wrote", out_gds)
