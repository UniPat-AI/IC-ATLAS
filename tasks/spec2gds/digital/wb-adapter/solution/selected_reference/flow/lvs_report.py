import pya, sys
lvs = pya.LayoutVsSchematic()
lvs.read(lvsdb)
xref = lvs.xref()
for cp in xref.each_circuit_pair():
    a, b = cp.first(), cp.second()
    st = cp.status()
    print("circuit", a.name if a else None, b.name if b else None, st)
    if a and b and a.name == "wb_adapter" or (a and a.name=="wb_adapter"):
        n=0
        for np_ in xref.each_net_pair(cp):
            if np_.status() != pya.NetlistCrossReference.Match:
                print("  net", np_.first().expanded_name() if np_.first() else None, np_.second().expanded_name() if np_.second() else None, np_.status()); n+=1
                if n>30: break
        n=0
        for dp in xref.each_subcircuit_pair(cp):
            if dp.status() != pya.NetlistCrossReference.Match:
                print("  sc", dp.first().expanded_name() if dp.first() else None, dp.second().expanded_name() if dp.second() else None, dp.status()); n+=1
                if n>30: break
        for pp in xref.each_pin_pair(cp):
            if pp.status() != pya.NetlistCrossReference.Match:
                print("  pin", pp.first().expanded_name() if pp.first() else None, pp.second().expanded_name() if pp.second() else None, pp.status())
