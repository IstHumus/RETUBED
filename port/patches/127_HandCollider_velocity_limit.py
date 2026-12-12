"""HandCollider.ExecuteFixedUpdate: the physical hand's velocity limit on every path (see port/REPAIRS.md #127). RUNTIME.

Near colliders (anything in collisionMask within 0.2 m) the physical hand follows its target through velocities:
angular velocity MoveTowards the rotation error / dt (max change 10000 * dt), then linear velocity MoveTowards the
position error / dt with max change `num * dt`, num = isTouchingAnything ? 100 : 10000. In the machine code
(0x4C7E02C) both branches of the angular clamp load num (`fcsel s3, 100, 10000` at 0x4C7E8FC and on the clamped
path); Rewind kept the assignment on one of them, so on the common path - a nonzero rotation error whose velocity
change is under the limit - num stayed 0f (its declaration), the linear MoveTowards moved by 0 and the hand kept
its previous velocity: it coasted past its target and stuck, the "shaky and sticky" hands near tables and guns.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'HandCollider.cs')
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #127)'
if _resolve(s, TAG) in s:
    print('127: already applied'); sys.exit(0)
old = _anchor('A1:329:4:0:69:293606ef12bbe2f3:8d419ef738c0fb588e8ea3f2:8d419ef738c0fb588e8ea3f2')  # anchor: 4 line(s) of HandCollider.cs, HandCollider.ExecuteFixedUpdate
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'127: HandCollider unclamped angular path x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''					num = ((!flag3) ? 10000f : 100f); {TAG}: the linear velocity limit on this path too (was 0)
					x2 = num14;
					y2 = num15;
					z2 = num16;
					goto IL_092a;''')
write(P, s)
print('127: HandCollider linear velocity limit restored on the unclamped-rotation path')
