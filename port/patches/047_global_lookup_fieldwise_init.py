"""Global (see port/REPAIRS.md #047): ComponentLookup/BufferLookup job fields initialized field by field.

The generated job scheduling code copies the system's cached lookup into the job struct; IL2CPP inlined the struct
copy, so the recovered code writes `jobData.Lookup.m_Access = access; jobData.Lookup.m_Cache.Archetype = ...; ...`
from temps read out of `__TypeHandle.__X_ComponentLookup`. Burst refuses stores into a field of a [ReadOnly] job
field (BC1072, real Unity compile), and the field-wise copy also misses the safety handles of a development build.
-> one whole-struct copy `jobData.Lookup = __TypeHandle.__X_ComponentLookup;` at the first store, the rest removed.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

n_fold = 0
ACCESS = re.compile(r'(?m)^(?P<ind>[ \t]*)(?P<dst>\w+\.\w+)\.m_Access = (?P<tmp>\w+);[ \t]*\n')
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '.m_Access = ' not in s and '#047' not in s: continue
    orig = s
    while True:
        m = None
        for c in ACCESS.finditer(s):
            # the NEAREST declaration of the temp before the store (temps are named alike in every method)
            srcs = list(re.finditer(r'\b' + re.escape(c['tmp']) + r' = (?P<src>[\w.]+)\.m_Access;', s[:c.start()]))
            if srcs: m = (c, srcs[-1]['src']); break
        if not m: break
        c, src = m
        dst = re.escape(c['dst'])
        # every store into dst's fields in the following run of statements (the copy is contiguous up to interleaved
        # stores into sibling lookups; stop at the first line that is not a store into some job field)
        STORE = re.compile(r'[ \t]*\w+\.\w+(?:\.\w+)* = [^;\n]+;[ \t]*\n$')
        start = c.start()
        while start > 0:                       # back to the first statement of the contiguous run of field stores
            ps = s.rfind('\n', 0, start - 1) + 1
            if STORE.match(s[ps:start]): start = ps
            else: break
        i = start; lines = []
        while True:
            e = s.find('\n', i)
            if e < 0: break
            line = s[i:e + 1]
            if re.match(r'[ \t]*' + dst + r'\.m_\w+(?:\.\w+)* = [^;\n]+;[ \t]*\n$', line): lines.append((i, e + 1))
            elif not re.match(r'[ \t]*\w+\.\w+(?:\.\w+)* = [^;\n]+;[ \t]*\n$', line): break
            i = e + 1
        first = lines[0][0]
        new = s[:first] + f"{c['ind']}{c['dst']} = {src}; // REPAIRED (port/REPAIRS.md #047): whole lookup copy\n"
        pos = lines[0][1]
        for a, b in lines[1:]:
            new += s[pos:a]
            pos = b
        new += s[pos:]
        s = new; n_fold += 1
    # stragglers: field stores into a lookup that is copied whole nearby (dead: the copy writes every field)
    changed = True
    while changed:
        changed = False
        for w in re.finditer(r'(?m)^[ \t]*(?P<dst>\w+\.\w+) = [\w.]+; // REPAIRED \(port/REPAIRS\.md #047\)', s):
            dst = re.escape(w['dst'])
            lo = s.rfind('\n', 0, max(0, w.start() - 3000)); hi = s.find('\n', w.end() + 3000)
            lo = 0 if lo < 0 else lo; hi = len(s) if hi < 0 else hi
            seg2, k = re.subn(r'(?m)^[ \t]*' + dst + r'\.m_\w+(?:\.\w+)* = [^;\n]+;[ \t]*\n', '', s[lo:hi])
            if k:
                s = s[:lo] + seg2 + s[hi:]; n_fold += k; changed = True
                break
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print(f'047: lookup copies folded {n_fold}')
