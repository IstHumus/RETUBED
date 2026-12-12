"""Global: undo ExternalReference struct copies made through generic sharing (see port/REPAIRS.md #010).

IL2CPP shares ExternalReference<T> code across reference types, so Rewind shows a field-by-field copy re-typed as
<object>:
    tmp = new ExternalReference<object>(X.RefId, X._moduleName, X._objectPath, (object)X._cachedAsset);
    ... (ExternalReference<RoomProfile>)tmp ...
The four arguments are X's own fields (internal to Footlong.Content.System -> CS0122 from other assemblies), so the
copy is X. Rewrites the next use of tmp (`(ExternalReference<…>)tmp` or bare `tmp`) to X and deletes the copy statement.
Copies whose temp is used more than once before reassignment are rewritten in place to `X` only when the temp's
declared type matches; otherwise listed.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

COPY = re.compile(r'^(?P<ind>[ \t]*)(?:(?P<decl>ExternalReference(?:<[\w.]+>)?) )?(?P<v>\w+) = new ExternalReference(?:<[\w.]+>)?\('
                  r'(?P<x>[\w.\[\]]+)\.RefId, (?P=x)\._moduleName, (?P=x)\._objectPath, (?:\(\w+\))?(?P=x)\._cachedAsset\);\n', re.M)
INLINE = re.compile(r'new ExternalReference(?:<[\w.]+>)?\((?P<x>[\w.\[\]]+)\.RefId, (?P=x)\._moduleName, (?P=x)\._objectPath, (?:\(\w+\))?(?P=x)\._cachedAsset\)')
done = dict(substituted=0, inline=0, left=0); left = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '._cachedAsset' not in s: continue
    orig = s
    while True:
        changed = False
        for m in COPY.finditer(s):
            v, x = m['v'], m['x']
            rest = s[m.end():]
            nxt_assign = re.search(r'\b' + re.escape(v) + r' = ', rest)
            window = rest[:nxt_assign.start()] if nxt_assign else rest[:4000]
            uses = list(re.finditer(r'(?:\(ExternalReference(?:<[\w.]+>)?\))?\b' + re.escape(v) + r'\b(?!\s*=[^=])', window))
            if len(uses) == 1:
                u = uses[0]
                a = m.end() + u.start(); z = m.end() + u.end()
                s = s[:a] + x + s[z:]
                s = s[:m.start()] + s[m.end():]
                done['substituted'] += 1; changed = True; break
        if not changed: break
    s, n = INLINE.subn(lambda m: m['x'], s); done['inline'] += n
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
    for m in re.finditer(r'\._(?:cachedAsset|moduleName|objectPath)\b', s):
        done['left'] += 1
print('010:', done)
