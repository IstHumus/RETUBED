"""GrabPoint.RecursiveBlendPose gets its local function GetHoldPoseOffset back (the palm-to-palm hold offset). RUNTIME.

Found by the dropped-call survey (_analysis/work/dropcalls): the machine code of the compiler-generated local function
<RecursiveBlendPose>g__GetHoldPoseOffset|69_0 (0x4C79E00, `Pose (ref <>c__DisplayClass69_0)`, `this` in x0, the
closure {<>4__this, hand @+8, poseIndex @+0xC} by ref in x1, the Pose returned through x8) calls
HandPose.GetPalmPosition / GetPalmRotation twice, Quaternion.Inverse, Quaternion * Vector3 and Pose..ctor; none of
these calls exists in the recovered C#. Rewind's C# writer dropped the local function (its calls were left as
`GetHoldPoseOffset()` with no declaration, a compile error), and #069's hand repair made them
`GetHoldPoseOffset(hand)`, which binds to the PUBLIC GrabPoint.GetHoldPoseOffset(XRHand) - the per-hand result of the
previous blend (holdPoseOffsetRight / Left). So every alternate pose with hold-pose influence blended in a stale,
self-feeding offset instead of the offset between the main pose's palm and the alternate pose's palm.

0x4C79E00, instruction by instruction:
  x9  = this.mainPose (+0x58)                          null -> NRE
  x10 = hand == Left (closure +8 == 0) ? 0x18 : 0x20     HandPoseAsset.leftHandPose / rightHandPose
  x11 = this.alternatePoses (+0x60)                    null -> NRE; poseIndex (closure +0xC) bounds-checked
  x11 = alternatePoses[poseIndex].poseAsset            (element 32 bytes, field +8) null -> NRE
  x21 = mainPose.<hand>HandPose ; x20 = poseAsset.<hand>HandPose
  bl GetPalmPosition(x21) ; bl GetPalmRotation(x21) ; bl GetPalmPosition(x20) ; bl GetPalmRotation(x20)
  bl Quaternion.Internal_Inverse(rotA)                 inv
  bl Quaternion.op_Multiply(inv, posB - posA)          (s4..s6 = B.x-A.x, B.y-A.y, B.z-A.z)
  inline quaternion product inv * rotB                 (x = inv.w*b.x + inv.x*b.w + inv.y*b.z - inv.z*b.y ...)
  bl Pose..ctor(ret, position, rotation)
Called from RecursiveBlendPose at 0x4C79924, 0x4C799B0, 0x4C79CD0 with x0 = this, x1 = the method's one closure
(sp+0xA0, filled once from the parameters hand / poseIndex) - the three `GetHoldPoseOffset(hand)` sites of the C#.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (wp-export)

N = 440
TAG = f'// REPAIRED (port/REPAIRS.md #{N})'
P = 'Footlong/Footlong/GrabPoint.cs'
if not os.path.exists(path(P)):
    print(f'{N}: no Footlong in the tree - nothing to do'); sys.exit(0)
s = read(P)
if TAG in s:
    print(f'{N}: already applied'); sys.exit(0)

CALL1 = _anchor('A1:1720:1:8:42:87c815d7c75d2135:87c815d7c75d213569659e97:7fbcbe2d9d042ff390186e43')  # anchor: 1 line(s)
CALL2 = 'num4 = GetHoldPoseOffset(hand); // REPAIRED (port/REPAIRS.md #069, v200584): the Pose came back through the frame'
if s.count(_resolve(s, CALL1)) != 1 or s.count(CALL2) != 2 or s.count('GetHoldPoseOffset(hand)') != 3:
    raise SystemExit(f'{N}: call-site anchors x{s.count(_resolve(s, CALL1))} / x{s.count(CALL2)} / '
                     f'GetHoldPoseOffset(hand) x{s.count("GetHoldPoseOffset(hand)")}')
s = s.replace(_resolve(s, CALL1), f'holdPoseOffset2 = GetHoldPoseOffset_69_0(); {TAG}: the local function, bl 0x4C79E00 at 0x4C79924')
s = s.replace(CALL2, f'num4 = GetHoldPoseOffset_69_0(); {TAG}: the local function (0x4C79E00), not the public '
                     'GetHoldPoseOffset(hand); the Pose came back through the frame (#069)')

ANCHOR = '\t\t\tstatic void BlendHoldPose(BlendBehaviour blendBehaviour7, ref Pose holdPose, Pose holdPoseToBlendIn)\n'
if s.count(ANCHOR) != 1:
    raise SystemExit(f'{N}: BlendHoldPose anchor x{s.count(ANCHOR)}')
LOCAL = f'''\t\t\tPose GetHoldPoseOffset_69_0() {TAG}: <RecursiveBlendPose>g__GetHoldPoseOffset|69_0, 0x4C79E00 (dropped by Rewind's C# writer)
\t\t\t{{ {TAG}
\t\t\t\tHandPose fromPose = (CS_CG__8__locals16.hand != Input.XRHand.Left) ? mainPose.rightHandPose : mainPose.leftHandPose; {TAG}
\t\t\t\tHandPoseAsset toAsset = alternatePoses[CS_CG__8__locals16.poseIndex].poseAsset; {TAG}
\t\t\t\tHandPose toPose = (CS_CG__8__locals16.hand != Input.XRHand.Left) ? toAsset.rightHandPose : toAsset.leftHandPose; {TAG}
\t\t\t\tVector3 fromPalmPosition = fromPose.GetPalmPosition(); {TAG}
\t\t\t\tQuaternion fromPalmRotation = fromPose.GetPalmRotation(); {TAG}
\t\t\t\tVector3 toPalmPosition = toPose.GetPalmPosition(); {TAG}
\t\t\t\tQuaternion toPalmRotation = toPose.GetPalmRotation(); {TAG}
\t\t\t\tQuaternion inverse = Quaternion.Inverse(fromPalmRotation); {TAG}
\t\t\t\treturn new Pose(inverse * (toPalmPosition - fromPalmPosition), inverse * toPalmRotation); {TAG}
\t\t\t}} {TAG}
'''
s = s.replace(ANCHOR, LOCAL + ANCHOR)
write(P, s)
print(f'{N}: GrabPoint.RecursiveBlendPose calls its GetHoldPoseOffset local function again (3 sites)')
