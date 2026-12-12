"""Files that differ between two source trees (byte compare), with a short unified diff for the first few.

usage: python _analysis/tools/tree_diff.py <tree A> <tree B> [--exclude DIR,DIR] [--show N]
"""
import os, sys, difflib

a, b = sys.argv[1], sys.argv[2]
ex = set(sys.argv[sys.argv.index('--exclude') + 1].split(',')) if '--exclude' in sys.argv else set()
show = int(sys.argv[sys.argv.index('--show') + 1]) if '--show' in sys.argv else 5


def files(root):
    out = set()
    for dp, dns, fns in os.walk(root):
        rel = os.path.relpath(dp, root)
        top = rel.split(os.sep)[0]
        if top in ex: continue
        for fn in fns:
            if fn.endswith('.cs'): out.add(os.path.normpath(os.path.join(rel, fn)))
    return out


fa, fb = files(a), files(b)
only_a, only_b = sorted(fa - fb), sorted(fb - fa)
diff = [f for f in sorted(fa & fb) if open(os.path.join(a, f), 'rb').read() != open(os.path.join(b, f), 'rb').read()]
print(f'only in A: {len(only_a)}  only in B: {len(only_b)}  differ: {len(diff)}  same: {len(fa & fb) - len(diff)}')
for f in only_a[:20]: print('  A only', f)
for f in only_b[:20]: print('  B only', f)
for f in diff[:40]: print('  differ', f)
for f in diff[:show]:
    ta = open(os.path.join(a, f), encoding='utf-8', errors='replace').read().split('\n')
    tb = open(os.path.join(b, f), encoding='utf-8', errors='replace').read().split('\n')
    print('=' * 20, f)
    for l in list(difflib.unified_diff(ta, tb, lineterm='', n=1))[:30]: print(l[:200])
