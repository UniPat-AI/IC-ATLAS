                                                                                 
                                                                             
import pya

tech_file = "/app/pdk/sky130hd.lyt"
lefs = ["/app/pdk/lef/sky130_fd_sc_hd.tlef", "/app/pdk/lef/sky130_fd_sc_hd_merged.lef"]
cell_gds = ["/app/pdk/gds/sky130_fd_sc_hd.gds"]

tech = pya.Technology()
tech.load(tech_file)
opts = tech.load_layout_options
opts.lefdef_config.lef_files = lefs
opts.lefdef_config.read_lef_with_def = False

main = pya.Layout()
main.read(in_def, opts)
top_idx = main.cell(design).cell_index()

for c in main.each_cell():
    if c.cell_index() != top_idx and not c.name.startswith("VIA_") and not c.name.endswith("_DEF_FILL"):
        c.clear()

for g in cell_gds:
    main.read(g)

out = pya.Layout()
out.dbu = main.dbu
top = out.create_cell(design)
top.copy_tree(main.cell(design))

missing = 0
for c in out.each_cell():
    if c.is_empty() and c.name != design:
        missing += 1
        print("[ERROR] cell %s has no GDS layout" % c.name)
out.write(out_file)
print("def2stream: wrote %s (missing=%d)" % (out_file, missing))
