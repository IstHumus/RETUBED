"""Revolver.KeyframeAnimation.GetValue: past the last keyframe -> the last keyframe's value (see port/REPAIRS.md #241).
RUNTIME.

0x4E8C940 (used by the revolver's cylinder stop / cylinder rotation animations). With more than two keyframes the loop
(0x4E8C9D8) finds the first keyframe whose position is not below `position`; when none is (index == Length,
0x4E8C9F4..0x4E8CA10): `x9 = (Length << 32) - (1 << 32); x8 = keyframes + (x9 asr 29); ldr s0, [x8, #0x24]` -
keyframes[Length - 1].value (Keyframe = 8 bytes, value at +4, elements from +0x20). Rewind read the element address
as a KeyframeAnimation and left it as an opaque, which threw whenever a revolver part was driven past its last
keyframe. Repaired: return keyframes[num - 1].value. The other paths (0 keyframes -> 0, 1 or index 0 -> keyframes[0]
.value, 2 keyframes and the bracketing pair -> clamped lerp) were checked against the same function.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/Revolver.cs'
if not os.path.exists(path(P)):
    print('241: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #241)'
if _resolve(s, TAG) in s:
    print('241: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'241: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


sub(_anchor('A1:2643:5:0:276:b67ef60e9f86d81d:676899b0d52013ed03bd0ab8:c6fd31d32c6ddc963b7673ff'), f'''									return keyframes[num - 1].value; {TAG}: [keyframes + 0x20 + 8 * (Length - 1) + 4]
''', 'last keyframe')  # anchor: 5 line(s) of Revolver.cs, Keyframe.GetValue
sub(_anchor('A1:2589:3:0:243:b6a9c4abdc85a743:e16e46b485049cb4cb8e7624:094200d93061b05ca272ff38'), '''				KeyframeAnimation keyframeAnimation = default;
''', 'note')  # anchor: 3 line(s) of Revolver.cs, Keyframe.GetValue
write(P, s)
print('241: Revolver.KeyframeAnimation.GetValue last keyframe')
