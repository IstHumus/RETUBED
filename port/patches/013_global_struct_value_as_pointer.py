"""Global: struct values read through a fake pointer cast (see port/REPAIRS.md #013).

Rewind sometimes renders a field read of a struct-typed value as a pointer dereference of the value itself:
    ((EventReference*)(nint)asset3.ReleaseLeverPress)->Guid.Data1      (CS0030: cannot convert EventReference to nint)
which is just `asset3.ReleaseLeverPress.Guid.Data1`. Rewritten only when the operand is a member-access chain whose
root is not a local/parameter declared with a numeric/pointer type in the same file (those are genuine addresses).
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

PAT = re.compile(r'\(\((?P<T>[\w.]+)\*\)\(nint\)(?P<e>(?:this\.)?[A-Za-z_]\w*(?:\.\w+|\[\w+\])*)\)->')
NUM = r'(?:long|ulong|nint|nuint|int|uint|IntPtr|UIntPtr|void\*|byte\*|\w+\*)'
c = dict(rewritten=0, kept=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '*)(nint)' not in s: continue
    def rep(m):
        root = re.sub(r'^this\.', '', m['e']).split('.')[0].split('[')[0]
        if re.search(r'\b' + NUM + r'\s+' + re.escape(root) + r'\b', s):
            c['kept'] += 1; return m.group(0)
        c['rewritten'] += 1; return m['e'] + '.'
    s2 = PAT.sub(rep, s)
    if s2 != s: open(f, 'w', encoding='utf-8', newline='').write(s2)
print('013:', c)
