import pya
for name in ['__init__','make_layer','connect','extract_netlist','probe_net','shapes_of_net']:
    print(name, getattr(pya.LayoutToNetlist,name).__doc__)
layout=pya.Layout()
layout.read('/app/pdk/gds/sky130_fd_sc_hd.gds')
print('GDS layers:',[str(x) for x in layout.layer_infos()])
