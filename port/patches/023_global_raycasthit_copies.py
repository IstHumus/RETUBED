"""Global (see port/REPAIRS.md #023): RaycastHit struct copies written field by field -> whole-struct statements.

The real Unity compile reports the RaycastHit private fields (m_UV, m_FaceID, m_Collider) as inaccessible (CS0122).
They appear because the native code copied the 44-byte struct field by field and Rewind wrote every field:
  A  element of a NativeArray<RaycastHit>:  long n1 = *(long*)((nint)A.m_Buffer + I * 44);  ... +8 +16 +24 +32,
     EntityId c = *(int*)(... + 40);  then  V.m_Collider = c; V.m_UV = new Vector2(..n5..); V.point = ...; ...
     -> V = A[(int)(I)];
  B  copy of another RaycastHit:  [T t = S.f;]*  V.point = S.point; ... V.m_UV = S.m_UV; V.m_Collider = S.colliderEntityId;
     -> V = S;
  C  zeroing: every field = default/0  -> V = default;
A run is folded only when all six fields of V are assigned in it and every temporary it declares is used nowhere else
in the file; anything else is left alone (and keeps failing the compile, so it stays visible).
Layout (Unity 6000.3, 44 bytes): point 0, normal 12, faceID 24, distance 28, uv 32, collider (EntityId, int) 40.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

FIELDS = {'point', 'normal', 'm_FaceID', 'distance', 'm_UV', 'm_Collider'}
LOAD = re.compile(r'^(?P<ind>[ \t]*)(?:long|ulong|int|uint|float|EntityId) (?P<t>\w+) = \*\((?:long|ulong|int|uint|float)\*\)\((?P<addr>.+)\);$')
BASE = re.compile(r'^(?:\((?:ulong|long)\))?\(nint\)(?P<A>[\w.]+)\.m_Buffer \+ (?P<off>.+)$')
ASSIGN = re.compile(r'^(?P<ind>[ \t]*)(?P<V>[\w.]+)\.(?P<f>point|normal|m_FaceID|distance|m_UV|m_Collider) = (?P<e>.+);$')
TEMP = re.compile(r'^[ \t]*[\w.]+ (?P<t>\w+) = (?P<S>[\w.\[\]()]+)\.(?P<f>point|normal|m_FaceID|distance|m_UV|colliderEntityId|m_Collider)(?:\.\w+)?;$')
ZERO = re.compile(r'^(?:default|0|0f|0u|0L|0\.0f|new Vector[23]\(\)|Vector[23]\.zero|new Vector2\(0f, 0f\)|new Vector3\(0f, 0f, 0f\))$')


def strip_casts(x):
    x = x.strip()
    while True:
        m = re.match(r'^\((?:ulong|long|uint|int|nint)\)(.*)$', x)
        if m and (m.group(1).startswith('(') or re.match(r'^\w', m.group(1))): x = m.group(1).strip(); continue
        if x.startswith('(') and x.endswith(')'):
            d = 0
            for i, ch in enumerate(x):
                d += ch == '('; d -= ch == ')'
                if d == 0 and i < len(x) - 1: break
            else:
                x = x[1:-1].strip(); continue
        return x


def index_of(off):
    """'I * 44 [+ k]' (with casts) -> (I, k) or None."""
    off = off.strip(); k = 0
    m = re.match(r'^(.*?) \+ (\d+)$', off)
    if m and '* 44' in m.group(1): off, k = m.group(1), int(m.group(2))
    off = strip_casts(off)
    m = re.match(r'^(.*) \* 44$', off)
    return (strip_casts(m.group(1)), k) if m else None


def used_elsewhere(s, names, a, z):
    """Are the temporaries declared in s[a:z] used after it, up to the end of the enclosing block? (Locals declared
    in a block are not visible outside it, and the run declares them, so nothing before `a` can use them.)"""
    ind = len(s[a:].lstrip('\n')) - len(s[a:].lstrip('\n').lstrip('\t'))
    rest = []
    for line in s[z:].split('\n'):
        stripped = line.lstrip('\t')
        if stripped.startswith('}') and len(line) - len(stripped) < ind: break
        rest.append(line)
    rest = '\n'.join(rest)
    # `hit.distance` / `hit.collider` are members, not uses of a local named distance / collider
    return any(re.search(r'(?<![\w.])' + re.escape(n) + r'\b', rest) for n in names)


def fold_file(s, stats):
    lines = s.split('\n')
    i = 0
    while i < len(lines):
        # ---- A: loads from A.m_Buffer + I * 44 + k
        m = LOAD.match(lines[i])
        if m:
            b = BASE.match(m['addr'])
            ix = index_of(b['off']) if b else None
            if ix:
                A, I = b['A'], ix[0]
                temps, j = {}, i
                while j < len(lines):
                    lm = LOAD.match(lines[j])
                    if not lm: break
                    bb = BASE.match(lm['addr']); jx = index_of(bb['off']) if bb else None
                    if not jx or bb['A'] != A or jx[0] != I: break
                    temps[lm['t']] = jx[1]; j += 1
                assigned, V, k = set(), None, j
                while k < len(lines) and len(assigned) < 6:
                    am = ASSIGN.match(lines[k])
                    if not am: break
                    if V is None: V = am['V']
                    if am['V'] != V: break
                    used = set(re.findall(r'\b\w+\b', am['e'])) & set(temps)
                    other = set(re.findall(r'\b[a-z]\w*\b', am['e'])) - set(temps) - {'new', 'int', 'uint', 'long', 'ulong', 'float'}
                    if not used or other - {'BitConverter', 'Int32BitsToSingle'}: break
                    assigned.add(am['f']); k += 1
                if V and assigned == FIELDS and sorted(temps.values()) == [0, 8, 16, 24, 32, 40]:
                    block = '\n'.join(lines[i:k])
                    a = len('\n'.join(lines[:i])); z = a + len(block) + 1
                    if not used_elsewhere('\n'.join(lines), list(temps), a, z):
                        lines[i:k] = [f"{m['ind']}{V} = {A}[(int)({I})]; // REPAIRED (port/REPAIRS.md #023): RaycastHit copied field by field"]
                        stats['array'] += 1; i += 1; continue
        # ---- B / C: run of V.field assignments (optionally preceded by temps read from S)
        tstart = i; temps = {}
        while i < len(lines) and TEMP.match(lines[i]):
            tm = TEMP.match(lines[i]); temps[tm['t']] = tm['S']; i += 1
        am = ASSIGN.match(lines[i]) if i < len(lines) else None
        if am:
            V = am['V']; assigned = {}; k = i
            while k < len(lines) and set(assigned) != FIELDS:
                x = ASSIGN.match(lines[k])
                if not x or x['V'] != V: break
                assigned[x['f']] = x['e'].strip(); k += 1
            if set(assigned) == FIELDS:
                srcs = set()
                for f, e in assigned.items():
                    if ZERO.match(e): srcs.add('default'); continue
                    if e in temps: srcs.add(temps[e]); continue
                    mm = re.match(r'^([\w.\[\]()]+)\.(?:point|normal|m_FaceID|distance|m_UV|colliderEntityId|m_Collider)$', e)
                    srcs.add(mm.group(1) if mm else '?')
                if len(srcs) == 1 and '?' not in srcs:
                    S = srcs.pop()
                    a = len('\n'.join(lines[:tstart])); z = len('\n'.join(lines[:k]))
                    if not used_elsewhere('\n'.join(lines), list(temps), a, z):
                        ind = am['ind']
                        lines[tstart:k] = [f"{ind}{V} = {S}; // REPAIRED (port/REPAIRS.md #023): RaycastHit copied field by field"]
                        stats['zero' if S == 'default' else 'copy'] += 1; i = tstart + 1; continue
        i = tstart + 1          # no fold here: retry from the next line (a valid run may start inside this one)
    return '\n'.join(lines)


stats = dict(array=0, copy=0, zero=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'm_UV' not in s and 'm_Collider' not in s: continue
    t = fold_file(s, stats)
    if t != s: open(f, 'w', encoding='utf-8', newline='').write(t)
left = sum(open(f, encoding='utf-8').read().count('.m_UV') for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True))
print(f'023: RaycastHit copies folded {stats}, m_UV uses left {left}')
