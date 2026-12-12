"""Global (see port/REPAIRS.md #030): readonly-struct constructors, tuple-struct copies, renamed/obsolete API.

* `this = new T { a = x, b = y };` in a constructor (how Rewind writes a readonly struct's field stores) ->
  `a = x; b = y;`  (CS0191: a readonly field can only be set by its own constructor, which this is)
* `r.Item1 = q.Item1; r.Item2 = q.Item2;` (field-wise copy of a two-field Entities/ValueTuple struct whose fields are
  readonly) -> `r = q;`
* RaycastCommand.CG_physicsScene_k__BackingField (auto-property backing field, inlined getter) -> .physicsScene
* SystemState.Time is obsolete-as-error in Entities 1.4; it forwards to WorldUnmanaged.Time -> `X.WorldUnmanaged.Time`
  where X is a SystemState (compiler-guided: only the sites the compiler reports).
"""
import os, re, sys, glob, tempfile, shutil
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
sys.path.insert(0, os.path.join(ROOT, '_analysis', 'compile_gate'))

INIT = re.compile(r'^(?P<ind>[ \t]*)this = new [\w.<>, ]+\n(?P=ind)\{\n(?P<body>(?:(?P=ind)\t[^\n]*\n)+?)(?P=ind)\};\n', re.M)
PAIR = re.compile(r'^(?P<ind>[ \t]*)(?P<r>[\w.@]+)\.Item1 = (?P<q>[\w.@]+)\.Item1;[^\n]*\n(?P=ind)(?P=r)\.Item2 = (?P=q)\.Item2;[^\n]*\n', re.M)

stats = dict(ctor_init=0, item_pairs=0, physicsScene=0, time=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    def init(m):
        items = []
        for line in m['body'].split('\n'):
            t = line.strip().rstrip(',')
            if t: items.append(t)
        if not all(re.match(r'^\w+ = .+$', t) for t in items): return m.group(0)
        stats['ctor_init'] += 1
        # always `this.`: constructor parameters usually have the field's name (`demoralization = demoralization`
        # would assign the parameter to itself and leave the field unset)
        return ''.join(f"{m['ind']}this.{t};\n" for t in items)
    s = INIT.sub(init, s)
    s, n = PAIR.subn(lambda m: f"{m['ind']}{m['r']} = {m['q']};\n", s); stats['item_pairs'] += n
    s, n = re.subn(r'\.CG_physicsScene_k__BackingField\b', '.physicsScene', s); stats['physicsScene'] += n
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)

# compiler-guided: SystemState.Time
if os.path.isdir(os.path.join(ROOT, 'unity', 'PortT3', 'Library', 'Bee')):
    import ugate
    out = os.path.join(tempfile.gettempdir(), 'port030_gate'); shutil.rmtree(out, ignore_errors=True); os.makedirs(out)
    dag = ugate.dag_dir(); ok = set(); sites = {}
    for asm in ugate.ORDER:
        rc, errs, _ = ugate.compile_asm(asm, out, dag, ok)
        if rc == 0 and not errs: ok.add(asm)
        for fn, ln, col, code, msg in errs:
            if code in ('CS0619', 'CS8329') and "'SystemState.Time'" in msg:
                sites.setdefault(fn, set()).add((int(ln), int(col)))
    for fn, pos in sites.items():
        L = open(fn, encoding='utf-8').read().split('\n')
        for ln, col in sorted(pos, reverse=True):
            line = L[ln - 1]
            m = re.compile(r'\.Time\b').search(line, col - 1)   # the column is the start of the member-access expression
            if m and line[max(0, m.start() - 15):m.start()] != '.WorldUnmanaged'[-15:]:
                L[ln - 1] = line[:m.start()] + '.WorldUnmanaged.Time' + line[m.end():]; stats['time'] += 1
        open(fn, 'w', encoding='utf-8', newline='').write('\n'.join(L))
print('030:', stats)
