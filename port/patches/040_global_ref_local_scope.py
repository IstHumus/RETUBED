"""Global (see port/REPAIRS.md #040): ref locals declared on a static placeholder (CS8374).

Rewind declares a ref local whose first assignment comes later as `ref T r = ref __Rewind.Unset<T>.Value;`. A static
field gives the ref local the widest escape scope, so re-pointing it at `this`, a struct field or a local later
(`r = ref L1M22;`) is illegal C# (CS8374). The placeholder is never read before the real assignment, so the ref local
is instead initialized from a method-local dummy (narrowest scope, which every later target satisfies):
    T r__unset = default; ref T r = ref r__unset;
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

PAT = re.compile(r'(?m)^(?P<ind>[ \t]*)ref (?P<T>[\w.<>\[\], ]+?) (?P<v>\w+) = ref __Rewind\.Unset<(?P=T)>\.Value;')
n = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__Rewind.Unset<' not in s: continue
    t, k = PAT.subn(lambda m: f"{m['ind']}{m['T']} {m['v']}__unset = default;\n{m['ind']}ref {m['T']} {m['v']} = ref {m['v']}__unset; // REPAIRED (port/REPAIRS.md #040)", s)
    if k: open(f, 'w', encoding='utf-8', newline='').write(t); n += k
print(f'040: ref locals re-scoped {n}')
