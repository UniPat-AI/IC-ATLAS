import pya
db=pya.LayoutVsSchematic(); db.read(f)
xref=db.xref()
for cp in xref.each_circuit_pair():
  st=cp.status()
  if st!=pya.NetlistCrossReference.Match:
    print("circuit",cp.first().name if cp.first() else None, cp.second().name if cp.second() else None, st)
    n=0
    for np in xref.each_net_pair(cp):
      if np.status()!=pya.NetlistCrossReference.Match:
        if n<15: print(" net",np.first().name if np.first() else None, np.second().name if np.second() else None, np.status())
        n+=1
    print(" bad nets",n)
    n=0
    for pp in xref.each_pin_pair(cp):
      if pp.status()!=pya.NetlistCrossReference.Match:
        print(" pin",pp.first().name() if pp.first() else None, pp.second().name() if pp.second() else None, pp.status()); n+=1
    for dp in xref.each_subcircuit_pair(cp):
      if dp.status()!=pya.NetlistCrossReference.Match:
        n+=1
    print(" bad subckt/pins",n)
