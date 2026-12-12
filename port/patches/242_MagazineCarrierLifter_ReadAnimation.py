"""MagazineCarrierLifter.ReadAnimation: past the last middle keyframe (see port/REPAIRS.md #242). RUNTIME.

0x4E5DCA8 (the round carrier / lifter animation of tube- and box-fed guns). The loop (0x4E5DCD4) counts the middle
keyframes whose pos is below posNrm; when all are (index == Length, 0x4E5DCF8..0x4E5DD54):
`x9 = (Length << 32) - (1 << 32); x8 = middle + (x9 asr 29); ldp s5, s1, [x8, #0x20]` - s5 = middle[Length - 1].pos,
s1 = middle[Length - 1].value (Keyframe = { pos, value }, 8 bytes) - then
t = (pos != 1) ? clamp01((posNrm - pos) / (1 - pos)) : 0, result = value + (animation.pos1 [x1+0x10] - value) * max(t, 0).
Rewind left the element address and its two loads as opaques (the arithmetic after them was right), which threw
whenever the lifter was driven past its last keyframe. Repaired: the two fields of middle[num - 1]. The other paths
(no middle keyframes, before the first, between two) were checked against the same function.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/MagazineCarrierLifter.cs'
if not os.path.exists(path(P)):
    print('242: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #242)'
if _resolve(s, TAG) in s:
    print('242: already applied'); sys.exit(0)


def sub(old, new, what):
    global s
    if s.count(_resolve(s, old)) != 1: raise SystemExit(f'242: {what} x{s.count(_resolve(s, old))}')
    s = s.replace(_resolve(s, old), new)


T = '\t' * 7
sub(f'''{T}long num7 = __Rewind.Opaque<long>("__address(__reference_arithmetic((t9 + (((conv.i8(t10) << 32) + -4294967296L) >> 29))))");
{T}int value = __Rewind.Opaque<int>("__load4(__address((t15 + 32L)))");
{T}int value2 = __Rewind.Opaque<int>("__load4(__address((t15 + 36L)))");
''', f'''{T}int value = BitConverter.SingleToInt32Bits(middle[num - 1].pos); {TAG}: [middle + 0x20 + 8 * (Length - 1)]
{T}int value2 = BitConverter.SingleToInt32Bits(middle[num - 1].value); {TAG}: [... + 4]
''', 'last keyframe')
sub(_anchor('A1:1191:2:0:224:7983574bf086ee3b:76dc1bea425d780d79b7ead8:ef2ec5cd457a81ddeb8ea807'), '', 'note')  # anchor: 2 line(s) of MagazineCarrierLifter.cs, RoundCarrierData.ReadAnimation
write(P, s)
print('242: MagazineCarrierLifter.ReadAnimation last keyframe')
