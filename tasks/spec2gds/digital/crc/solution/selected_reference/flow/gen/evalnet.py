                                                
def model(gates, outs, a=0.12, b=0.06, t0=0.33):
    fo = {}
    for nm, x, y in gates:
        fo[x] = fo.get(x, 0) + 1; fo[y] = fo.get(y, 0) + 1
    for j, o in outs.items(): fo[o] = fo.get(o, 0) + 1
    arr = {}
    for k in range(8): arr['x%d' % k] = t0 + a + b * fo.get('x%d' % k, 0)
    for j in range(24): arr['h%d' % j] = t0 + 0.05
    for nm, x, y in gates:
        arr[nm] = max(arr[x], arr[y]) + a + b * fo[nm]
    return max(arr[o] for o in outs.values()), fo
