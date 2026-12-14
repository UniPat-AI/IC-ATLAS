import pya
lvs = pya.LayoutVsSchematic()
lvs.read('/app/out/lvs.lvsdb')
xref = lvs.xref()
for pair in xref.each_circuit_pair():
    print('CIRCUIT', pair.first().name if pair.first() else None, pair.second().name if pair.second() else None,
          pair.status())
    if pair.first() and pair.first().name == 'tt_um_rejunity_1_58bit':
        counts = {}
        for device in xref.each_device_pair(pair):
            status = str(device.status())
            counts[status] = counts.get(status, 0) + 1
            if status not in ('Match', 'MatchWithWarning'):
                for label, item in [('layout', device.first()), ('reference', device.second())]:
                    if item:
                        cls = item.device_class()
                        print('DEVICE', status, label, item.name, cls.name,
                              [(p.name, item.parameter(p.id())) for p in cls.parameter_definitions()],
                              [(t.name, item.net_for_terminal(t.id()).name) for t in cls.terminal_definitions()])
        print('Device status counts:', counts)
        counts = {}
        for net in xref.each_net_pair(pair):
            status = str(net.status())
            counts[status] = counts.get(status, 0) + 1
            if status not in ('Match', 'MatchWithWarning'):
                print('NET', status, net.first().name if net.first() else '-', net.second().name if net.second() else '-')
        print('Net status counts:', counts)
