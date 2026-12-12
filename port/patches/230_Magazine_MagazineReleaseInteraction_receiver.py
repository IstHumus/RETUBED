"""Magazine.MagazineReleaseInteraction.Update: the press position is always written to the interaction itself (see
port/REPAIRS.md #230). RUNTIME.

0x4E59284 (x19 = this, x20 = magazine). The press MoveTowards stores through x8 (`str s0, [x8, #0x80]` at 0x4E59524,
pressPosNrm). On the button-pressed path (0x4E59820) x8 = x19; on the other path (0x4E59460) `csel x8, xzr, xzr, le`
makes x8 = 0 and `csel w9, wzr, wzr, le` the pressing flag 0, and at 0x4E594C8 `cbz w9` -> 0x4E594E0 `mov x8, x0`
with x0 = x19 (set at 0x4E59474). So the receiver is `this` on both paths; the zero in x8 is never dereferenced.
Rewind turned that zero into `__Rewind.Reference<MagazineReleaseInteraction>(0)` and evaluated it eagerly, which
threw on every Update of every magazine whose release interaction is not being pressed (295,769 times in
boot_w1_stilts.log): the magazine's OnUpdate stopped there, so its release press, catch position, hand poses and
release sounds never ran. Repaired: that slot holds null (unused on that path: num4 == 0 selects
magazineReleaseInteraction2 = this, as the machine code selects x0).

The rest of the method was checked against the machine code: reach / press MoveTowards (times at +0x20/+0x24 and
+0x28/+0x2C chosen by lastHand == Left), the reach target 1 while pressed or while pressPosNrm > 0, the press target
(reach >= 1 ? 1 : 0) while pressed else 0, SetMagazineInteractionCatchPos(index, Left ? press : -1, Left ? -1 : press)
when index >= 0 && IsInserted, the three SetPoseBlending calls, the 0.8 / 0.2 thresholds (0x19AE414 / 0x19AE5B8) and
the sound flags (strh 0x100 / 1 at +0x8C). No other defect.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Magazine.cs'
if not os.path.exists(path(P)):
    print('230: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #230)'
if _resolve(s, TAG) in s:
    print('230: already applied'); sys.exit(0)
old = _anchor('A1:297:2:0:131:a47f9584d4db7c01:f9ca9d8856fd5d477b569b36:e72d9e257263f222f7088432')  # anchor: 2 line(s) of Magazine.cs, MagazineReleaseInteraction.Update
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'230: receiver x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''				MagazineReleaseInteraction magazineReleaseInteraction = null; {TAG}: x8 = 0 here, unused (w9 = 0 selects x0 = this at 0x4E594E0)
''')
write(P, s)
print('230: Magazine.MagazineReleaseInteraction.Update press receiver')
