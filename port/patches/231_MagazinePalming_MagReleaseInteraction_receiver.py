"""MagazinePalming.MagPalmInteraction.MagReleaseInteraction.Update: the press position is always written to the
interaction itself (see port/REPAIRS.md #231). RUNTIME.

0x4E652AC (x19 = this). The same shape as #230: the press MoveTowards stores through x9 (`str s0, [x9, #0x88]` at
0x4E654E8, _pressPosNrm). Button pressed (0x4E653FC): x9 = x19, w10 = 1. Otherwise (0x4E65428): `csel x9, xzr, xzr, le`
and `csel w10, wzr, wzr, le` give x9 = 0, w10 = 0, and at 0x4E65488 `cbz w10` -> 0x4E654A4 `mov x9, x0` with
x0 = x19 (0x4E65434). The receiver is `this` on both paths. Rewind evaluated the zero as
`__Rewind.Reference<MagReleaseInteraction>(0)`, which threw on every update of a palmed magazine whose release is not
pressed (59,075 times in boot_w1_stilts.log), so UpdateMagReleaseInteractions stopped there. Repaired: that slot holds
null (unused on that path: num5 == 0 selects magReleaseInteraction = this, as the machine code selects x0).

The rest of the method was checked against the machine code (held / handedness / LockThreshold - _unlockMargin /
HasMagazineInteractionID gate, _lastHand written before GetButton, reach and press MoveTowards with the left-hand times
at +0x24 / +0x2C, SetMagazineInteractionCatchPos(index, Left ? press : -1, Left ? -1 : press) when index >= 0, the
pose blending on palmInteraction._magazinePalmGrabPoint (+0x30), return true only when a position changed). No other
defect.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/MagazinePalming.cs'
if not os.path.exists(path(P)):
    print('231: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #231)'
if _resolve(s, TAG) in s:
    print('231: already applied'); sys.exit(0)
old = _anchor('A1:174:2:0:103:991139d5c78c770d:3f65929ecb201dd54ef7d5ab:11d4070b10ddb8c2de8dfc0a')  # anchor: 2 line(s) of MagazinePalming.cs, MagReleaseInteraction.Update
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'231: receiver x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''					magReleaseInteraction2 = null; {TAG}: x9 = 0 here, unused (w10 = 0 selects x0 = this at 0x4E654A4)
''')
write(P, s)
print('231: MagazinePalming.MagReleaseInteraction.Update press receiver')
