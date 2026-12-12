"""Which recovered source files REALLY changed between two builds: the build-specific numbers (native addresses,
metadata slot addresses, IL offsets in ILSpy comments) are masked before comparing.

    python _analysis/tools/newbuild/real_diff.py <old recover/src> <new recover/src> <out dir>
Writes <out>/summary.tsv (file, status, added lines, removed lines) and one unified diff per really-changed file under
<out>/diffs/ (masked text, 3 lines of context), plus <out>/only_numbers.txt (files that differ in numbers only).
"""
import difflib
import os
import re
import sys

old, new, out = sys.argv[1], sys.argv[2], sys.argv[3]
MASK = [
    (re.compile(r'__native_0x[0-9A-Fa-f]+'), '__native_0xN'),
    (re.compile(r'0x[0-9A-Fa-f]{6,}'), '0xN'),
    (re.compile(r'(?<![\w.])\d{8,10}(?:L|uL)?(?![\w.])'), 'NUM'),
    (re.compile(r'//IL_[0-9a-f]+:'), '//IL_N:'),
    (re.compile(r'\bIL_[0-9a-f]{4}\b'), 'IL_N'),
]


def files(root):
    res = {}
    for dp, _, fns in os.walk(root):
        for fn in fns:
            if fn.endswith('.cs'):
                p = os.path.join(dp, fn)
                res[os.path.relpath(p, root).replace(os.sep, '/')] = p
    return res


def masked(p):
    s = open(p, encoding='utf-8', errors='replace').read()
    for rx, rep in MASK:
        s = rx.sub(rep, s)
    return s.splitlines()


A, B = files(old), files(new)
os.makedirs(os.path.join(out, 'diffs'), exist_ok=True)
rows, numbers_only = [], []
for rel in sorted(set(A) | set(B)):
    if rel not in B:
        rows.append((rel, 'removed', 0, len(open(A[rel], encoding='utf-8', errors='replace').read().splitlines())))
        continue
    if rel not in A:
        rows.append((rel, 'added', len(open(B[rel], encoding='utf-8', errors='replace').read().splitlines()), 0))
        continue
    if open(A[rel], 'rb').read() == open(B[rel], 'rb').read():
        continue
    a, b = masked(A[rel]), masked(B[rel])
    if a == b:
        numbers_only.append(rel)
        continue
    d = list(difflib.unified_diff(a, b, 'old/' + rel, 'new/' + rel, n=3, lineterm=''))
    add = sum(1 for ln in d if ln.startswith('+') and not ln.startswith('+++'))
    rem = sum(1 for ln in d if ln.startswith('-') and not ln.startswith('---'))
    rows.append((rel, 'changed', add, rem))
    with open(os.path.join(out, 'diffs', rel.replace('/', '__') + '.diff'), 'w', encoding='utf-8') as f:
        f.write('\n'.join(d) + '\n')
with open(os.path.join(out, 'summary.tsv'), 'w', encoding='utf-8') as f:
    for r in rows:
        f.write('\t'.join(str(x) for x in r) + '\n')
with open(os.path.join(out, 'only_numbers.txt'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(numbers_only) + '\n')
ch = [r for r in rows if r[1] == 'changed']
print(f'{len(A)} old files, {len(B)} new; really changed {len(ch)}, added {sum(1 for r in rows if r[1] == "added")}, '
      f'removed {sum(1 for r in rows if r[1] == "removed")}, numbers only {len(numbers_only)}')
for r in sorted(rows, key=lambda r: -(r[2] + r[3])):
    print(f'  {r[1]:8} +{r[2]:<5} -{r[3]:<5} {r[0]}')
