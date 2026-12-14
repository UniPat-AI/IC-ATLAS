                                                                                         
                                                                    
import pya

tech = pya.Technology()
tech.load("/app/pdk/sky130hd.lyt")
opt = tech.load_layout_options
opt.lefdef_config.macro_resolution_mode = 1
opt.lefdef_config.lef_files = ["/app/pdk/lef/sky130_fd_sc_hd.tlef",
                               "/app/pdk/lef/sky130_fd_sc_hd_merged.lef"]

layout = pya.Layout()
layout.read(in_def, opt)
top = layout.top_cell()

                                                   
cells = pya.Layout()
cells.read("/app/pdk/gds/sky130_fd_sc_hd.gds")
missing = []
for ci in list(top.each_child_cell()):
    c = layout.cell(ci)
    src = cells.cell(c.name)
    if src is None:
        if not c.name.startswith("VIA_"):
            missing.append(c.name)
        continue
    c.clear()
    c.copy_tree(src)
if missing:
    print("MISSING GDS cells:", missing)

layout.write(out_gds)
print("wrote", out_gds)
