import pya
db=pya.LayoutVsSchematic(); db.read(f)
xref=db.xref()
for cp in xref.each_circuit_pair():
  if cp.status()==pya.NetlistCrossReference.Match: continue
  n=0
  for sp in xref.each_subcircuit_pair(cp):
    if sp.status()!=pya.NetlistCrossReference.Match and n<10:
      a,b=sp.first(),sp.second()
      print("sub", a.expanded_name() if a else None, a.circuit_ref().name if a else "", "|", b.expanded_name() if b else None, b.circuit_ref().name if b else "", sp.status()); n+=1
  m=0
  for np in xref.each_net_pair(cp):
    if np.status()!=pya.NetlistCrossReference.Match and m<6:
      a,b=np.first(),np.second()
      print("net", a.expanded_name() if a else None, a.pin_count()+a.subcircuit_pin_count() if a else "", "|", b.expanded_name() if b else None, b.pin_count()+b.subcircuit_pin_count() if b else ""); m+=1
