"""SystemAPI.Query elements read through never-assigned locals (see REPAIRS.md #081).

In the inlined `foreach (var (a, b, ...) in SystemAPI.Query<...>())` loops (#071), Rewind kept the element's
Deconstruct into `item, item2, ...` but the body reads a second set of locals (`uncheckedRefRO`, `dynamicBuffer`, ...)
that were register copies of those and are never assigned: `default` - null component pointers / buffer headers.
ProjectileInitSystem's (Burst) compiled to an infinite loop; ProjectilePhysicsMoveSystem threw every frame with a
projectile in flight. After the Deconstruct, each such local of a component-ref / DynamicBuffer type that is read and
never assigned gets the out-variable of the same type (only when exactly one has that type).
RUNTIME fix.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

DECON = re.compile(r'^(?P<ind>\t+)resolvedChunk\.Get\(index\)\.Deconstruct\((?P<outs>[^;]*)\);\n', re.M)
DECL = re.compile(r'(?P<type>(?:InternalCompilerInterface\.Unchecked(?:RefRO|RefRW)|DynamicBuffer|RefRO|RefRW|EnabledRef\w*)<[\w.]+>) (?P<var>\w+) = default;')

n = files = 0
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if 'resolvedChunk.Get(index).Deconstruct(' not in s:
        continue
    k = 0
    for d in reversed(list(DECON.finditer(s))):
        # the method containing this loop: from the previous method-level header to the next closing brace
        start = s.rfind('\n\t\t', 0, s.rfind('\n\t\t{\n', 0, d.start()) + 1)
        end = s.find('\n\t\t}\n', d.end())
        body = s[start:end]
        decls = {m['var']: m['type'] for m in DECL.finditer(body)}
        outs = [o.strip()[4:] for o in d['outs'].split(',') if o.strip().startswith('out ')]
        by_type = {}
        for o in outs:
            if o in decls: by_type.setdefault(decls[o], []).append(o)
        adds = []
        for v, t in decls.items():
            if v in outs or len(by_type.get(t, [])) != 1: continue
            if re.search(r'(?<![\w.])' + v + r' = (?!default;)|\bout ' + v + r'\b|\bref ' + v + r'\s*[,)]', body): continue
            if not re.search(r'(?<![\w.])' + v + r'\b(?!\s*=)', body.replace(f'{t} {v} = default;', '')): continue
            adds.append(f'{d["ind"]}{v} = {by_type[t][0]}; // REPAIRED (port/REPAIRS.md #081): the query element\'s {t.split("<")[0].split(".")[-1]}, read through a never-assigned local\n')
        if adds:
            s = s[:d.end()] + ''.join(adds) + s[d.end():]
            k += len(adds)
    if k:
        open(f, 'w', encoding='utf-8', newline='').write(s)
        n += k; files += 1
        print(f'  {os.path.relpath(f, SRC)}: {k}')
print(f'081: query element locals assigned {n} in {files} files')
