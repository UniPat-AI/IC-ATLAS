import json
import os
from pathlib import Path
import pya

out=Path(os.environ.get('NANO_OUT','/app/out'))
manifest=json.loads((out/'metal_manifest.json').read_text())
layout=pya.Layout()
layout.read(str(out/'6_final.gds'))
top=layout.cell('Nano_cpu')

def region(layer,datatype):
    index=layout.find_layer(layer,datatype)
    return pya.Region(top.begin_shapes_rec(index)) if index is not None else pya.Region()

parent={}
def group(net):
    parent.setdefault(net,net)
    if parent[net]!=net:
        parent[net]=group(parent[net])
    return parent[net]

for first,second in manifest['aliases']:
    parent[group(first)]=group(second)

def validate(include_body):
    extractor=pya.LayoutToNetlist('Nano_cpu',layout.dbu)
    poly=region(66,20)
    tap=region(65,44)
    layers={'poly':poly,'active':(region(65,20)-poly)|tap,
            'licon':region(66,44),'li1':region(67,20),'mcon':region(67,44)}
    connections=[('poly','licon'),('active','licon'),('licon','li1'),
                 ('li1','mcon'),('mcon','met1')]
    if include_body:
        nwell=region(64,20)
        layers.update({'nwell':nwell,'pwell':region(236,0)|region(235,4),
                       'ntap':tap&nwell&region(93,44),
                       'ptap':(tap-nwell)&region(94,20)})
        connections += [('nwell','ntap'),('pwell','ptap'),
                        ('ntap','licon'),('ptap','licon')]
    for index in range(1,6):
        layers['met'+str(index)]=region(67+index,20)
        if index<5:
            layers['via'+str(index)]=region(67+index,44)
            connections += [('met'+str(index),'via'+str(index)),
                            ('via'+str(index),'met'+str(index+1))]
    for name,geometry in layers.items():
        extractor.register(geometry,name)
        extractor.connect(geometry)
    for first,second in connections:
        extractor.connect(layers[first],layers[second])
    extractor.extract_netlist()

    expected_clusters={}
    cluster_expected={}
    errors=[]
    scale=1/(manifest['dbu']*layout.dbu)
    points=0
    checked=0
    for terminal,net,boxes in manifest['terminals']:
        expected=group(net)
        boxes=[box for box in boxes if box[0] in layers]
        if boxes:
            checked+=1
        for layer,x0,y0,x1,y1 in boxes:
            point=pya.Point(round((x0+x1)*scale/2),round((y0+y1)*scale/2))
            physical=extractor.probe_net(layers[layer],point)
            points+=1
            if physical is None:
                errors.append(['missing conductor',terminal,net,layer,str(point)])
                continue
            cluster=physical.cluster_id
            previous=expected_clusters.setdefault(expected,(cluster,terminal))
            if previous[0]!=cluster:
                errors.append(['open',terminal,net,cluster,previous])
            previous=cluster_expected.setdefault(cluster,(expected,terminal))
            if previous[0]!=expected:
                errors.append(['short',terminal,net,cluster,previous])
    return {'terminals':checked,'probe_points':points,
            'connected_net_groups':len(expected_clusters),'violations':len(errors),
            'details':errors[:100]}

                                                                                 
report={'metal':validate(False),'body_and_metal':validate(True)}
report['violations']=sum(report[key]['violations'] for key in ('metal','body_and_metal'))
(out/'metal_report.json').write_text(json.dumps(report,indent=2)+'\n')
for name in ('metal','body_and_metal'):
    print(name,json.dumps({key:value for key,value in report[name].items() if key!='details'}))
if report['violations']:
    print(json.dumps(report,indent=2))
    raise RuntimeError('Physical terminal connectivity violations')
