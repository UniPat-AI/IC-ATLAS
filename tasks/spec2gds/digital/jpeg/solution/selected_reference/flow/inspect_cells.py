import pya
layout=pya.Layout()
layout.read('/app/pdk/gds/sky130_fd_sc_hd.gds')
for name in ['sky130_fd_sc_hd__tap_1','sky130_fd_sc_hd__tap_2','sky130_fd_sc_hd__tapvgnd2_1','sky130_fd_sc_hd__tapvgnd_1','sky130_fd_sc_hd__tapvpwrvgnd_1','sky130_fd_sc_hd__fill_1','sky130_fd_sc_hd__conb_1','sky130_fd_sc_hd__inv_1']:
    cell=layout.cell(name)
    print(name)
    for layer,datatype in [(236,0),(65,44),(94,20),(93,44),(64,20),(64,59),(122,16)]:
        region=pya.Region(cell.begin_shapes_rec(layout.layer(layer,datatype)))
        print(layer,datatype,'count',region.count(),'bbox',region.bbox(),'area',region.area())
    sub=pya.Region(cell.begin_shapes_rec(layout.layer(236,0)))
    tap=pya.Region(cell.begin_shapes_rec(layout.layer(65,44)))
    psdm=pya.Region(cell.begin_shapes_rec(layout.layer(94,20)))
    print('bulk/tap overlap', (sub&tap&psdm).area())
