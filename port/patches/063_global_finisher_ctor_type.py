"""`finisher = new SortedBy(order);` -> the declared finisher type (see port/REPAIRS.md #063; follows #035).

#035 rebuilt inlined constructors from the one field they set; SortedBy<T> and SortedMap<T> (FootlongAI CortexQuery
finishers) both store just a SortOrder, and the pick fell on the non-generic name `SortedBy` (CS0305). The local
the value goes to is declared `SortedMap<XSortMap> finisher = default;` a few lines up: that type is the one built.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if _resolve(s, _anchor('A1:137:1:14:13:e43554d75c1482e4:e43554d75c1482e4522e4cdd:b98df8c87c5197f00decb951')) not in s: continue  # anchor: 1 line(s)
    def rep(m):
        global n
        decls = list(re.finditer(r'\b(?P<t>Sorted(?:Map|By)<[\w.]+>) ' + re.escape(m['v']) + r' = default;', s[:m.start()]))
        if not decls: return m.group(0)
        n += 1
        return f"{m['i']}{m['v']} = new {decls[-1]['t']}({m['a']}); // REPAIRED (port/REPAIRS.md #063): inlined constructor of the declared finisher type"
    t = re.sub(r'(?m)^(?P<i>[ \t]*)(?P<v>[\w@]+) = new SortedBy\((?P<a>[^()\n]*)\);[^\n]*', rep, s)
    if t != s: open(f, 'w', encoding='utf-8', newline='').write(t)
print(f'063: finisher constructors re-typed: {n}')
