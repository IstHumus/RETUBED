"""RetractableLever.Update: the extend / retract sound is a 16-byte struct chosen by `retracted` (see port/REPAIRS.md #171).
RUNTIME.

0x4CD586C, the start of a new animation: after `Audio i = Singleton<Audio>.I` (0x4CD598C) the code picks the field
offsets with `cmp w8(retracted), #0` / `csel x9, 0x44, 0x54, eq` / `csel x8, 0x4C, 0x5C, eq` and loads the two
halves `ldr x20, [x19, x9]` / `ldr x21, [x19, x8]`: extendSound is at 0x44 and retractSound at 0x54 (dump), each an
FMODUnity.EventReference of 16 bytes (its GUID), passed in x1/x2 to Audio.PlaySound(evt, transform) at 0x4CD59E0.
So `evt = retracted ? retractSound : extendSound`. Rewind left both 8-byte loads opaque and rebuilt the GUID field by
field; the first Opaque threw as soon as a lever started to move (seen in the Hub when the kit activates the
FacilityPanel), after the animation state was set but before the sound and `interactable.enabled = !retracted`:
the lever moved silently and its Interactable kept the state of the previous position (grabbable while retracted,
or not grabbable once extended).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/RetractableLever.cs'
if not os.path.exists(path(P)):
    print('171: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #171)'
if _resolve(s, TAG) in s:
    print('171: already applied'); sys.exit(0)
old = _anchor('A1:93:7:0:384:b5ebf9be346afd92:ba5ff19501e2ee637429d142:6b518d13d27762f243ca9f96')  # anchor: 7 line(s) of RetractableLever.cs, RetractableLever.Update
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'171: sound select x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''				evt = ((!flag3) ? extendSound : retractSound); {TAG}: csel 0x44 / 0x54 on `retracted`, 16 bytes
''')
write(P, s)
print('171: RetractableLever.Update extend / retract sound')
