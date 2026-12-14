# Summarise a KLayout .lvsdb: print every non-matching circuit/net/pin/device.
l = RBA::LayoutVsSchematic.new
l.read($lvsdb)
x = l.xref
bad = 0
x.each_circuit_pair do |cp|
  a = cp.first; b = cp.second
  nm = (a || b).name
  next if cp.status == RBA::NetlistCrossReference::Match
  puts "CIRCUIT #{nm} #{cp.status}"
  bad += 1
  x.each_pin_pair(cp) { |p| puts "  pin #{p.first && p.first.expanded_name} | #{p.second && p.second.expanded_name} #{p.status}" if p.status != RBA::NetlistCrossReference::Match }
  x.each_net_pair(cp) { |p| puts "  net #{p.first && p.first.expanded_name} | #{p.second && p.second.expanded_name} #{p.status}" if p.status != RBA::NetlistCrossReference::Match }
  x.each_device_pair(cp) { |p| puts "  dev #{p.first && p.first.expanded_name} | #{p.second && p.second.expanded_name} #{p.status}" if p.status != RBA::NetlistCrossReference::Match }
  x.each_subcircuit_pair(cp) { |p| puts "  sub #{p.first && p.first.expanded_name} | #{p.second && p.second.expanded_name} #{p.status}" if p.status != RBA::NetlistCrossReference::Match }
end
puts "LVS mismatching circuits: #{bad}"
