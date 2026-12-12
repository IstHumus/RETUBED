"""Bag.SetWorldLocked: the lock / unlock sound is a 16-byte struct chosen by the new lock state (see port/REPAIRS.md
#174). RUNTIME. Same pattern as RetractableLever (#171).

0x4CB0D28: w20 = isActiveAndEnabled && Interactable.enabled && !Storable(+0xBC) && value. When it differs from
_worldLocked (+0xD0), after `Singleton<Audio>.I` (0x4CB0DC4): `cmp w20, #0` / `csel x9, 0x70, 0x80, ne` /
`csel x8, 0x78, 0x88, ne`, `ldr x21, [x19, x9]` / `ldr x22, [x19, x8]` -> x1/x2 of Audio.PlaySound(evt, transform)
(0x4CB0E14). worldLockSound is at 0x70 and worldUnlockSound at 0x80 (dump), FMODUnity.EventReference, 16 bytes each:
evt = locked ? worldLockSound : worldUnlockSound. Rewind left the two 8-byte loads opaque, so world-locking or
unlocking a bag threw before it played its sound, stored _worldLocked and set the rigidbody kinematic.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Bag.cs'
if not os.path.exists(path(P)):
    print('174: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #174)'
if _resolve(s, TAG) in s:
    print('174: already applied'); sys.exit(0)
old = _anchor('A1:288:7:0:406:2339b77f04fe4542:93e8a18a55b75b63ffc357f3:4393913f02583e0886f0e8bb')  # anchor: 7 line(s) of Bag.cs, BagGridStorage.SetWorldLocked
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'174: sound select x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''				evt = ((num != 0) ? worldLockSound : worldUnlockSound); {TAG}: csel 0x70 / 0x80 on the new lock state, 16 bytes
''')
write(P, s)
print('174: Bag.SetWorldLocked lock / unlock sound')
