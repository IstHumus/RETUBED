"""LoopScrollRect.Runtime: the whole assembly from LoopScrollRect's own source at the revision the game ships
(see port/REPAIRS.md #180). RUNTIME. Independent of the other patches (no studio patch touches this assembly).

Which revision: the game's own MonoScript table (UnitySourceGeneratedAssemblyMonoScriptTypes_v1's FilePathsData,
<PrivateImplementationDetails> array C4A48C88..., 1267 bytes) lists every script as
`\\Library\\PackageCache\\me.qiankanglai.loopscrollrect@cb18906158c4\\Runtime\\<File>.cs`: the studio installed the UPM git
package at commit cb18906158c4 (2026-06-03, "Fix LoopScrollRect slow nudging when speed is zero"), unmodified (the
PackageCache copy of a git package is read-only). Checks of that revision against the game build:
  * API: compiled with the player's defines (no UNITY_EDITOR), its types / fields / methods equal the game's metadata
    entry for entry (cecil ApiDiff: 0 differences besides Rewind's __Rewind and Unity's generated MonoScript class),
    and so do declaration order, modifiers, parameter defaults and attributes (field order = the dump's offsets;
    the iterator class is `<ScrollToCellCoroutine>d__144` in both, i.e. the same member ordinal).
  * Bodies, per method (173 of 173): the calls / own-field accesses / string literals / float constants of the compiled
    source against Rewind's recovery from the machine code differ only by IL2CPP inlining (Bounds/Vector/Mathf helpers,
    property getters, RubberDelta's 0.55 in OnDrag, Vector2 == epsilon 9.99999944E-11, float.MaxValue bit patterns
    in InternalGetBounds) and by Debug.Assert, which is [Conditional("UNITY_ASSERTIONS")] and absent from the release
    build. The two nearest revisions are told apart by the machine code: RefillCells (0x86DA158) goes from the
    Application.isPlaying test straight to itemTypeStart, without #223's cache resets (a7a32fb, newer); the coroutine
    MoveNext (0x86DD5EC) tests `Time.deltaTime * speed <= 0` (fcmp s0, #0.0 / b.ls at 0x86DD940) before the 0.001 clamp
    (cb18906 itself, not older).
The source replaces Rewind's recovery file by file (its 4 gapped methods - LateUpdate, SetNormalizedPosition, the
two LoopScrollSizeUtils helpers - and the convoluted inlined forms of the rest). Rewind's __Rewind.cs,
_PrivateImplementationDetails_.cs and the generated MonoScript class stay as for every recovered assembly.
LoopScrollRect is MIT-licensed (180_loopscrollrect_LICENSE.txt, copied from the repository).
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, SRC
import gamever

TAG = '// REPAIRED (port/REPAIRS.md #180): whole file = LoopScrollRect source at cb18906158c4 (MIT), the revision the game ships'
ASM = 'LoopScrollRect.Runtime'
if not os.path.isdir(os.path.join(SRC, ASM)):
    print('180: no LoopScrollRect.Runtime in the tree'); sys.exit(0)
table = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'180_loopscrollrect_source.{gamever.VERSION}.cs.txt')
if not os.path.exists(table):
    raise SystemExit(f'180: no table for game build {gamever.VERSION} ({table})')
entries = re.findall(r'(?ms)^//== FILE (?P<f>[^\n]+)\n//== EXPECT (?P<e>[^\n]+)\n(?P<body>.*?)(?=^//== FILE |\Z)',
                     open(table, encoding='utf-8').read())
if len(entries) != 12: raise SystemExit(f'180: table has {len(entries)} files, expected 12')
done = changed = 0
for rel, expect, body in entries:
    s = read(rel)
    if s.startswith(TAG):
        done += 1; continue
    n = sum(1 for l in s.split('\n') if l.strip() == expect)
    if n != 1: raise SystemExit(f'180: {rel}: expected declaration {expect!r} x{n}')
    write(rel, TAG + '\n' + body)
    changed += 1
if changed == 0:
    print('180: already applied'); sys.exit(0)
print(f'180: LoopScrollRect.Runtime: {changed} files replaced by the cb18906158c4 source ({done} already done)')
