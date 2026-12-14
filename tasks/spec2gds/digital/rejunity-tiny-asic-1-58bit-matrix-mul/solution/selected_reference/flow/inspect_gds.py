import pya
layout = pya.Layout()
layout.read('/app/out/6_final.gds')
top = layout.cell('tt_um_rejunity_1_58bit')
for layer in layout.layer_indexes():
    labels = [shape.text.string for shape in top.shapes(layer).each() if shape.is_text()]
    if labels:
        print(str(layout.get_info(layer)), len(labels), labels[:50])
        metal = layout.find_layer(layout.get_info(layer).layer, 20)
        region = pya.Region(top.begin_shapes_rec(metal)) if metal is not None else pya.Region()
        for shape in top.shapes(layer).each():
            if shape.is_text():
                pt = shape.text.trans.disp
                probe = pya.Region(pya.Box(pt.x-1, pt.y-1, pt.x+1, pt.y+1))
                if (region & probe).is_empty():
                    print('Label outside drawn metal:', shape.text)
