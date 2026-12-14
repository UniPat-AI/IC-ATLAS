#!/usr/bin/env python3
"""Generate the pinned transform's constant decoder."""
from pathlib import Path

G = [[4]*8, [1,3,5,7,-7,-5,-3,-1], [2,6,-6,-2,-2,-6,6,2],
     [3,-7,-1,-5,5,1,7,-3], [4,-4,-4,4,4,-4,-4,4],
     [5,-1,7,3,-3,-7,1,-5], [6,-2,2,-6,-6,2,-2,6],
     [7,-5,3,-1,1,-3,5,-7]]
M = [[492,463,417,355,278,192,97], [463,437,393,334,262,181,92],
     [417,393,353,301,236,162,83], [355,334,301,256,201,138,70],
     [278,262,236,201,158,108,55], [192,181,162,138,108,74,38],
     [97,92,83,70,55,38,19]]
ZZ = [0,1,8,16,9,2,3,10,17,24,32,25,18,11,4,5,12,19,26,33,40,48,41,34,
      27,20,13,6,7,14,21,28,35,42,49,56,57,50,43,36,29,22,15,23,30,37,44,51,
      58,59,52,45,38,31,39,46,53,60,61,54,47,55,62,63]
out = ['module jpeg_constants(input [5:0] k,',
       'output reg [1:0] parity, output reg exact_term, exception_term,',
       'output reg [175:0] weights);', 'always @* begin', 'case (k)']
for k,n in enumerate(ZZ):
    u,v = n%8,n//8
    coeff = []
    for y in range(4):
        for x in range(4):
            a,b=G[u][x],G[v][y]
            w = 512 if abs(a)==4 and abs(b)==4 else 2*M[abs(a)-1][abs(b)-1]+1
            coeff.append(w if a*b>0 else -w)
    packed = sum((w & 2047) << (i*11) for i,w in enumerate(coeff))
    out.append(f"6'd{k}: begin parity=2'd{2*(v%2)+u%2}; exact_term=1'b{int(u in (0,4) and v in (0,4))}; exception_term=1'b{int(u==4 and v==4)}; weights=176'h{packed:044x}; end")
out += ["default: begin parity=0; exact_term=0; exception_term=0; weights=0; end",
        'endcase', 'end', 'endmodule', '']
Path('/app/src/jpeg_constants.v').write_text('\n'.join(out))
