"""SystemAPI.Query loops: restore the lost enumerator-state copy (see port/REPAIRS.md #071). A RUNTIME fix.

The Entities source generator turns `foreach (var x in SystemAPI.Query<...>())` into an IFE_<n>.Enumerator; IL2CPP
inlined its MoveNext into the system's OnUpdate, so the loop runs on locals that mirror the enumerator's fields
(`internalEntityQueryEnumerator`, `typeHandle`, `resolvedChunk`, `num` = current index, `num2` = end index). Those
locals were initialized by one struct copy of the freshly constructed enumerator - left as
`__Rewind.Effect("__Memcpy(__frame(), __frame(), <size>L)")`, which throws, so 13 query loops (ProjectilePhysicsMove,
GameObjectFollow, VfxTrailRender, GatherAllNewEvents, UpdateThinking, ... ) failed every frame (first player runs).
The copy is restored field by field from the enumerator (its private fields made internal), with the locals found by
their uses in the inlined MoveNext. GatherAllNewEvents also read Current through the address of the inlined local
(`((Enumerator*)(&internalEntityQueryEnumerator))->Current`, valid only for the frame copy): it now resolves the chunk
like the other loops and reads `resolvedChunk.Get(num)`.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

SITE = re.compile(r'(?m)^(?P<i>[ \t]*)(?:(?P<decl>IFE_\w+\.Enumerator) (?P<var>\w+) = )?new (?P<ife>IFE_\w+)\.Enumerator\((?P<args>[^;]*)\);\n'
                  r'(?P=i)__Rewind\.Effect\("__Memcpy\(__frame\(\), __frame\(\), \d+L\)"\);\n')
NOTE = '// REPAIRED (port/REPAIRS.md #071): the inlined MoveNext\'s locals, copied from the enumerator (was a Memcpy placeholder)'
sites = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '__Memcpy(__frame(), __frame()' not in s or '.Enumerator(' not in s: continue
    o = s; k = 0
    while True:
        m = SITE.search(s)
        if not m: break
        tail = s[m.end():m.end() + 8000]
        e = re.search(r'(\w+)\.MoveNextEntityRange\(', tail)
        t = re.search(r'(\w+)\.Resolve\(', tail)
        r = re.search(r'(\w+) = \w+\.Resolve\(', tail)
        i = re.search(r'int \w+ = (\w+) \+ 1;', tail)
        n2 = re.search(r'(\w+) = entityEndIndex\w*;', tail)
        if not (e and t and i and n2): raise SystemExit(f'071: loop locals not found after {m.group("ife")} in {f}')
        ind, ife = m['i'], m['ife']
        var = m['var'] or f'__enumerator{k}'
        lines = [f"{ind}{ife}.Enumerator {var} = new {ife}.Enumerator({m['args']}); {NOTE}",
                 f"{ind}{e.group(1)} = {var}._entityQueryEnumerator;",
                 f"{ind}{t.group(1)} = {var}._typeHandle;",
                 f"{ind}{i.group(1)} = {var}._currentEntityIndex;",
                 f"{ind}{n2.group(1)} = {var}._endEntityIndex;"]
        if r: lines.append(f"{ind}{r.group(1)} = {var}._resolvedChunk;")
        s = s[:m.start()] + '\n'.join(lines) + '\n' + s[m.end():]
        k += 1; sites += 1
    if s != o:
        # the enumerator's private state fields -> internal (read by the outer system)
        for fld in ('InternalEntityQueryEnumerator _entityQueryEnumerator;', 'TypeHandle _typeHandle;', 'int _endEntityIndex;'):
            s = s.replace('private ' + fld, 'internal ' + fld)
        open(f, 'w', encoding='utf-8', newline='').write(s); files += 1

# GatherAllNewEvents: Current read through the inlined local's address -> the resolved chunk
p = os.path.join(SRC, 'Footlong.Ballistics', 'Footlong', 'Ballistics', 'GatherAllNewEvents.cs')
s = open(p, encoding='utf-8').read()
bad = _anchor('A1:280:1:112:73:19c2f7a7f37aaa77:19c2f7a7f37aaa77aa33cfef:0cfa7dfdb7f71e2856742947')  # anchor: 1 line(s) of GatherAllNewEvents.cs, TypeHandle.OnUpdate
if _resolve(s, bad) in s:
    s = s.replace(_resolve(s, bad), 'resolvedChunk.Get(num); ' + NOTE.replace('copied from the enumerator (was a Memcpy placeholder)', 'Current read through the local\'s address'))
    s = s.replace(_resolve(s, _anchor('A1:275:2:0:43:4139ab36e4da7983:aa1b6028042c44f231283f92:be5987fbd0874fb93bf2bda7')), '\t\t\t\t\t\t\tresolvedChunk = typeHandle.Resolve(archetypeChunk);\n', 1)  # anchor: 2 line(s) of GatherAllNewEvents.cs, TypeHandle.OnUpdate
    s = s.replace(_resolve(s, _anchor('A1:249:2:0:52:114d5c2fee49bb7f:a180929cea2d00e536727a13:83f9f4cdb22a5bbd31c88c88')), '\t\t\tIFE_703050514_0.TypeHandle typeHandle = default;\n\t\t\tIFE_703050514_0.ResolvedChunk resolvedChunk = default;\n', 1)  # anchor: 2 line(s) of GatherAllNewEvents.cs, TypeHandle.OnUpdate
    open(p, 'w', encoding='utf-8', newline='').write(s)
print(f'071: SystemAPI.Query enumerator state restored at {sites} loops in {files} files')
