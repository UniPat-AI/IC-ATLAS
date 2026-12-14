                                                                             
                                                                         
import pya

P = "/app/pdk"
tech = pya.Technology()
tech.load(P + "/sky130hd.lyt")
opt = tech.load_layout_options
opt.lefdef_config.lef_files = [P + "/lef/sky130_fd_sc_hd.tlef", P + "/lef/sky130_fd_sc_hd_merged.lef"]
opt.lefdef_config.macro_resolution_mode = 1

ly = pya.Layout()
ly.read(in_def, opt)
top = ly.top_cells()[0]
for c in ly.each_cell():
    if c.cell_index() != top.cell_index() and not c.name.startswith("VIA") and not c.name.startswith("via"):
        c.clear()
ly.read(P + "/gds/sky130_fd_sc_hd.gds")
missing = []
for ci in top.each_child_cell():
    c = ly.cell(ci)
    if c.is_empty() and not c.name.startswith("VIA"):
        missing.append(c.name)
if missing:
    print("WARNING: empty cells:", sorted(set(missing))[:20])
for c in ly.top_cells():
    if c.cell_index() != top.cell_index():
        c.prune_cell()
ly.write(out_gds)
print("wrote", out_gds, "top", top.name)
