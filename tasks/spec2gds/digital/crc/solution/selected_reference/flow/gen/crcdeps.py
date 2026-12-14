                                                                        
                                                                                         
P = 0xEDB88320
def step(c, d):
    c ^= d
    for _ in range(8):
        c = (c >> 1) ^ P if c & 1 else c >> 1
    return c
K = []
for j in range(32):
    ks = []
    for k in range(8):
                                     
        if (step(0, 1 << k) >> j) & 1: ks.append(k)
    K.append(ks)
if __name__ == "__main__":
    for j in range(32):
        hi = j + 8 if j < 24 else None
                             
        for k in range(32):
            v = (step(1 << k, 0) >> j) & 1
            exp = (k in K[j]) or (k == hi)
            assert v == exp, (j, k)
        print(j, K[j], hi, len(K[j]))
