# klayout -b -rd lvsdb=<file> -r /app/flow/lvsdiag.rb : summarize LVS mismatches
lvs = RBA::LayoutVsSchematic::new
lvs.read($lvsdb)
xref = lvs.xref
n = 0
xref.each_circuit_pair do |cp|
  st = cp.status
  next if st == RBA::NetlistCrossReference::Match
  a = cp.first ? cp.first.name : "-"
  b = cp.second ? cp.second.name : "-"
  puts "CIRCUIT #{a} <-> #{b}: #{st}"
  xref.each_net_pair(cp) do |np|
    next if np.status == RBA::NetlistCrossReference::Match
    puts "  net #{np.first ? np.first.expanded_name : '-'} <-> #{np.second ? np.second.expanded_name : '-'} #{np.status}"
    n += 1; break if n > 30
  end
  xref.each_device_pair(cp) do |dp|
    next if dp.status == RBA::NetlistCrossReference::Match
    puts "  dev #{dp.first ? dp.first.expanded_name : '-'} <-> #{dp.second ? dp.second.expanded_name : '-'} #{dp.status}"
    n += 1; break if n > 60
  end
  xref.each_subcircuit_pair(cp) do |sp|
    next if sp.status == RBA::NetlistCrossReference::Match
    puts "  sub #{sp.first ? sp.first.expanded_name + ':' + sp.first.circuit_ref.name : '-'} <-> #{sp.second ? sp.second.expanded_name + ':' + sp.second.circuit_ref.name : '-'} #{sp.status}"
    n += 1; break if n > 90
  end
end
