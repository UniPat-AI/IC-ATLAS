import csv
import os
import pya

out_dir=os.environ.get('NANO_OUT','/app/out')
database=pya.LayoutVsSchematic()
database.read(out_dir+'/device.lvsdb')
xref=database.xref()
top=next(pair for pair in xref.each_circuit_pair() if pair.first() and pair.first().name=='Nano_cpu')
layout,schematic=top.first(),top.second()

def names(circuit):
    result={}
    for net in circuit.each_net():
        for name in net.name.split(','):
            result[name.upper()]=net.name.upper()
    return result

layout_names,schematic_names=names(layout),names(schematic)
matches={pair.first().name.upper(): pair.second().name.upper()
         for pair in xref.each_net_pair(layout)
         if pair.first() and pair.second() and str(pair.status())=='Match'}
groups={}
with open(out_dir+'/port_nets.tsv') as stream:
    for name,net,count in csv.reader(stream,delimiter='\t'):
        groups.setdefault(net,[]).append((name.upper(),int(count)))
checked=0
for net,ports in groups.items():
    if not ports[0][1]:
        continue
    expected={schematic_names[name] for name,count in ports if name in schematic_names}
    if len(expected)!=1:
        raise RuntimeError('Ambiguous or absent schematic port net: '+net)
    expected=next(iter(expected))
    for name,count in ports:
        actual=layout_names.get(name)
        matched=matches.get(actual)
        if actual is None or matched!=expected:
            print('PORT_DETAIL',name,actual,matched,expected)
            raise RuntimeError('Port connectivity mismatch: '+name)
        checked+=1
print('Explicitly checked connected top ports:',checked)
