                                                                                        
import sys, os
os.environ['RST_MODE'] = 'gate'
sys.path.insert(0, __file__.rsplit('/', 1)[0])
import slp8, gen_rtl3, netsta, netopt
for s in map(int, sys.argv[1:]):
    ng, d, gates, o = slp8.run(s, 200000)
    G, outs = gen_rtl3.build('x', gates, o)
    G = gen_rtl3.assign_polarity(G, outs)
    e0, a0, _, _ = netsta.analyze(G, outs)
    netopt.MU, netopt.ACAP = 0.85, 1440
    G = netopt.polish(G, outs, 1.0)
    e1, a1, _, _ = netsta.analyze(G, outs)
    print('SCREEN s%d ng %d raw %.3f %.4e polish %.3f %.1f %.4e' % (s, ng, e0, netsta.power(G, outs), e1, a1, netsta.power(G, outs)), flush=True)
