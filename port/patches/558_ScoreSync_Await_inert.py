"""ScoreSync (Footlong.Platforms.Meta, new in v200596): the one body that cannot compile made inert (see
port/REPAIRS.md #558). COMPILE ONLY - this code never runs on PC.

ScoreSync is a Quest-only platform check: MetaPlatform.InitializeAsync calls ScoreSync.Prime() after the entitlement
check; Prime -> PrimeAsync writes a leaderboard entry under a random name through Oculus.Platform and grades the
answer into SyncState.Tier (SyncTier: Remote / Relayed / Local / Pending, Pending until it answers). Its only caller is
MetaPlatform, which a PC run never creates (every non-mobile run uses PCVRPlatform, #074), so on PC SyncState.Tier stays
Pending and SyncState.Local is false. The assembly must still compile.

Everything in ScoreSync compiles as recovered except the generic helper Await<T>(request, timeoutMs)'s state machine
(<Await>d__8<T>.MoveNext): 45 unrecovered parts (generic class lookups) and a delegate built from an object and a code
address (`new Message<T>.Callback(target, address)`: not C#). Its body becomes the helper's timeout outcome: the task
completes at once with no message (null). Every type, field and signature is kept, so the kickoff method and
PrimeAsync still bind. Left as recovered (they compile): the callback lambda (its TrySetResult is a __Rewind.Effect),
PrimeAsync's and PrimeInternalAsync's state machines (PrimeInternalAsync's try-inside-catch was not reconstructed),
Grade, NextSlot. SyncState.cs / SyncTier.cs are valid C# and are not touched.
If a later build recovers the body cleanly (no __Rewind placeholder in it), this patch leaves it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path, _block_end

N = 558
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong.Platforms.Meta/ScoreSync.cs'
if not os.path.exists(path(REL)):
    print(f'{N}: no ScoreSync in this build - nothing to do'); sys.exit(0)
s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

m = re.search(r'\bstruct CG_Await_d__\d+<(?P<t>\w+)>\s*:\s*IAsyncStateMachine\s*\{', s)
if not m:
    raise SystemExit(f'{N}: ScoreSync.Await<T> state machine not found')
struct_end = _block_end(s, m.end() - 1)
ms = list(re.finditer(r'(?m)^(?P<i>[ \t]*)private void MoveNext\(\)\s*\{', s[m.end():struct_end]))
if len(ms) != 1:
    raise SystemExit(f'{N}: ScoreSync.Await<T> state machine: {len(ms)} MoveNext bodies')
start = m.end() + ms[0].start()
end = _block_end(s, m.end() + ms[0].end() - 1)
if '__Rewind.' not in s[start:end]:
    print(f'{N}: ScoreSync.Await<T> state machine recovered cleanly in this build - left as is'); sys.exit(0)

i = ms[0].group('i')
body = [
    'private void MoveNext()',
    '{',
    f'\t{TAG}: COMPILE ONLY - inert. ScoreSync is the Quest-only platform check (a leaderboard write',
    '\t// through Oculus.Platform, called by MetaPlatform alone); it never runs on PC (PCVRPlatform). The recovered body',
    '\t// (generic class lookups, a delegate built from a code address) cannot compile. As the helper\'s timeout: the',
    '\t// task completes at once with no message.',
    '\tCG__1__state = -2;',
    '\tCG__t__builder.SetResult(null);',
    '}',
]
s = s[:start] + '\n'.join(i + l for l in body) + s[end:]
write(REL, s)
print(f'{N}: ScoreSync.Await<T> state machine inert (Quest-only, compile only)')
