"""SosigLink.BluntHit plays the blunt-hit sound it selects (see port/REPAIRS.md #371). RUNTIME.

0x5053D9C, 0x5054448..0x50544DC: soundClass (summary +0x154) 0 -> body.bluntHitSoundSmall (+0x3A8), 2 -> Large
(+0x388), 3 -> Punch (+0x3B8), anything else -> Med (+0x398); both halves of that EventReference's GUID go to
Audio.PlaySound(e, soundParams) (0x50544DC), then sosig.soundState.lastBluntSoundTime = timeSinceLevelLoad.
Rewind declared the ref local that holds the selection at the label the four branches jump to (IL_0707), and #040
initialized it there from a dummy: every `goto IL_0707` ran the declaration again and dropped the selected field, so
the sound played with GUID words 1, 2 and 4 zero (only Data3 was kept in a separate local) - no blunt-hit sound on
sosigs. The declaration moves to the top of the method, so the jump no longer resets it.
v200596 (melee hit registration: BluntHitSummary lost `impulse`, the impact effect's speed is 1) left the sound
selection as it was; only the label renumbered (IL_06df), so it is found by the declaration #040 put after it.
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

N = 371
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/AI/SosigLink.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
i = s.find(_resolve(s, _anchor('A1:857:1:2:45:924e230261b73a66:924e230261b73a667e12394c:da2bb2cabd897c8b53d6b131')))  # anchor: 1 line(s) of NaniteCube.cs, CG_delayedShatter_d__22.BluntHit
if i < 0 or s.count(_resolve(s, _anchor('A1:857:1:2:45:924e230261b73a66:924e230261b73a667e12394c:da2bb2cabd897c8b53d6b131'))) != 1: raise SystemExit(f'{N}: BluntHit not found')  # anchor: 1 line(s) of NaniteCube.cs, CG_delayedShatter_d__22.BluntHit
end = s.find(_resolve(s, _anchor('A1:1161:2:0:30:e3b0c44298fc1c14:3bebac9e85b72b43de571ba8:111be101ede186839f2ab87e')), i)  # anchor: 2 line(s) of SosigLink.cs, CutState.BluntHit
# the label is a temporary (IL_0707 on v200584, IL_06df on v200596): found by what follows it
OLD = re.compile(r'\t\t\t(IL_\w+):\n'
                 r'\t\t\tEventReference reference__unset = default;\n'
                 r'\t\t\tref EventReference reference = ref reference__unset; // REPAIRED \(port/REPAIRS\.md #040\)\n')
m = OLD.search(s, i)
if not m or m.start() > end: raise SystemExit(f'{N}: the declaration at the jump label (IL_0707 on v200584) is not there')
j = m.start()
s = s[:j] + f'\t\t\t{m.group(1)}:\n' + s[m.end():]
HEAD = '\t\t\tProjectileEvent evt = default;\n'
k = s.find(HEAD, i)
if k < 0 or k > s.find('if ((object)rigidbody != null)', i): raise SystemExit(f'{N}: method head not as expected')
k += len(HEAD)
s = (s[:k] + '\t\t\tEventReference reference__unset = default;\n'
     f'\t\t\tref EventReference reference = ref reference__unset; {TAG}: declared once, before the jumps to {m.group(1)}\n' + s[k:])
write(P, s)
print(f'{N}: SosigLink.BluntHit keeps its sound selection')
