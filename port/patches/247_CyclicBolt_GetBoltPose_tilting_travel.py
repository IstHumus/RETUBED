"""CyclicBolt.GetBoltPose: a tilting bolt also travels back over the unlock distance (see port/REPAIRS.md #247). RUNTIME.
Lost assignment (silent).

0x4EE21C4. num6 = clamp01(boltPosNrm / clamp01(boltUnlockDistance / cycleLength)); the pose's z travel s9 starts as
Vector3.zero.z (0x4EE2220). By bolt type ([x20+0x18]):
    0xD8000006 FlapperLock  (0x4EE23A8): s9 = boltUnlockDistance * num6, no rotation
    0xD8000004 RotatingBolt (0x4EE22CC): s9 = boltUnlockDistance * num6 (`fmul s9, s0, s1` at 0x4EE230C), Euler(0, 0, a)
    0xD8000005 TiltingBolt  (0x4EE2328): s9 = boltUnlockDistance * num6 (`fmul s9, s0, s1` at 0x4EE2368), Euler(a, 0, 0)
    other types: Vector3.zero / Quaternion.identity
Rewind kept `num = num2 * num6` on the rotating-bolt branch only, so for a tilting bolt (SKS, FAL, SVT-40 class) the
bolt pose had no rearward travel during unlock: num stayed at its declaration's 0f. Repaired: the same assignment on
the tilting branch. The rest of the method (angles with the deg-to-rad constant 0x19AE94C, x / y = 0) was checked.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write, path
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = 'Footlong/Footlong/FirearmModules/CyclicBolt.cs'
if not os.path.exists(path(P)):
    print('247: Footlong not in this tree'); sys.exit(0)
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #247)'
if _resolve(s, TAG) in s:
    print('247: already applied'); sys.exit(0)
old = _anchor('A1:5537:3:0:117:2ea3ca84915ed17c:96103ece4b6c77017b133a9c:c94ddf3e46abf9977664f6ff')  # anchor: 3 line(s) of CyclicBolt.cs, SavedState.GetBoltPose
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'247: tilting branch x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''					float num16 = boltUnlockRotation;
					num = num2 * num6; {TAG}: z travel on the tilting branch too (fmul s9, s0, s1 at 0x4EE2368)
					euler = new Vector3(num15 * num16 * ((float)System.Math.PI / 180f), 0f);
''')
write(P, s)
print('247: CyclicBolt.GetBoltPose tilting bolt travel')
