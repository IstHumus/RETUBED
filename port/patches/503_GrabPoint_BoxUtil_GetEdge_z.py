"""GrabPoint.BoxUtil.GetEdge: edges 4, 7, 9, 10 and 11 get their z coordinates. RUNTIME.

GetEdge(boxSize, margin, edgeIndex, out edgeStart, out edgeEnd, out tangent, out faceR, out faceL) returns one of the
12 edges of a box (BoxEdges grab shape). Machine code GrabPoint::GetEdge 0x4C77410 (s9/s11/s12 = size x/y/z,
s8 = 0.5, s10 = -0.5; edge z start/end end up in s14/s15):
  edge 6  0x4C778DC: fmul s14, s12, s8 (z*0.5)          ; C# num4 = boxSize.z * 0.5f       (kept)
  edge 4  0x4C77CF8: fmul s14, s12, s8 @0x4C77DA4        ; C# lost it: num4 stayed 0
  edge 5  0x4C7765C: fmul s14, s12, s8 @0x4C77708        ; C# num = boxSize.z * 0.5f        (kept)
  edge 7  0x4C77C18: fmul s14, s12, s8 @0x4C77CC8        ; C# lost it: num stayed 0
  edge 8  0x4C77570: fmul s14, s12, s8 ; fnmul s15, s12, s8   ; C# num2 / num3 = +-z*0.5  (kept)
  edge 9  0x4C77A70: fmul s14, s12, s8 ; fnmul s15, s12, s8 @0x4C77B28
  edge 10 0x4C77DD4: fmul s14, s12, s8 ; fnmul s15, s12, s8 @0x4C77E88
  edge 11 0x4C77734: fmul s14, s12, s8 ; fnmul s15, s12, s8 @0x4C777EC   ; C# lost all three: num2 = num3 = 0
Rewind declared num / num2 / num3 / num4 = 0f at the top and kept their assignment in one arm of each pair of edges
(the compiler had hoisted the shared z*0.5 into a register). Edges 4 and 7 therefore lay in the z = 0 plane instead
of z = +size.z/2, and edges 9, 10, 11 (the z-axis edges) collapsed to a point. Fix: the same assignments in the arms
that lost them (one-path assignment, #491 class).
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path

N = 503
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
REL = 'Footlong/Footlong/GrabPoint.cs'

if not os.path.exists(path(REL)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)

s = read(REL)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
I = '\t\t\t\t\t\t'
J = '\t\t\t\t\t'
SITES = [
    # edge 4
    (f'{I}tangent = Vector3.right;\n{I}faceR = Vector3.up;\n{I}num16 = boxSize.y * -0.5f;\n',
     f'{I}tangent = Vector3.right;\n{I}faceR = Vector3.up;\n{I}num16 = boxSize.y * -0.5f;\n'
     f'{I}num4 = boxSize.z * 0.5f; {TAG}: edge 4 fmul s14, s12, s8 @0x4C77DA4\n'),
    # edge 7
    (f'{I}tangent = Vector3.down;\n{I}faceR = Vector3.right;\n{I}num13 = boxSize.x * -0.5f;\n',
     f'{I}tangent = Vector3.down;\n{I}faceR = Vector3.right;\n{I}num13 = boxSize.x * -0.5f;\n'
     f'{I}num = boxSize.z * 0.5f; {TAG}: edge 7 fmul s14, s12, s8 @0x4C77CC8\n'),
    # edge 11
    (f'{I}tangent = Vector3.forward;\n{I}faceR = Vector3.right;\n{I}num20 = boxSize.y * 0.5f;\n{I}num19 = boxSize.x * -0.5f;\n',
     f'{I}tangent = Vector3.forward;\n{I}faceR = Vector3.right;\n{I}num20 = boxSize.y * 0.5f;\n{I}num19 = boxSize.x * -0.5f;\n'
     f'{I}num2 = boxSize.z * 0.5f; {TAG}: edge 11 fmul s14, s12, s8 @0x4C777EC\n'
     f'{I}num3 = 0f - boxSize.z * 0.5f; {TAG}: edge 11 fnmul s15, s12, s8 @0x4C777F0\n'),
    # edge 10
    (f'{I}tangent = Vector3.forward;\n{I}faceR = Vector3.down;\n{I}num19 = boxSize.x * 0.5f;\n{I}num20 = boxSize.y * 0.5f;\n',
     f'{I}tangent = Vector3.forward;\n{I}faceR = Vector3.down;\n{I}num19 = boxSize.x * 0.5f;\n{I}num20 = boxSize.y * 0.5f;\n'
     f'{I}num2 = boxSize.z * 0.5f; {TAG}: edge 10 fmul s14, s12, s8 @0x4C77E88\n'
     f'{I}num3 = 0f - boxSize.z * 0.5f; {TAG}: edge 10 fnmul s15, s12, s8 @0x4C77E8C\n'),
    # edge 9
    (f'{J}tangent = Vector3.forward;\n{J}faceR = Vector3.left;\n{J}num19 = boxSize.x * 0.5f;\n{J}num20 = boxSize.y * -0.5f;\n',
     f'{J}tangent = Vector3.forward;\n{J}faceR = Vector3.left;\n{J}num19 = boxSize.x * 0.5f;\n{J}num20 = boxSize.y * -0.5f;\n'
     f'{J}num2 = boxSize.z * 0.5f; {TAG}: edge 9 fmul s14, s12, s8 @0x4C77B28\n'
     f'{J}num3 = 0f - boxSize.z * 0.5f; {TAG}: edge 9 fnmul s15, s12, s8 @0x4C77B2C\n'),
]
for old, new in SITES:
    if s.count(old) != 1:
        raise SystemExit(f'{N}: anchor x{s.count(old)}: {old.strip()[:120]}')
    s = s.replace(old, new)
write(REL, s)
print(f'{N}: GrabPoint.BoxUtil.GetEdge edges 4, 7, 9, 10, 11 get their z coordinates')
