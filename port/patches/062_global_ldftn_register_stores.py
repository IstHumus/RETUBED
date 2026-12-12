"""`numN = (nint)__ldftn(X.MoveNext);` -> `numN = 0;` (see port/REPAIRS.md #062).

In the async/iterator state machines IL2CPP left a method address (the MoveNext being resumed, loaded for the
builder's continuation) in a register that Rewind then tracked as an ordinary integer local; `__ldftn` is not C#
(CS0103). The local is only copied between register-tracking locals afterwards, never called through, so the
value is irrelevant: it becomes 0. (`__ldftn` used inside an expression is repaired by hand, #069.)
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

PAT = re.compile(r'(?m)^(?P<i>[ \t]*)(?P<v>[\w@]+) = \(nint\)__ldftn\((?P<f>[^()\n;]*)\);')
n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__ldftn(' not in s: continue
    t, k = PAT.subn(lambda m: f"{m['i']}{m['v']} = 0; // REPAIRED (port/REPAIRS.md #062): register held the address of {m['f']}", s)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(t); n += k; files += 1
print(f'062: __ldftn register stores -> 0: {n} in {files} files')
