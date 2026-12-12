"""Global: undo three IL2CPP inlinings of Unity engine internals (see port/REPAIRS.md #006).

(a) `awaiter._awaited != null` / `== null`  — inlined null check from Awaitable.Awaiter.GetResult(); the code calls
    GetResult() right after anyway, and an awaiter obtained from GetAwaiter() is never default  -> `true` / `false`.
(b) ProfilerMarker construction inlined to its pointer field:
      `x.m_Ptr = ProfilerUnsafeUtility.CreateMarker("N", 1, MarkerFlags.Default, 0);` + `Y = x;`  -> `Y = new ProfilerMarker("N");`
      `new ProfilerMarker { m_Ptr = ProfilerUnsafeUtility.CreateMarker("N", 1, MarkerFlags.Default, 0) }` -> `new ProfilerMarker("N")`
    (ProfilerMarker(string) == CreateMarker(name, ProfilerCategory.Scripts = 1, MarkerFlags.Default, 0)).
(c) Kick-off stubs of `async Awaitable<T>` methods that Rewind garbled through the generic builder's private
    `_stateMachineBox`/`_resultingCoroutine` (and which sometimes DROP parameter assignments — "types of stack objects
    did not settle"). Rebuilt in the standard Roslyn shape; every public field of the state machine is assigned:
    `CG__4__this` <- this, any other public field <- the method parameter of the same name.
"""
import os, re, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from _lib import SRC, _block_end

AW = re.compile(r'\b(\w+)\._awaited (!=|==) null')
PM1 = re.compile(r'(?P<x>\w+)\.m_Ptr = ProfilerUnsafeUtility\.CreateMarker\((?P<n>"(?:[^"\\]|\\.)*"), 1, MarkerFlags\.Default, 0\);\n(?P<ind>[ \t]*)(?P<y>[\w.]+) = (?P=x);')
PM2 = re.compile(r'new ProfilerMarker\s*\{\s*m_Ptr = ProfilerUnsafeUtility\.CreateMarker\((?P<n>"(?:[^"\\]|\\.)*"), 1, MarkerFlags\.Default, 0\)\s*\}')
KICK = re.compile(r'\[AsyncStateMachine\(typeof\((?P<sm>[\w.]+)\)\)\]\n[ \t]*(?P<sig>[^\n]*?Awaitable<(?P<r>[^\n]+?)> (?P<name>\w+)\((?P<params>[^)]*)\))\n[ \t]*\{(?:(?!\n\t*\}\n).)*?_stateMachineBox', re.S)

def sm_public_fields(s, sm):
    short = sm.split('.')[-1]
    m = re.search(r'(?:struct|class) ' + re.escape(short) + r'\b[^\n]*\n[ \t]*\{', s)
    if not m: return None
    body = s[m.end():m.end() + 20000]
    out = []
    for fm in re.finditer(r'^\t+public ([\w.<>\[\], ]+?) (\w+);', body, re.M):
        if fm.group(2) in ('CG__1__state', 'CG__t__builder'): continue
        out.append(fm.group(2))
        if fm.start() > body.find('void MoveNext'): break
    return [f for f in out]

counts = dict(awaited=0, marker=0, kickoff=0); manual = []
for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True):
    s = open(f, encoding='utf-8').read(); orig = s
    s, n = AW.subn(lambda m: 'true' if m.group(2) == '!=' else 'false', s); counts['awaited'] += n
    s, n = PM1.subn(lambda m: f"{m['y']} = new ProfilerMarker({m['n']});", s); counts['marker'] += n
    s, n = PM2.subn(lambda m: f"new ProfilerMarker({m['n']})", s); counts['marker'] += n
    while True:
        m = KICK.search(s)
        if not m: break
        params = [p.strip().split(' ')[-1] for p in m['params'].split(',') if p.strip()]
        fields = sm_public_fields(s, m['sm'])
        rel = os.path.relpath(f, SRC)
        if fields is None:
            manual.append(f'{rel}: {m["name"]}: state machine {m["sm"]} not found in file'); break
        assigns = []
        for fld in fields:
            if fld == 'CG__4__this': assigns.append('stateMachine.CG__4__this = this;')
            elif fld in params: assigns.append(f'stateMachine.{fld} = {fld};')
        missing = [p for p in params if p not in fields]
        ind = '\t' * (len(m.group(0)) - len(m.group(0).lstrip('\t')) + 2)
        body_lines = [f'{m["sm"]} stateMachine = default;',
                      f'stateMachine.CG__t__builder = Awaitable.AwaitableAsyncMethodBuilder<{m["r"]}>.Create();'] + assigns + [
                      'stateMachine.CG__1__state = -1;', 'stateMachine.CG__t__builder.Start(ref stateMachine);',
                      'return stateMachine.CG__t__builder.Task;']
        line_start = s.rfind('\n', 0, m.start()) + 1
        tabs = s[line_start:m.start()]
        sig = m['sig'].replace('unsafe ', '')
        new = (f'{tabs}// REPAIRED (port/REPAIRS.md #006c): kick-off rebuilt in the standard shape.\n'
               f'{tabs}[AsyncStateMachine(typeof({m["sm"]}))]\n{tabs}{sig}\n{tabs}{{\n'
               + ''.join(f'{tabs}\t{l}\n' for l in body_lines) + f'{tabs}}}\n')
        end = _block_end(s, s.index('{', m.end('sig')))
        s = s[:line_start] + new.rstrip('\n') + s[end:]
        counts['kickoff'] += 1
        if missing: manual.append(f'{rel}: {m["name"]}: params not hoisted (unused in body?): {missing}')
    if s != orig: open(f, 'w', encoding='utf-8', newline='').write(s)
print('006:', counts)
for x in manual: print('   note', x)
left = sum(open(f, encoding='utf-8').read().count('_stateMachineBox') for f in glob.glob(os.path.join(SRC, '**', '*.cs'), recursive=True))
print('   _stateMachineBox occurrences left:', left)
