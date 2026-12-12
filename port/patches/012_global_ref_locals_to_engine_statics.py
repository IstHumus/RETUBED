"""Global: ref locals bound to engine static fields -> value locals (see port/REPAIRS.md #012).

Rewind keeps IL2CPP's address-of on private static fields behind public properties:
    ref float z = ref __Rewind.Unset<float>.Value;  ...  z = ref Vector3.upVector.z;  ...  (reads of z)
The fields are effectively readonly constants (Vector3.up etc.), so when every rebinding of the local targets such a
field and the local is never written through or passed by ref/out, it becomes a plain value local:
    float z = default;  ...  z = Vector3.up.z;
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

STATIC = re.compile(r'^(Vector[234]|Quaternion)\.(zero|one|up|down|left|right|forward|back|identity|positiveInfinity|negativeInfinity)(?:Vector|Quaternion)\b(.*)$')
DECL = re.compile(r'ref (?P<t>[\w.<>]+) (?P<n>\w+) = ref __Rewind\.Unset<(?P=t)>\.Value;')

def scope_end(s, pos):
    depth = 0
    for i in range(pos, len(s)):
        if s[i] == '{': depth += 1
        elif s[i] == '}':
            if depth == 0: return i
            depth -= 1
    return len(s)

c = dict(converted=0, skipped=0)
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'Vector' not in s or 'ref __Rewind.Unset' not in s: continue
    orig = s; pos = 0
    while True:
        m = DECL.search(s, pos)
        if not m: break
        pos = m.end()
        n, t = m['n'], m['t']
        end = scope_end(s, m.end()); body = s[m.end():end]
        binds = list(re.finditer(r'\b' + n + r' = ref ([^;]+);', body))
        if not binds: continue
        if not all(STATIC.match(b.group(1).strip()) for b in binds):
            continue
        writes = re.search(r'(?<![\w.])' + n + r'\s*(?:=(?![=\s]*ref\b)(?!=)|\+=|-=|\*=|/=|\+\+|--)|\b(?:ref|out|in) ' + n + r'\b', body)
        if writes: c['skipped'] += 1; continue
        def fix(b):
            sm = STATIC.match(b.group(1).strip())
            return f'{n} = {sm.group(1)}.{sm.group(2)}{sm.group(3)};'
        body2 = re.sub(r'\b' + n + r' = ref ([^;]+);', fix, body)
        rep = f'{t} {n} = default;'
        s = s[:m.start()] + rep + body2 + s[end:]
        pos = m.start() + len(rep)
        c['converted'] += 1
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
# remaining non-ref uses of the private static fields
VEC = re.compile(r'(?<!ref )\b(Vector[234])\.(zero|one|up|down|left|right|forward|back|positiveInfinity|negativeInfinity)Vector\b')
QI = re.compile(r'(?<!ref )\bQuaternion\.identityQuaternion\b')
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    s2, k = VEC.subn(lambda m: f'{m.group(1)}.{m.group(2)}', s)
    s2, k2 = QI.subn('Quaternion.identity', s2)
    if k or k2: open(f, 'w', encoding='utf-8', newline='').write(s2); c['converted_plain'] = c.get('converted_plain', 0) + k + k2
left = sum(len(re.findall(r'\b(?:Vector[234]|Quaternion)\.\w+(?:Vector|Quaternion)\b', open(f, encoding='utf-8').read()))
           for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True))
c['left'] = left
print('012:', c)
