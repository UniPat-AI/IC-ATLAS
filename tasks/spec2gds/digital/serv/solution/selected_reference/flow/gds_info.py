import pya
ly=pya.Layout()
ly.read('/app/out/6_final.gds')
top=ly.top_cell()
for li in ly.layer_indices():
    texts=[s.text.string for s in top.shapes(li).each() if s.is_text()]
    if texts: print(ly.get_info(li),len(texts),texts[:20])
print('taps',[(c.name,c.bbox().to_s()) for c in ly.each_cell() if 'tap' in c.name])
for name in ['sky130_fd_sc_hd__inv_1','sky130_fd_sc_hd__tapvpwrvgnd_1']:
    cell=ly.cell(name)
    for li in ly.layer_indices():
        if ly.get_info(li).layer in (235,236):
            print(name,ly.get_info(li),cell.shapes(li).size(),cell.bbox_per_layer(li).to_s())
