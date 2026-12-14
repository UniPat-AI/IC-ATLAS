import os
import pya

lvs=pya.LayoutVsSchematic()
lvs.read(os.environ.get('LVS_DB','/app/alternate/lvs_report.lvsdb'))
xref=lvs.xref()
def desc(x):
    if x is None: return None
    try: return x.expanded_name()
    except AttributeError:
        try: return x.name
        except AttributeError: return str(x)
for pair in xref.each_circuit_pair():
    if str(pair.status()) == 'Match': continue
    print('CIRCUIT',desc(pair.first()),desc(pair.second()),pair.status())
    for method in ['each_net_pair','each_pin_pair','each_device_pair','each_subcircuit_pair']:
        count=0
        for item in getattr(xref,method)(pair):
            if str(item.status()) == 'Match': continue
            count+=1
            if count<25: print(method,desc(item.first()),desc(item.second()),item.status())
        print(method,'mismatches',count)
