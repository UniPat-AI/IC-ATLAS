import os
import pya
lvs=pya.LayoutVsSchematic()
lvs.read(os.environ.get('LVS_DB','/app/alternate/lvs_report.lvsdb'))
for pair in lvs.xref().each_circuit_pair():
    if str(pair.status()) != 'Match':
        print('PAIR',pair.first().name if pair.first() else None,pair.second().name if pair.second() else None,pair.status())
print(pya.NetlistCrossReference.each_net_pair.__doc__)
print(pya.NetlistCrossReference.each_pin_pair.__doc__)
