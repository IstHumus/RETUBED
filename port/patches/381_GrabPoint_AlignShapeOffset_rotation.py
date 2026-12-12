"""GrabPoint.AlignShapeOffset stores the whole shape-offset pose, rotation included (see port/REPAIRS.md #381). RUNTIME
(every grab of a Cylinder / Edge / Ball / BoxEdges grab point).

0x4C781A4 .. 0x4C78D6C. Point shape (or no mainPose): Pose.identity. Otherwise the palm is brought into the grab point's
space (localPalmRot = Inverse(transform.rotation) * hand.GetUnanimatedPalmRotation(), then * Inverse(pose palm
rotation)), and the shape picks the offset: Cylinder (shape 1, 0x4C788F0: slide clamped to +-shapeLength/2, roll from
SignedAngle(up, (rot*up).xy, forward) rounded to shapeRotationRounding steps, optional flip), Edge (2: slide + flip about
shapeFlipAxis by pi), Ball (3, 0x4C789C0: position Vector3.zero, rotation localPalmRot * Inverse(palm)), BoxEdges (4: best
of 12 edges x 2 faces, score -distance + angle/-180*0.2, angle 0 above 0.999999). The tail (0x4C78D0C..0x4C78D48) builds
the Pose and stores all 28 bytes - q0 at +0, q1 at +0xC - into shapeOffsetRight (+0x13C) when hand.hand != Left, else
shapeOffsetLeft (+0x120).
Checked against the machine code: the shape dispatch, the local-rotation products, the Cylinder / Edge flip tests and
clamps, the BoxEdges constants (-inf start, 0.999999 at 0x19AE7FC, 0.2 at 0x19AE5B8, -180 as 0xC3340000, 57.29578,
12 edges), the rounding / Euler constants (pi 0x19AE7E4, deg->rad 0x19AE94C), and the tail store. They match the
recovered C# except the store: Rewind wrote position and rotation.x, then `reference = ref shapeOffsetRight/Left;
goto IL_10ed;`, and #040 declared that ref local at IL_10ed itself, so the jump re-ran the declaration and
`reference.rotation = ...` went to a dummy. shapeOffsetLeft/Right kept a rotation of (x, 0, 0, 0) - or a stale one -
and a hand on such a grab point sat at the wrong angle. The declaration moves to the top of the method.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

N = 381
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/GrabPoint.cs'
if not os.path.exists(path(P)):
    print(f'{N}: Footlong not in this tree'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)
i = s.find(_resolve(s, _anchor('A1:1023:1:2:47:105a8267e46ae7c4:105a8267e46ae7c481e8340a:7cc5f3b2149e12f1ab599975')))  # anchor: 1 line(s) of GrabPoint.cs, CG__c__DisplayClass69_0.AlignShapeOffset
if i < 0: raise SystemExit(f'{N}: AlignShapeOffset not found')
OLD = ('\t\t\tIL_10ed:\n'
       '\t\t\tPose reference__unset = default;\n'
       '\t\t\tref Pose reference = ref reference__unset; // REPAIRED (port/REPAIRS.md #040)\n')
j = s.find(OLD, i)
if j < 0 or s.count(OLD) != 1: raise SystemExit(f'{N}: the IL_10ed declaration is not there exactly once')
s = s[:j] + '\t\t\tIL_10ed:\n' + s[j + len(OLD):]
HEAD = '\t\t\tVector3 euler = default;\n'
k = s.find(HEAD, i)
if k < 0 or k > i + 400: raise SystemExit(f'{N}: method head not as expected')
s = (s[:k] + '\t\t\tPose reference__unset = default;\n'
     f'\t\t\tref Pose reference = ref reference__unset; {TAG}: declared once, before the jumps to IL_10ed\n' + s[k:])
write(P, s)
print(f'{N}: GrabPoint.AlignShapeOffset stores the shape-offset rotation')
