"""Global (see port/REPAIRS.md #021): hand the Entities source-generator / IL post-processor members back to Unity.

Found by the first real Unity compile (2026-12-05). The recovered ECS systems contain the *output* of the Entities
SystemGenerator (OnCreateForCompiler, __AssignQueries, TypeHandle, IFE_* query structs, [CompilerGenerated],
ISystemCompilerGenerated) and of the ILPostProcessor (`__codegen__OnCreate/OnUpdate/...` trampolines with
[MonoPInvokeCallback]). In a real project the generator runs again and emits its own `partial` half, so every system
clashed (CS0101/CS0111/CS0579), and the IL post-processor would add the trampolines a second time.

The recovered code does not use SystemAPI / Entities.ForEach (the generator already expanded them), so the generator's
new half is just an empty OnCreateForCompiler. Per system (ISystem structs; SystemBase subclasses other than groups):
  * declaration made `partial`; our [CompilerGenerated] and `ISystemCompilerGenerated` removed (the generator adds them)
  * our OnCreateForCompiler (the recovered query/handle set-up) renamed __PortOnCreateForCompiler and called first thing
    in OnCreate - Entities calls OnCreateForCompiler right before OnCreate, so the order is unchanged
  * `__codegen__*` trampolines deleted (re-created by the IL post-processor)
The expanded query code itself (IFE_*, TypeHandle, __query_*) is kept: it is valid C# against the Entities API.
Re-sugaring it to SystemAPI.Query is optional clean-up, not needed to compile or run.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

DECL = re.compile(r'^(?P<attrs>(?:[ \t]*\[[^\n]*\]\n)*)(?P<ind>[ \t]*)(?P<mods>(?:(?:public|internal|private|protected|sealed|unsafe|abstract|static)\s+)*)'
                  r'(?P<kind>struct|class)\s+(?P<name>\w+)(?P<gen><[^>\n]*>)?\s*:\s*(?P<bases>[^\n{]+)', re.M)
CODEGEN = re.compile(r'^(?P<ind>[ \t]*)(?:\[[^\n]*\]\n(?P=ind))*(?:internal|public|private)(?:\s+(?:unsafe|static))+\s+void\s+__codegen__\w+\([^\n]*\)\n(?P=ind)\{', re.M)

files = glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True)
bases = {}
for f in files:
    for m in DECL.finditer(open(f, encoding='utf-8').read()):
        bases.setdefault(m['name'], set()).update(b.strip().split('<')[0].split('.')[-1] for b in m['bases'].split(','))

def ancestors(c):
    seen, todo = set(), [c]
    while todo:
        for b in bases.get(todo.pop(), ()):
            if b not in seen: seen.add(b); todo.append(b)
    return seen

def is_system(name, kind):
    a = ancestors(name)
    if kind == 'struct': return 'ISystem' in a
    # Unity's own SystemBase subclasses are not in `bases` (not our code): name them. Groups and ECB systems count too.
    return bool(a & {'SystemBase', 'ComponentSystemGroup', 'EntityCommandBufferSystem', 'ComponentSystemBase'})

stats = dict(systems=0, codegen_removed=0, oncreate_added=0, oncreate_hooked=0)
for f in files:
    s = open(f, encoding='utf-8').read(); orig = s
    if 'REPAIRED (port/REPAIRS.md #021)' in s: continue
    for m in reversed(list(DECL.finditer(s))):
        if not is_system(m['name'], m['kind']): continue
        stats['systems'] += 1
        a = m.start(); open_b = s.index('{', m.end()); z = _block_end(s, open_b)
        body = s[open_b:z]
        ind = m['ind'] + '\t'
        # 1) trampolines
        while True:
            c = CODEGEN.search(body)
            if not c: break
            ce = _block_end(body, c.end() - 1)
            while ce < len(body) and body[ce] in ' \t': ce += 1
            if body.startswith('\n', ce): ce += 1
            body = body[:c.start()] + body[ce:]; stats['codegen_removed'] += 1
        # 2) OnCreateForCompiler -> __PortOnCreateForCompiler, called from OnCreate
        is_struct = m['kind'] == 'struct'
        ocfc = re.compile(r'public void OnCreateForCompiler\(ref SystemState state\)' if is_struct
                          else r'protected override void OnCreateForCompiler\(\)')
        if ocfc.search(body):
            body = ocfc.sub('private void __PortOnCreateForCompiler(ref SystemState state)' if is_struct
                            else 'private void __PortOnCreateForCompiler()', body)
            body = body.replace(f'{ind}\tbase.OnCreateForCompiler();\n', '')
            call = '__PortOnCreateForCompiler(ref state);' if is_struct else '__PortOnCreateForCompiler();'
            note = ' // REPAIRED (port/REPAIRS.md #021): recovered generator set-up, was OnCreateForCompiler'
            # only the system's OWN OnCreate (exactly the member indentation; a nested system has its own)
            oc = re.search(r'(?m)^' + re.escape(ind) + (r'(?:\[[^\n]*\]\n' + re.escape(ind) + r')*(?:public|private)(?: unsafe)? void OnCreate\(ref SystemState state\)\n\t*\{' if is_struct
                           else r'(?:\[[^\n]*\]\n' + re.escape(ind) + r')*protected(?: unsafe)? override void OnCreate\(\)\n\t*\{'), body)
            if oc:
                body = body[:oc.end()] + f'\n{ind}\t{call}{note}' + body[oc.end():]; stats['oncreate_hooked'] += 1
            else:
                sig = 'public void OnCreate(ref SystemState state)' if is_struct else 'protected override void OnCreate()'
                body = body[:1] + f'\n{ind}{sig}\n{ind}{{\n{ind}\t{call}{note}\n{ind}}}\n' + body[1:]; stats['oncreate_added'] += 1
        # 3) declaration: partial, no [CompilerGenerated], no ISystemCompilerGenerated
        attrs = re.sub(r'^[ \t]*\[CompilerGenerated\]\n', '', m['attrs'], flags=re.M)
        bl = [b.strip() for b in m['bases'].split(',') if b.strip() != 'ISystemCompilerGenerated']
        mods = m['mods'] + ('partial ' if 'partial' not in m['mods'] else '')
        decl = f"{attrs}{m['ind']}{mods}{m['kind']} {m['name']}{m['gen'] or ''} : {', '.join(bl)}\n"
        s = s[:a] + decl + m['ind'] + body + s[z:]
    if s != orig:
        open(f, 'w', encoding='utf-8', newline='').write(s)
print('021:', stats)
