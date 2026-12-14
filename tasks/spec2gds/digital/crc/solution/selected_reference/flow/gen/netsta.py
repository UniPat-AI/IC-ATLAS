                                                                               
                                                                             
 
                                                                           
                                                                      
                                                                             
                                                                               
                                                                      
import math, os
from libmodel import load, arc_rf, lut

M = load()
T_IN = 0.3                                  
PORT_WIRE = 1.0e-3                                               
D_LOAD = 1.68e-3 + 1.5e-3
AREA_FIXED = 32 * 20.0192 + 22.5216 + 32 * 3.7536 + 3.7536                              
RST_MODE = os.environ.get('RST_MODE', 'nor')
AREA_FIXED_GATE = 32 * 20.0192 + 22.5216 + 6.256                              
if os.environ.get('RSTN_INV') == 'none':
    AREA_FIXED_GATE = 32 * 20.0192 + 22.5216 + 3.7536 + 10.0
                                                                           
                                                                    
RSTN_INV = os.environ.get('RSTN_INV', 'inv_4')
T_RST = {'rst': (0.45, 0.45), 'rstn': (0.55, 0.55)}
                                                                       
                                                                             
                                                                          
                                                                           
                                                                           
                                                                             
                                                                
                                         
RST_Q = os.environ.get('RST_Q') == '1'
DRV = {'rq': 'nand2b_4', 'rqn': 'and2b_4', 'rqh': 'nand2b_2', 'rqnh': 'and2b_2'}
DRV_PINS = {'nand2b': ('A_N', 'B'), 'or2b': ('A', 'B_N'), 'nor2b': ('A', 'B_N'), 'and2b': ('A_N', 'B')}
DRV_OPTS = {'rq': ['nand2b_1', 'nand2b_2', 'nand2b_4', 'or2b_1', 'or2b_2', 'or2b_4'],
            'rqn': ['nor2b_1', 'nor2b_2', 'nor2b_4', 'and2b_1', 'and2b_2', 'and2b_4']}
DRV_OPTS['rqh'], DRV_OPTS['rqnh'] = DRV_OPTS['rq'], DRV_OPTS['rqn']
RQ_SPLIT = os.environ.get('RQ_SPLIT') == '1'
def toggle(g):
    """reset gate g with its role switched between plain and q"""
    nm, a, b, c = g
    if b.startswith('rq'): r = 'rstn' if b.startswith('rqn') else 'rst'
    else: r = ('rqn' if b == 'rstn' else 'rq') + ('h' if RQ_SPLIT and nm.startswith('h') else '')
    return (nm, a, r, c)
def roles(gates):
    return sorted(set(b for nm, a, b, c in gates if is_gate(c)))
def q_roles(gates):
    return [r for r in roles(gates) if r.startswith('rq')]
SIZES = {'xor': ['xor2_1', 'xor2_2', 'xor2_4'], 'xnor': ['xnor2_1', 'xnor2_2', 'xnor2_4']}

                                                                            
                                                                        
WIRE = os.environ.get('NETSTA_WIRE', 'v1')
def wire(fo):
    if WIRE == 'v2':
        return max(0.8, 2.0 * fo - 1.0) * 1e-3
    return (0.8 + 2.4 * fo) * 1e-3

def setup_time(dslew):
    a = M['dfxtp_1']['arcs'][('CLK', 'D', 'setup_rising')][0]
    return lut(a['rise_constraint'], 0.01, dslew[0]), lut(a['fall_constraint'], 0.01, dslew[1])

def is_gate(c):
    return c.startswith(('nor', 'nand'))

def pins(c):
    """(pin of in_a, pin of in_b): reset gates take the signal on the fast pin"""
    if c.startswith('nor'): return 'B', 'A'
    return 'A', 'B'

def consumers_of(gates, outs):
    cons = {}
    for nm, a, b, c in gates:
        pa, pb = pins(c)
        cons.setdefault(a, []).append((c, pa)); cons.setdefault(b, []).append((c, pb))
    for j, o in outs.items():
        cons.setdefault(o, []).append(('nor2_1', 'B') if RST_MODE == 'nor' else ('dfxtp_1', 'D'))
    return cons

def analyze(gates, outs, flop='dfxtp_1', wscale=1.0):
    """returns (effCP_ideal, area, arrival dict, per-output endpoint time)"""
    cons = consumers_of(gates, outs)
    def load_of(n):
        l = cons.get(n, [])
        return sum(M[c]['pins'][p] for c, p in l) + wire(len(l)) * wscale
    arr, slw = {}, {}
    for k in range(32):
        n = 's%d' % k
        arr[n], slw[n] = arc_rf(M, flop, 'CLK', (0.0, 0.0), (0.0, 0.0), load_of(n) + PORT_WIRE)
    for k in range(8):
        arr['d%d' % k], slw['d%d' % k] = (T_IN, T_IN), (0.0, 0.0)
                                                                             
    if RSTN_INV == 'none':
        for r, t in T_RST.items():
            arr[r], slw[r] = t, (0.15, 0.15)
    elif RST_Q:
        arr['rst'], slw['rst'] = (T_IN, T_IN), (0.03, 0.03)
        arr['rstn'], slw['rstn'] = arc_rf(M, RSTN_INV, 'A', arr['rst'], slw['rst'], load_of('rstn'))
        for r in q_roles(gates):
            c = DRV[r]; ar, sr = [], []
            for pn in DRV_PINS[c.split('_')[0]]:
                a, s_ = arc_rf(M, c, pn, (T_IN, T_IN), (0.03, 0.03), load_of(r))
                ar.append(a); sr.append(s_)
            arr[r] = tuple(max(x[i] for x in ar) for i in (0, 1))
            slw[r] = tuple(max(x[i] for x in sr) for i in (0, 1))
    else:
        arr['rst'], slw['rst'] = (T_IN, T_IN), (0.03, 0.03)
        arr['rstn'], slw['rstn'] = arc_rf(M, RSTN_INV, 'A', arr['rst'], slw['rst'], load_of('rstn'))
    area = AREA_FIXED if RST_MODE == 'nor' else AREA_FIXED_GATE
    if RST_Q:
        area += sum(M[DRV[r]]['area'] for r in q_roles(gates))
        if 'rstn' not in roles(gates): area -= 6.256
    for nm, a, b, c in gates:
        L = load_of(nm)
        pa, pb = pins(c)
        aa, sa = arc_rf(M, c, pa, arr[a], slw[a], L)
        ab, sb = arc_rf(M, c, pb, arr[b], slw[b], L)
        arr[nm] = (max(aa[0], ab[0]), max(aa[1], ab[1]))
        slw[nm] = (max(sa[0], sb[0]), max(sa[1], sb[1]))
        area += M[c]['area']
    ends = {}
    for j, o in outs.items():
        if RST_MODE == 'nor':
            a, s = arc_rf(M, 'nor2_1', 'B', arr[o], slw[o], D_LOAD)
        else:
            a, s = arr[o], slw[o]
        su = setup_time(s)
        ends[j] = max(a[0] + su[0], a[1] + su[1])
    return max(ends.values()), area, arr, ends

                                                                            
                                                                            
                                                                        
DENS_Q, DENS_D = 1.03125e8, 5.0e7
E_INT = {'xor2_1': 7.7e-15, 'xnor2_1': 1.25e-14, 'xor2_2': 1.49e-14, 'xnor2_2': 2.5e-14,
         'xor2_4': 2.9e-14, 'xnor2_4': 4.9e-14,
         'nor2_1': 2.9e-15, 'nor2_2': 5.3e-15, 'nor2_4': 1.05e-14,
         'nand2_1': 2.7e-15, 'nand2_2': 4.2e-15, 'nand2_4': 7.7e-15}
K_DPIN, P_DPIN0 = 1.644e-14, -1.085e-4                                                 
if os.environ.get('NETSTA_DPIN') == '0': K_DPIN = P_DPIN0 = 0.0
P_RSTNOR = 8.7e-5                                                          
HALF_V2 = 0.5 * 1.8 * 1.8
P_FIXED = 4.35e-4                                                                         
SW_SCALE = 0.73 if WIRE == 'v1' else 1.0                                           

def power(gates, outs, wscale=1.0):
    cons = consumers_of(gates, outs)
    def load_of(n):
        l = cons.get(n, [])
        return sum(M[c]['pins'][p] for c, p in l) + wire(len(l)) * wscale
    dens = {}
    p = P_FIXED if RST_MODE == 'nor' else P_FIXED - P_RSTNOR
    for k in range(32):
        dens['s%d' % k] = DENS_Q
        p += DENS_Q * HALF_V2 * SW_SCALE * (load_of('s%d' % k) + PORT_WIRE) * 1e-12
    for k in range(8):
        dens['d%d' % k] = DENS_D
    dens['rst'] = dens['rstn'] = DENS_D
    if RST_Q:                                                                    
        if 'rstn' not in roles(gates): p -= 3.0e-6                                            
        for r in q_roles(gates):
            dens[r] = DENS_D
            p += DENS_D * (E_INT['nand2_4'] + HALF_V2 * SW_SCALE * load_of(r) * 1e-12)
    for nm, a, b, c in gates:
        if is_gate(c):                                                                             
            dens[nm] = (0.25 if b.startswith('rq') else 0.5) * dens[a] + 0.5 * dens[b]
        else:
            dens[nm] = dens[a] + dens[b]
        p += dens[nm] * (E_INT[c] + HALF_V2 * SW_SCALE * load_of(nm) * 1e-12)
    if RST_Q:                                                                
        p += K_DPIN * sum(dens[o] for o in outs.values()) + P_DPIN0
    return p
