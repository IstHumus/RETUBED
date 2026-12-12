"""Global: resolve the two native calls that complete an Awaitable async state machine (see port/REPAIRS.md #004).

  __Rewind.Effect("__native_0x4BDFB20(&this.<>t__builder, ...)")      -> CG__t__builder.SetResult();
  __Rewind.Effect("__native_0x4BDFA50(&this.<>t__builder, 0d, eN, ...)") -> CG__t__builder.SetException(<catch var>);

Evidence: the calls sit exactly where Roslyn's async lowering calls builder.SetResult() (after `state = -2` at the end of
MoveNext) and builder.SetException(e) (inside the outer catch, after `state = -2`). Both addresses decompile (fathom,
metadata-free) to Awaitable-completion code. Applied ONLY when the enclosing state machine's builder field is the
non-generic `Awaitable.AwaitableAsyncMethodBuilder` (the generic builder's SetResult(T) is a different function);
every other site is listed and left untouched.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC

RES = re.compile(r'__Rewind\.Effect\("__native_0x4BDFB20\(&this\.<>t__builder,[^"]*"\);')
EXC = re.compile(r'__Rewind\.Effect\("__native_0x4BDFA50\(&this\.<>t__builder,[^"]*"\);')
SM_DECL = re.compile(r'(?:struct|class) (CG_\w+_d__\d+)(?:<[^>]*>)? : [^\n]*IAsyncStateMachine')
CATCH = re.compile(r'catch \(Exception( \w+)?\)')
BUILDER = re.compile(r'public ([\w.<>, ]+) CG__t__builder;')

applied = {'SetResult': 0, 'SetException': 0}; skipped = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read()
    if '0x4BDFB20' not in s and '0x4BDFA50' not in s: continue
    out = []; pos = 0
    for m in sorted(list(RES.finditer(s)) + list(EXC.finditer(s)), key=lambda m: m.start()):
        decls = [d for d in SM_DECL.finditer(s, 0, m.start())]
        b = BUILDER.search(s, decls[-1].end()) if decls else None
        btype = b.group(1) if b else None
        rel = os.path.relpath(f, SRC); line = s.count('\n', 0, m.start()) + 1
        if btype != 'Awaitable.AwaitableAsyncMethodBuilder':
            skipped.append(f'{rel}:{line}  builder={btype}'); continue
        if 'BDFB20' in m.group():
            out.append((m.start(), m.end(), 'CG__t__builder.SetResult();')); applied['SetResult'] += 1
        else:
            c = None
            for cm in CATCH.finditer(s, 0, m.start()): c = cm
            if c is None or s.count('\n', c.end(), m.start()) > 4:
                skipped.append(f'{rel}:{line}  SetException without nearby catch'); continue
            var = (c.group(1) or '').strip()
            if not var:
                var = 'CG_ex'
                out.append((c.start(), c.end(), 'catch (Exception CG_ex)'))
            out.append((m.start(), m.end(), f'CG__t__builder.SetException({var});')); applied['SetException'] += 1
    if not out: continue
    for a, z, t in sorted(out, reverse=True):
        s = s[:a] + t + s[z:]
    open(f, 'w', encoding='utf-8', newline='').write(s)
print('004:', applied, f'skipped {len(skipped)}')
for k in skipped: print('   skip', k)
