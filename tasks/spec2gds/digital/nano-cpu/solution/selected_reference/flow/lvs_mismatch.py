import collections
import os
import pya

def field(obj,name):
    value=getattr(obj,name)
    return value() if callable(value) else value

out=os.environ.get('NANO_OUT','/app/out')
database=pya.LayoutVsSchematic()
database.read(out+'/device.lvsdb')
xref=database.xref()
for pair in xref.each_circuit_pair():
    a,b=pair.first(),pair.second()
    if not a or not b:
        continue
    print('CIRCUIT',a.name,b.name,str(pair.status()))
    for kind in ('net','device','pin'):
        pairs=list(getattr(xref,'each_'+kind+'_pair')(a))
        print(kind,dict(collections.Counter(str(p.status()) for p in pairs)))
        bad=[p for p in pairs if str(p.status())!='Match']
        for p in bad[:30]:
            detail=[]
            for obj in (p.first(),p.second()):
                if obj is None:
                    detail.append(None)
                elif kind=='device':
                    detail.append((field(obj,'name'),field(field(obj,'device_class'),'name')))
                else:
                    detail.append(field(obj,'name'))
            print('MISMATCH',kind,str(p.status()),detail)
