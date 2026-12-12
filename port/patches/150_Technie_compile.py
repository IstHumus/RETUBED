"""TechniePhysicsCreator: compile repairs and the receivers / inlined helpers Rewind lost (see port/REPAIRS.md #150).

Not on the run-time path: the game never calls this assembly; Unity only constructs HullData / PaintingData /
RigidColliderCreator from content (their constructors were already right in Rewind's output, see #151). Everything
here is the Collider Creator's authoring code. Evidence per member is in the comment at the top of each body in
150_technie_compile_bodies.<build>.cs.txt; the kinds of repair:

* Inlined engine / BCL internals that do not compile outside UnityEngine / mscorlib, folded back into the calls:
  List<T>.Add fast path (_items/_size/_version) and List<T>.Clear, List<T>.Enumerator struct copies, Plane's private
  m_Normal (the inlined Plane(a, b, c) / Plane(normal, point) / Plane(normal, d) constructors), Color32.rgba
  (Color32.Lerp), the inlined ConstructionPlane(c, n, t) constructor (`new ConstructionPlane()` + Init). Unity math
  re-expressed as the calls was compared with UnityEngine.CoreModule of the same editor (6000.3.3f1): Vector3 /
  Vector2 / Color32 Lerp (Clamp01, a + (b - a) * t), Normalize (kEpsilon 1e-5), Vector2.Angle / SignedAngle
  (product of sqrMagnitudes < 1e-30 -> 0), Plane constructors (Normalize, d = -Dot, fneg in the machine code).
* Instance calls whose receiver register IL2CPP left undefined because the callee never reads `this` (Rewind:
  "an instance method called on an object the code did not keep"): the receiver is `this` - except
  RotatedCapsuleFitter.FindBestCapsulePlane, where Rewind called RotatedBoxFitter.Fit on null (NRE on every call;
  0x918FA80 null-checks the freshly allocated fitter, the receiver is that object).
* Re-lifted from the machine code: RotatedBoxFitter.Fit(Vector3[], int[]) (Rewind assigned a long holding two float
  bit patterns to a float: every candidate plane normal and tangent was wrong), MeshCutter.Cut(CuttableSubMesh, Plane)
  (the inlined CountSides on stack slots was opaque), RigidColliderCreator.RecreateChildCollider (the generic
  instance per hull type from the metadata-usage slots, _analysis/work/technie/tools/methodspec.py).
* Left as a gap: RigidColliderCreator.CreateHullMapping (editor-only, 9.1 KB, see its body).
"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _lib import read, write
from _lib import anchor as _anchor, resolve as _resolve  # anchors by hash (port/patches/ANCHORS.md)
from _lib import build_table_path as _btp  # the per-build table (port/gamever.py), not one build's by name
from _technie_tables import apply_table, have_assembly, table_path

TAG = '// REPAIRED (port/REPAIRS.md #150)'
if not have_assembly():
    print('150: no TechniePhysicsCreator in the tree'); sys.exit(0)
HERE = os.path.dirname(os.path.abspath(__file__))
D = 'TechniePhysicsCreator/Technie/PhysicsCreator/'


def sub(rel, pairs, what):
    s = read(rel)
    changed = False
    for old, new in pairs:
        if _resolve(s, new) in s and _resolve(s, old) not in s:
            continue
        if s.count(_resolve(s, old)) != 1: raise SystemExit(f'150: {what}: {old.strip()[:60]!r} x{s.count(_resolve(s, old))}')
        s = s.replace(_resolve(s, old), new); changed = True
    if changed: write(rel, s)


apply_table(open(_btp('150_technie_compile_bodies', 'cs.txt'), encoding='utf-8').read(), TAG, '150')

# HullSimplifier.PopNextPlane: the result plane written through Plane's private m_Normal (the normal setter stores
# the field as is, no Normalize - the machine code copies the four floats)
sub(D + 'HullSimplifier.cs', [
    (_anchor('A1:517:2:0:41:4aa761c9a607ab01:92a69efc19a98688bf865689:073a03be6fd8168d2f42e27e'), f'			item.normal = new Vector3(x, y, z); {TAG}\n'),  # anchor: 2 line(s) of HullSimplifier.cs, HullSimplifier.PopNextPlane
    (_anchor('A1:520:2:0:43:7ded88614585b193:70f4d4c7d56c7dc8f67f6f09:82c4749e929e2beb79b7896c'), f'			result.normal = new Vector3(x, y, z); {TAG}\n'),  # anchor: 2 line(s) of HullSimplifier.cs, HullSimplifier.PopNextPlane
], 'PopNextPlane')

# QuickHull3D.doAdjacentMerge (0x91AF7F0): oppFaceDistance never reads `this`; the receiver is `this`
sub(D + 'QHull/QuickHull3D.cs', [
    (_anchor('A1:1097:4:0:192:8e264e4935a3a868:4c29db9346af4d8d9cd29057:4c29db9346af4d8d9cd29057'),  # anchor: 4 line(s) of QuickHull3D.cs, QuickHull3D.doAdjacentMerge
     f'			HalfEdge halfEdge = face.he0; {TAG}: oppFaceDistance receivers are `this`'),
    ('				ulong bits = (uint)num2;\n', ''),
    (_anchor('A1:1173:2:0:63:f6de630e5de68434:7391d0e99a96fd8c5056fdbb:fb372c46c4f6a118ab6c4058'), f'				quickHull3D = this; {TAG}\n'),  # anchor: 2 line(s) of QuickHull3D.cs, QuickHull3D.doAdjacentMerge
    (_anchor('A1:1177:2:0:83:177a671c52ce20da:d7a160236507cc84151417a6:8da9ae4e9a7e39a261092d36'),  # anchor: 2 line(s) of QuickHull3D.cs, QuickHull3D.doAdjacentMerge
     f'				double num11 = oppFaceDistance(he); {TAG}\n'),
    (_anchor('A1:1492:5:0:209:91fc1b11b931df56:6c80bf15ed850a1e465426c3:6c80bf15ed850a1e465426c3'),  # anchor: 5 line(s) of QuickHull3D.cs, QuickHull3D.checkFaceConvexity
     f'			HalfEdge halfEdge = face.he0; {TAG}: oppFaceDistance receivers are `this`\n			while (true)\n			{{\n				face.checkConsistency();'),
], 'QuickHull3D')

# Hull.GenerateCollisionMesh (0x91A8338): ExtractUniqueVertices / GenerateFace / GenerateConvexHull never read
# `this` (their receivers are `this`); GenerateConvexHull never reads destMesh (its register is left undefined)
sub(D + 'Rigid/Hull.cs', [
    ('			__Rewind.Note("3 part(s) of this method were not recovered: an instance method called on an object the code did not keep");\n',
     f'			{TAG}: the three receivers Rewind lost are `this`; GenerateConvexHull ignores destMesh\n'),
], _anchor('A1:258:1:14:21:c96026a673526a07:c96026a673526a079880b787:20a4a9f598aaa4df4d3a1366'))  # anchor: 1 line(s) of Hull.cs, Hull.GenerateCollisionMesh
print('150: done')
