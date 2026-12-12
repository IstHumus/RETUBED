"""Print the errors of one assembly from a ugate run with source context.

usage: python show.py <tag> <Assembly> [context=2] [filter-regex]
"""
import os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ERR = re.compile(r'^(.+?)\((\d+),(\d+)\): error (CS\d+): (.*)$')
tag, asm = sys.argv[1], sys.argv[2]
ctx = int(sys.argv[3]) if len(sys.argv) > 3 else 2
flt = re.compile(sys.argv[4]) if len(sys.argv) > 4 else None
seen = set()
for l in open(os.path.join(HERE, tag, asm + '.log'), encoding='utf-8', errors='replace'):
    m = ERR.match(l.strip())
    if not m or m.groups() in seen: continue
    seen.add(m.groups())
    f, ln, col, code, msg = m.groups()
    if flt and not flt.search(l): continue
    print(f'=== {os.path.relpath(f, os.path.join(HERE, "..", "..", "port", "src")) if os.path.isabs(f) else f}:{ln}:{col} {code} {msg[:200]}')
    if os.path.isabs(f) and os.path.exists(f):
        L = open(f, encoding='utf-8').read().split('\n'); n = int(ln)
        for i in range(max(1, n - ctx), min(len(L), n + ctx) + 1):
            print(f'{">" if i == n else " "}{i:5d} {L[i-1][:220]}')
