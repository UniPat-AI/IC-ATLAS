"""Check metal/via components against the routed ODB's terminal net names."""
import json
import pya
import os

result = os.environ.get('RESULT_DIR', '/app/out')

layout=pya.Layout()
layout.read(result+'/6_final.gds')
top=layout.cell('jpeg_encoder')
l2n=pya.LayoutToNetlist('jpeg_encoder',layout.dbu)
layers={}
for name,layer,datatype in [('li1',67,20),('met1',68,20),('met2',69,20),
                           ('met3',70,20),('met4',71,20),('met5',72,20),
                           ('mcon',67,44),('via',68,44),('via2',69,44),
                           ('via3',70,44),('via4',71,44),('poly',66,20),('licon',66,44)]:
    region=pya.Region(top.begin_shapes_rec(layout.layer(layer,datatype)))
    l2n.register(region,name)
    layers[name]=region
    l2n.connect(region)
diff=pya.Region(top.begin_shapes_rec(layout.layer(65,20)))
tap=pya.Region(top.begin_shapes_rec(layout.layer(65,44)))
sd=(diff|tap)-layers['poly']
l2n.register(sd,'source_drain')
l2n.connect(sd)
l2n.connect(sd,layers['licon'])
l2n.connect(layers['poly'],layers['licon'])
l2n.connect(layers['licon'],layers['li1'])
for a,b,c in [('li1','mcon','met1'),('met1','via','met2'),('met2','via2','met3'),
              ('met3','via3','met4'),('met4','via4','met5')]:
    l2n.connect(layers[a],layers[b]); l2n.connect(layers[b],layers[c])
print('Extracting physical conductor components',flush=True)
l2n.extract_netlist()
with open(result+'/terminals.json') as f: data=json.load(f)
aliases=dict(data['aliases'])
def canonical(net):
    visited=set()
    while net in aliases and aliases[net]!=net:
        assert net not in visited, 'Circular net alias'
        visited.add(net)
        net=aliases[net]
    return net
scale=1.0/(data['dbu']*layout.dbu)
owner={}
net_components={}
errors=[]
body_terminals=[]
for expected,name,boxes in data['terminals']:
    expected=canonical(expected)
    if all(box[0] in ('nwell','pwell') for box in boxes):
        body_terminals.append([expected,name])
        wanted='VDD' if name.endswith('/VPB') else 'VSS' if name.endswith('/VNB') else None
        if expected!=wanted: errors.append(['body assignment',expected,name])
        continue
    found=set()
    for layer,x0,y0,x1,y1 in boxes:
        if layer not in layers: continue
        point=pya.Point(round((x0+x1)*scale/2),round((y0+y1)*scale/2))
        net=l2n.probe_net(layers[layer],point)
        if net is not None: found.add(net.cluster_id)
    if not found:
        errors.append(['uncovered',expected,name])
    for component in found:
        previous=owner.setdefault(component,expected)
        if previous!=expected: errors.append(['short',previous,expected,name,component])
        net_components.setdefault(expected,set()).add(component)
for net,components in net_components.items():
    if len(components)!=1: errors.append(['open',net,sorted(components)])
report={'terminal_count':len(data['terminals']),'net_count':len(net_components),
        'errors':errors,'body_terminals_checked_by_lvs':len(body_terminals),'no_geometry':data['no_geometry']}
with open(result+'/continuity.json','w') as f: json.dump(report,f,indent=2)
print('Continuity:',len(data['terminals']),'terminals,',len(net_components),'nets,',len(errors),'errors')
if errors: raise RuntimeError('Physical continuity check failed; see continuity.json')
