"""Record by-hand edits of port/src as a hand-edit file (format: port/patches/_handedits.py).

usage: python capture.py <base_src_dir> <edited_src_dir> <out.txt> [rel-path-prefix ...]
Each change becomes OLD/NEW blocks with just enough surrounding lines to make OLD unique in the base file.
"""
import os, sys, difflib

base, cur, out = sys.argv[1:4]
prefixes = [p.replace('\\', '/') for p in sys.argv[4:]]


def count_lines(hay, needle):
    """occurrences of needle starting at a line start (needle ends with a newline)"""
    return ('\n' + hay).count('\n' + needle) if needle else 0


def hunks(a, b):
    al, bl = a.splitlines(keepends=True), b.splitlines(keepends=True)
    ops = difflib.SequenceMatcher(None, al, bl, autojunk=False).get_opcodes()

    def lo_map(x):
        """a-line boundary x as a hunk start -> (x', j): a start inside a change moves to the change's start"""
        js = []
        for tag, i1, i2, j1, j2 in ops:
            if tag != 'equal' and i1 < x < i2: x = i1
        for tag, i1, i2, j1, j2 in ops:
            if i1 <= x <= i2:
                js.append(j1 + (x - i1) if tag == 'equal' else (j1 if x == i1 else j2))
        return x, min(js)

    def hi_map(x):
        js = []
        for tag, i1, i2, j1, j2 in ops:
            if tag != 'equal' and i1 < x < i2: x = i2
        for tag, i1, i2, j1, j2 in ops:
            if i1 <= x <= i2:
                js.append(j1 + (x - i1) if tag == 'equal' else (j2 if x == i2 else j1))
        return x, max(js)

    res = []   # a-ranges [lo, hi) with enough context to be unique
    for tag, i1, i2, j1, j2 in ops:
        if tag == 'equal': continue
        k = 0 if i1 < i2 else 1
        while True:
            lo, _ = lo_map(max(0, i1 - k)); hi, _ = hi_map(min(len(al), i2 + k))
            old = ''.join(al[lo:hi])
            if old and count_lines(a, old) == 1: break
            if lo == 0 and hi == len(al): break
            k += 1
        res.append([lo, hi])
    merged = []
    for lo, hi in res:
        if merged and lo <= merged[-1][1]:   # overlapping/adjacent context: one hunk
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([lo, hi])
    out = []
    for lo, hi in merged:
        lo, jlo = lo_map(lo); hi, jhi = hi_map(hi)
        out.append((''.join(al[lo:hi]), ''.join(bl[jlo:jhi])))
    return out


blocks = []
for root, _, files in os.walk(cur):
    for n in sorted(files):
        if not n.endswith('.cs'): continue
        p = os.path.join(root, n)
        rel = os.path.relpath(p, cur).replace('\\', '/')
        if prefixes and not any(rel.startswith(x) for x in prefixes): continue
        q = os.path.join(base, rel)
        b = open(p, encoding='utf-8', newline='').read()
        a = open(q, encoding='utf-8', newline='').read() if os.path.exists(q) else None
        if a is None:
            print('new file (not captured):', rel); continue
        if a == b: continue
        for old, new in hunks(a, b):
            for t in (old, new):
                for m in ('<<<<<<< OLD\n', '=======\n', '>>>>>>> NEW\n'):
                    assert m not in t.splitlines(keepends=True), rel
            if not old.endswith('\n') or (new and not new.endswith('\n')):
                raise SystemExit(f'{rel}: hunk without final newline')
            blocks.append(f'### FILE: {rel}\n<<<<<<< OLD\n{old}=======\n{new}>>>>>>> NEW\n')
open(out, 'w', encoding='utf-8', newline='').write('\n'.join(blocks))
print(f'{len(blocks)} blocks -> {out}')
