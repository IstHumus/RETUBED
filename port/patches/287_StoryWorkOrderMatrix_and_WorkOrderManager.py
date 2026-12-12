"""StoryWorkOrderMatrix() and WorkOrderManager.OnEventTracked (see port/REPAIRS.md #287). RUNTIME.

1. StoryWorkOrderMatrix() (0x4EC98A8), a MonoBehaviour: `ldr q0, [0x1A0DFB0]` = the 64-bit lengths vector (6, 30)
   (u64 0x6, 0x1E), `bl 0x48A1224` (il2cpp GenArrayNew) with the WorkOrderDefinition[,] class (slot 0xA3F3710), stored
   to Matrix (+0x20), then the MonoBehaviour base constructor - the same shape as WorkOrderMatrix (#139). Rewind left
   the array creation opaque, so every StoryWorkOrderMatrix threw while Unity constructed it (before Odin could
   deserialize its matrix). Repaired: new WorkOrderDefinition[6, 30].
2. WorkOrderManager.OnEventTracked (0x4C4DBA4): for EventType.Shoot (7), not yet received, payload of length 1 whose
   element is exactly a string (klass == il2cpp_defaults.string_class, [0xA3C3508] + 0x90): `ldp x9, x1, [klass,
   #0x168]; blr x9` - vtable slot (0x168 - 0x138) / 16 = 3 = Object.ToString() - then String.Equals(result, "")
   (0x87743C0, literal '' 0xA3C3510); true -> workorderReceived (+0x21) = true. Rewind left the virtual call as an
   indirect-call opaque. Repaired: obj.ToString().Equals("").
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

TAG = '// REPAIRED (port/REPAIRS.md #287)'


def patch(P, subs, label):
    if not os.path.exists(path(P)):
        print(f'287: {P} not in this tree'); return
    s = read(P)
    if _resolve(s, TAG) in s:
        print(f'287: {label} already applied'); return
    for old, new, what in subs:
        if s.count(_resolve(s, old)) != 1: raise SystemExit(f'287: {label} {what} x{s.count(_resolve(s, old))}')
        s = s.replace(_resolve(s, old), new)
    write(P, s)
    print(f'287: {label}')


patch('Footlong/Footlong/StoryWorkOrderMatrix.cs', [
    (_anchor('A1:20:3:0:304:335ad561df1c4687:30c51dd755c18674a4618827:4a4f6fecbb4910262cafb0c3'), f'''			Matrix = new WorkOrderDefinition[6, 30]; {TAG}: GenArrayNew with the lengths vector at 0x1A0DFB0 = (6, 30)
''', 'matrix'),  # anchor: 3 line(s) of StoryWorkOrderMatrix.cs, GridCell
], 'StoryWorkOrderMatrix() Matrix = new WorkOrderDefinition[6, 30]')

patch('Footlong/WorkOrderManager.cs', [
    (_anchor('A1:447:3:0:148:aa12da3489f6be28:b5edeb7a94e9d765917d2c2b:065695c0d3ab76866c71d7a7'), f'''			if (obj.ToString().Equals("")) {TAG}: string vtable slot 3 (Object.ToString) via [klass + 0x168]
''', 'ToString call'),  # anchor: 3 line(s) of WorkOrderManager.cs, CG_unlockCooldownCoroutine_d__40.OnEventTracked
    (_anchor('A1:439:2:0:92:cd3d21d7c5c5d82b:89cbd31a99da52afeb9cce3d:4409b42c6ae71b3b24e54e3c'), '', 'note'),  # anchor: 2 line(s) of WorkOrderManager.cs, CG_unlockCooldownCoroutine_d__40.OnEventTracked
], 'WorkOrderManager.OnEventTracked ToString')
