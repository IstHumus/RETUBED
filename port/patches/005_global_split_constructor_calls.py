"""Global: undo IL2CPP's split object construction (see port/REPAIRS.md #005).

Rewind writes constructor calls it could not fold back into `new`/`: base()` as `x..ctor(args)`, which C# parses as a
*range expression* (`x .. ctor(args)`) -> CS0518 System.Range/Index + CS0103 'ctor'.

  (a) `base..ctor();` / `((MonoBehaviour|object)this)..ctor();` (all parameterless) -> deleted: the implicit `: base()` call does the same.
      Caveat: statements Rewind placed before it (field initializers) now run after the base ctor; only observable if
      a base ctor calls an overridden virtual that reads them (bases here: MonoBehaviour/ScriptableObject/simple
      studio bases).
  (b) `T x = (T)FormatterServices.GetUninitializedObject(typeof(T));` immediately followed by `x..ctor(args);`
                                                           -> `T x = new T(args);`
Anything else is listed for hand repair.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

BASE = re.compile(r'^[ \t]*(?:base|\(\((?:MonoBehaviour|object)\)this\))\.\.ctor\(\);[ \t]*\n', re.M)
SPLIT = re.compile(r'(?P<T>[\w.]+(?:<[^;=()]*>)?) (?P<v>\w+) = \((?P=T)\)FormatterServices\.GetUninitializedObject\(typeof\((?P=T)\)\);\n'
                   r'[ \t]*(?P=v)\.\.ctor\((?P<args>[^;]*)\);')
nb = ns = 0; rest = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '..ctor(' not in s: continue
    s, a = BASE.subn('', s)
    s, b = SPLIT.subn(lambda m: f"{m['T']} {m['v']} = new {m['T']}({m['args']});", s)
    nb += a; ns += b
    if a or b: open(f, 'w', encoding='utf-8', newline='').write(s)
    for m in re.finditer(r'^.*\.\.ctor\(.*$', s, re.M):
        rest.append(f"{os.path.relpath(f, SRC)}:{s.count(chr(10), 0, m.start()) + 1}  {m.group().strip()[:100]}")
print(f'005: base..ctor removed {nb}, split new folded {ns}, left for hand repair {len(rest)}')
for r in rest: print('   ', r)
