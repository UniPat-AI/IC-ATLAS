import pya
from collections import Counter
lvs=pya.LayoutVsSchematic()
lvs.read('/app/out/lvs_report.lvsdb')
for pair in lvs.xref().each_circuit_pair():
    print('PAIR',pair.first().name if pair.first() else None,pair.second().name if pair.second() else None,pair.status())
    if pair.status()!=pya.NetlistCrossReference.Match:
        for pin in lvs.xref().each_pin_pair(pair):
            if pin.status()!=pya.NetlistCrossReference.Match:
                print(' pin',pin.first().name() if pin.first() else None,pin.second().name() if pin.second() else None,pin.status())
        nets=list(lvs.xref().each_net_pair(pair))
        print('NETS',Counter(str(n.status()) for n in nets))
        for n in nets:
            if n.status()!=pya.NetlistCrossReference.Match:
                print('net',n.first().name if n.first() else None,n.second().name if n.second() else None,n.status())
        devices=list(lvs.xref().each_device_pair(pair))
        print('DEVICES',Counter(str(d.status()) for d in devices))
        for d in devices:
            if d.status()!=pya.NetlistCrossReference.Match:
                for side,dev in [('layout',d.first()),('schematic',d.second())]:
                    if dev:
                        print('device',side,dev.name,dev.device_class().name,
                            [(p.name,dev.parameter(p.id())) for p in dev.device_class().parameter_definitions()],
                            [(t.name,dev.net_for_terminal(t.id()).name if dev.net_for_terminal(t.id()) else None) for t in dev.device_class().terminal_definitions()])
print('ERRORS',list(lvs.each_error()))
