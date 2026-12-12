"""Print compile-error sites with their source line.

usage: python _analysis/tools/errsites.py <ugate .log>... [--code CSxxxx]... [--grep REGEX] [--max N] [--ctx N]
"""
import re, sys, os, collections
a = sys.argv[1:]
logs = [x for x in a if x.endswith('.log')]
codes = {a[i + 1] for i, x in enumerate(a) if x == '--code'}
g = re.compile(a[a.index('--grep') + 1]) if '--grep' in a else None
mx = int(a[a.index('--max') + 1]) if '--max' in a else 40
ctx = int(a[a.index('--ctx') + 1]) if '--ctx' in a else 0
seen = set(); n = 0
for lg in logs:
    for l in open(lg, encoding='utf-8', errors='replace'):
        m = re.match(r'^(.+?)\((\d+),(\d+)\): error (\w+): (.*)$', l.strip())
        if not m: continue
        f, ln, col, code, msg = m.group(1), int(m.group(2)), int(m.group(3)), m.group(4), m.group(5)
        if codes and code not in codes: continue
        if g and not g.search(msg): continue
        if (f, ln) in seen: continue
        seen.add((f, ln)); n += 1
        if n > mx: continue
        L = open(f, encoding='utf-8', errors='replace').read().split('\n')
        short = re.sub(r'.*?[\/](Sirenix[.\w]*[\/])', r'\1', f)
        print(f'--- {short}:{ln} {code} {msg[:120]}')
        for i in range(max(1, ln - ctx), min(len(L), ln + ctx) + 1):
            print(('>> ' if i == ln else '   ') + L[i - 1].strip()[:230])
print(f'({n} sites)')
