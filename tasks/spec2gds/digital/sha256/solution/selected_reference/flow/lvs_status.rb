# Print the LVS cross-reference status of the top circuit.
# Run: klayout -b -rd lvsdb=6_lvs.lvsdb -r lvs_status.rb
l = RBA::LayoutVsSchematic::new
l.read($lvsdb)
l.xref.each_circuit_pair do |cp|
  next unless cp.first && cp.first.name == "sha256"
  st = cp.status == RBA::NetlistCrossReference::Match ? "MATCH" : "MISMATCH (#{cp.status})"
  puts "top sha256: #{st}"
end
