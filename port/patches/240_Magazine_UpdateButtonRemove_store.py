"""Magazine.UpdateButtonRemove: a round pushed off the magazine over a storage goes into it (see port/REPAIRS.md #240).
RUNTIME.

0x4E4F64C. When the thumb push removes the top round (pushT >= 1), the round is instantiated; if it has a Storable and
IStorage.CheckForHoveringOverStorage(hand.HoverPosition, storable, ...) finds a storage (0x4E4FFB8), the code at
0x4E4FFC0..0x4E4FFE0 does: x2 = hoveringStorage ([sp+0x28], null-checked), x3 = the Storable ([sp+0x38], the first
argument of the check), x1 = the IStorage klass (slot 0xA3E8D70), w0 = 8, w4 = 1, w5 = w6 = 0, `bl 0x4103314`.
0x4103314 (v200584; Rewind's source names it by the v200551 address 0x40F4444, see 000_build_map.v200584.tsv) is
IL2CPP's interface-dispatch thunk: it finds the interface in the object's klass interface-offset table
([klass+0xB0], count [klass+0x12E]), loads the method of slot w0 and tail-calls it with (obj, x3, w4&1, w5&1, w6&1).
IStorage slot 8 is Store(Storable storable, bool easeIn, bool ignoreTransform = false, bool isPlayerInput = false)
(dump.cs, Slot: 8). So: hoveringStorage.Store(storable, easeIn: true, ignoreTransform: false, isPlayerInput: false).
Rewind left it as an effect, which threw when a round thumbed off a magazine was over a storage slot (the round was
left loose, the magazine's update threw for that frame).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Magazine.cs'
if not os.path.exists(path(P)):
    print('240: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #240)'
if _resolve(s, TAG) in s:
    print('240: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'240: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:5381:2:1:94:cb4d7ced22893753:18901af3afcc53b7aa26fe36:44385b46884f9029c15bfc30'), f'''								hoveringStorage.Store(component2, easeIn: true, ignoreTransform: false, isPlayerInput: false); {TAG}: 0x4103314 = interface dispatch, IStorage slot 8 (Store), w4 = 1, w5 = w6 = 0
''', 'store')  # anchor: 2 line(s) of Magazine.cs, result.UpdateButtonRemove
sub(_anchor('A1:5144:2:0:158:ee960e31aa57310a:d5e8d8c9b8a4c862142be608:fea6cd4ecfdb02aaf63f2cde'), '', 'note')  # anchor: 2 line(s) of Magazine.cs, result.UpdateButtonRemove
write(P, s)
print('240: Magazine.UpdateButtonRemove store into hovered storage')
