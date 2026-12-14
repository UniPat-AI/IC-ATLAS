import os
import pya
layout=pya.Layout()
layout.read(os.environ.get('GDS','/app/out/6_final.gds'))
top=layout.cell('jpeg_encoder')
metal=pya.Region(top.begin_shapes_rec(layout.layer(70,20))).merged()
small=[p for p in metal.each() if p.area()*layout.dbu**2<0.24-1e-9]
print('Small MET3 components:',len(small))
