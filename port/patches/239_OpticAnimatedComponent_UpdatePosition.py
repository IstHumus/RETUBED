"""OpticAnimatedComponent.UpdatePosition: no target position -> Vector3.zero offset (see port/REPAIRS.md #239). RUNTIME.

0x4E7EF14 (animated optic parts: flip-up covers, magnifier levers, ...). x8 = _targetIndex (+0x64). When it is >= 0
the position offset is read from _positions[_targetIndex] (+0x40, 0x30-byte elements, Position at +0); when it is < 0
(0x4E7EF74..0x4E7EFB0) from the static fields of the class at slot 0xA3C3750 -> 0xA5C3628 ([klass + 0xB8], offset 0,
three floats) - the same slot #177 identified as Vector3's statics, i.e. Vector3.zero. Rewind left that path as a
`__statics()` pointer cast to ComponentPosition*, which threw whenever an animated optic component had no target.
Repaired: a ComponentPosition whose Position is Vector3.zero (only Position is read through the reference; the
rotation path reads _positions[targetIndex] only when targetIndex >= 0, else Quaternion.identity). The rest of the
method (Euler with the 0x3C8EFA35 = deg-to-rad constant inlined, the start * target product, Slerp, clamped lerp,
SetLocalPositionAndRotation) was read against the same function.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/OpticAnimatedComponent.cs'
if not os.path.exists(path(P)):
    print('239: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #239)'
if _resolve(s, TAG) in s:
    print('239: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'239: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:292:2:0:152:a67424ea3207cd02:451445a077d7a5277130a8df:81709bba984b3d4fe02a2745'), f'''			ComponentPosition noTargetPosition = default; {TAG}: no target -> Vector3.zero (statics of slot 0xA5C3628, offset 0)
			noTargetPosition.Position = Vector3.zero; {TAG}
			ref ComponentPosition reference = ref targetIndex < 0 ? ref noTargetPosition : ref _positions[targetIndex]; {TAG}
''', 'statics reference')  # anchor: 2 line(s) of OpticAnimatedComponent.cs, ComponentPosition.UpdatePosition
sub(_anchor('A1:283:2:0:105:746adbb521f63d84:4b2992a884985e9423b33943:1b2938ce117236e57cdafeeb'), '', 'note')  # anchor: 2 line(s) of OpticAnimatedComponent.cs, ComponentPosition.UpdatePosition
write(P, s)
print('239: OpticAnimatedComponent.UpdatePosition zero offset')
