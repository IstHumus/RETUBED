"""Player.MeleeHit sets the cooldown of the hurt sound it played (see port/REPAIRS.md #373). RUNTIME.

0x4D0F598: x21 = &_hurtSoundTimer (this +0x1CC, 0x4D0F730); no armor -> test that timer, sound at +0xB0; armor that
blocked -> `ldr x0,[x21,#8]!` (_hurtArmorBlockedSoundTimer +0x1D4), sound +0xC0; armor penetrated -> `ldr x0,[x21,#0x10]!`
(_hurtArmorPenetratedSoundTimer +0x1DC), sound +0xD0; each skips the sound while its timer runs, and the shared tail
plays it (Audio.PlaySound 0x4D0F8D4) and calls BoolTimer.Set(x21, 0.2) (0x4D0F8E8; 0.2 at 0x19AE5B8). Rewind declared
the ref local for the selected timer at the label of that tail (IL_041f) and #040 initialized it there from a dummy,
so every `goto IL_041f` re-ran the declaration and the 0.2 s cooldown was set on the dummy: melee hits on the player
could repeat the hurt sound on every hit. The declaration moves to the top of the method.
(The same shape in Player.ProjectileHit is fine: its declaration sits before the branches, not at the tail's label.)
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

N = 373
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/Player.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if _resolve(s, TAG) in s:
    print(f'{N}: already applied'); sys.exit(0)
i = s.find(_resolve(s, _anchor('A1:3733:1:2:86:cca5654078eac2ec:cca5654078eac2ec9cf8f368:c24d17c44e00d02446afa7a5')))  # anchor: 1 line(s) of Player.cs, of.MeleeHit
if i < 0: raise SystemExit(f'{N}: MeleeHit not found')
end = s.find('\n\t\t}\n', i)
DECL = ('\t\t\tBoolTimer reference__unset = default;\n'
        '\t\t\tref BoolTimer reference = ref reference__unset; // REPAIRED (port/REPAIRS.md #040)\n')
j = s.find(_resolve(s, DECL), i)
if j < 0 or j > end or s.rfind('IL_041f:', i, j) < 0: raise SystemExit(f'{N}: the IL_041f declaration is not there')
s = s[:j] + s[j + len(DECL):]
HEAD = '\t\t\tEventReference evt = default;\n'
k = s.find(_resolve(s, HEAD), i)
if k < 0 or k > i + 400: raise SystemExit(f'{N}: method head not as expected')
k += len(HEAD)
s = (s[:k] + '\t\t\tBoolTimer reference__unset = default;\n'
     f'\t\t\tref BoolTimer reference = ref reference__unset; {TAG}: declared once, before the jumps to IL_041f\n' + s[k:])
write(P, s)
print(f'{N}: Player.MeleeHit sets the selected hurt-sound timer')
