"""PROcclusion.View(Camera): the projection matrix (see port/REPAIRS.md #131). RUNTIME.

worldToClip = cam.projectionMatrix * cam.worldToCameraMatrix (0x4FEB1C0: get_projectionMatrix into sp+0x140, which
is the multiply's left operand). Rewind discarded the projection (`_ = cam.projectionMatrix;`) and multiplied a
default (all-zero) matrix, so worldToClip was zero: every point projected to w = 0, every portal's screen bound
collapsed to a point and the occlusion traversal (#130) never left the camera's room - found by holding the portals
open (kit OcclusionStats `-porttest-occlusion-open`). The same View feeds WorldToViewport / ViewportToWorld.
"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)

P = os.path.join('Footlong', 'Footlong', 'PROcclusion', 'PROcclusion.cs')
s = read(P)
TAG = '// REPAIRED (port/REPAIRS.md #131)'
if _resolve(s, TAG) in s:
    print('131: already applied'); sys.exit(0)
old = _anchor('A1:21:6:0:199:8a11fcd91516c96e:0ca02250d67d829d8e29e180:0ca02250d67d829d8e29e180')  # anchor: 6 line(s) of PROcclusion.cs, View
if s.count(_resolve(s, old)) != 1: raise SystemExit(f'131: View(Camera) projection read x{s.count(_resolve(s, old))}')
s = s.replace(_resolve(s, old), f'''				Vector3 vector = cam.transform.position;
				position = vector;
				Vector3 vector2 = cam.transform.forward;
				forward = vector2;
				Matrix4x4 matrix4x = cam.projectionMatrix; {TAG}: the multiply's left operand (was default: all zero)''')
write(P, s)
print('131: PROcclusion.View(Camera) worldToClip = projection * worldToCamera')
