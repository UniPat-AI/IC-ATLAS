#!/usr/bin/env python3
"""Summarise a KLayout lvsdb: per-circuit compare status and mismatch messages."""
import re, sys, collections
s = open(sys.argv[1]).read()
z = s[s.find('\nZ(') + 1:]
for m in re.finditer(r"^ X\((\S+) (\S+) (\S)", z, re.M):
    a, b, st = m.groups()
    if st not in '01' or a == 'chacha':
        print("circuit", a, b, "status", st)
msgs = re.findall(r"M\(E B\('([^']*)'\)", z)
c = collections.Counter(re.sub(r'\$?[IN]?\d+', '#', x)[:200] for x in msgs)
for k, v in c.most_common(10):
    print(v, k)
