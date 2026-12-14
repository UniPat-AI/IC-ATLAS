import pya
print([n for n in dir(pya.Netlist) if not n.startswith('_')])
print([n for n in dir(pya.NetlistSpiceWriter) if not n.startswith('_')])
print(pya.Circuit.join_nets.__doc__)
print(pya.Circuit.flatten_subcircuit.__doc__)
