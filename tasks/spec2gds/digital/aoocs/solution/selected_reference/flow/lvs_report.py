                                           
import pya
l = pya.LayoutVsSchematic()
l.read(lvsdb)
xref = l.xref()
for cp in xref.each_circuit_pair():
    a, b = cp.first(), cp.second()
    st = cp.status()
    print("circuit", a.name if a else None, b.name if b else None, st)
    if st == pya.NetlistCrossReference.Match or (a and a.name.startswith("sky130")): continue
    n = 0
    for np_ in xref.each_net_pair(cp):
        if np_.status() != pya.NetlistCrossReference.Match:
            n += 1
            if n <= 300:
                print("  net", np_.first().expanded_name() if np_.first() else None, np_.second().expanded_name() if np_.second() else None, np_.status())
    print("  bad nets", n)
    n = 0
    for dp in xref.each_device_pair(cp):
        if dp.status() != pya.NetlistCrossReference.Match:
            n += 1
    print("  bad devices", n)
    n = 0
    for sp in xref.each_subcircuit_pair(cp):
        if sp.status() != pya.NetlistCrossReference.Match:
            n += 1
            if n <= 300: print("  subckt", sp.first().expanded_name() if sp.first() else None, sp.second().expanded_name() if sp.second() else None, sp.status())
    print("  bad subckts", n)
